"""Validate archived inference, seed pairing, final verdicts and submitted matrix."""
from pathlib import Path
from collections import Counter, defaultdict
import hashlib, json
p=Path(__file__).resolve().parents[1]
prompt=(p.parent.parent/'feasibility-v1.1/P0.6.1/interface/Bprime.txt').read_bytes()
jobs=json.loads((p/'stage2/prereg.json').read_bytes())['runs']
ids=set()
out=[]
groups=defaultdict(dict)
for job in jobs:
 d=p/'runs'/job['run_id']; assert (d/'system-prompt.txt').read_bytes()==prompt
 pairs=sorted(d.glob('q[0-9][0-9][0-9].json')); intents=sorted(d.glob('q*.intent.json'))
 assert 0<len(pairs)<=30 and len(pairs)==len(intents)
 status=Counter();fin=Counter(); missing=[]
 for n,(f,i) in enumerate(zip(pairs,intents),1):
  q,j=map(lambda x:json.loads(x.read_bytes()),(f,i))
  assert q['q']==j['q']==n and q['request']==j['request']
  req=q['request'];assert req['messages'][0]['content'].encode()==prompt
  assert req['model']=='p0-qwen' and req['seed']==q['http_seed']
  key=(job['kernel'],job['seed'],q['logical_id'])
  if job['group'] in groups[key]: assert q['http_seed']==groups[key][job['group']]
  groups[key][job['group']]=q['http_seed']
  status[str(q.get('http_status'))]+=1;fin[str(q.get('finish_reason'))]+=1
  rid=q.get('request_id')
  if rid:
   assert rid not in ids; ids.add(rid)
  else: missing.append(n)
 t=json.loads((d/'three-tier/result.json').read_bytes());v=json.loads((d/'three-tier/verification.json').read_bytes())
 assert set(v)=={'unscheduled_1t','unscheduled_4t','optimized_4t'}
 for label,r in v.items():
  assert r['status']=='VALID' and r['verify_rc']==0
  assert r['library_sha256']==t['selected_sha' if label=='optimized_4t' else 'base_sha']
 out.append(dict(**job,requests=len(pairs),status=dict(status),finish=dict(fin),missing_request_ids=missing,three_verdicts_valid=True,same_elf=t['base_sha']==t['selected_sha']))
for k,v in groups.items():
 assert len(set(v.values()))==1,(k,v)
result=dict(runs=out,request_ids=len(ids),total_http=sum(j['requests'] for j in out),frozen_prompt_sha256=hashlib.sha256(prompt).hexdigest(),seed_match_for_shared_logical_ids=True)
(p/'stage2/request-validation.json').write_text(json.dumps(result,indent=2)+'\n')
print({k:v for k,v in result.items() if k!='runs'})
