"""Reconcile completed logical proposals to HTTP receipts, outcome counters and native evidence."""
import csv,json,re,sys,os,hashlib,subprocess as sp
from pathlib import Path
from collections import Counter
P=Path(__file__).resolve().parents[1]; root=P.parent
sys.path.insert(0,str(P/'planner'))
from loop import read_zframe
def data(f):return json.loads(f.read_text())
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
scope=data(P/'evidence/service.json')
assert scope['port_open_after'] is False and len(scope['runs'])==2
mismatch=re.compile(r'E5[\s-]*2695|(?<!\d)48\s*[-‐‑– ]?\s*(?:CPU\s*)?(?:cores?\b|核)|(?:cores?|核心|核数)\s*[:=]\s*48\b',re.I)
sets=[]
answers=[]
for run in sorted((P/'runs').iterdir()):
 s=data(run/'summary.json'); cp=data(run/'checkpoint.json'); assert cp['completed']
 q=[read_zframe(p) for p in sorted(run.glob('q*.json.zst'))]
 assert len(q)==s['Q_http'] and len({a['request_id'] for a in q})==len(q)
 assert all(a['prompt_tokens']>0 and a['completion_tokens']>0 for a in q)
 assert all(a['request']['max_tokens'] in ([1024,1536] if a['kind']=='init' else [512,768]) for a in q)
 assert all(not any(k in a['request'] for k in ('guided_grammar','structured_outputs','guided_json')) for a in q)
 prompt=(run/'system-prompt.txt').read_text()
 assert not mismatch.search(prompt) and 'Gold 6430' in prompt
 assert all(a['request']['messages'][0]['content']==prompt for a in q)
 # Count all model replies, including initialization / all attempts.
 wrong=[]; length=[];l=[]; seen=[]
 for a in q:
  b=a['response']['choices'][0];text=b['message']['content']
  if mismatch.search(text):wrong.append(a['q'])
  if b['finish_reason']=='length':length.append(a['q'])
  answers.append(dict(run=run.name,Q=a['q'],kind=a['kind'],request_id=a['request_id'],finish=b['finish_reason'],prompt_tokens=a['prompt_tokens'],completion_tokens=a['completion_tokens'],old_hw_claim=bool(mismatch.search(text))))
 for f in sorted(run.glob('p*/planner.json')):
  v=data(f);rec=v['record']
  l.append(dict(p=v['p'],outcome=rec['outcome'],T=rec['T'],A=v['A'],first_failure=v.get('first_failure'),reason=v.get('parser_error',rec.get('feedback','')).split('\n')[0][:300],dsl=v.get('candidate_text'),E=rec.get('E',0)))
 assert sum(x['T'] for x in l)==s['T'] <=10
 assert sum(x['E'] for x in l)==s['E']
 assert sum(x['A'] for x in l)==s['A']
 outcomes=Counter(x['outcome'] for x in l);assert outcomes==s['outcomes']
 assert len(l)==s['P']
 # P0-style invalid includes syntax, identifiers/levels/binding and illegal prefixes, distinct final legality denials.
 bad=sum(x['T'] for x in l if x['outcome'] in ('invalid','format_invalid','decision_invalid','rebind_required','invalid_binding'))
 native_denied=sum(x['T'] for x in l if x['outcome']=='illegal')
 crosswalk=bad+sum(x['T'] for x in l if x['outcome']=='illegal' and x['first_failure']=='native_illegal')
 sets.append(dict(run=run.name,T=s['T'],P=s['P'],Q=s['Q'],E=s['E'],B=s['B'],V=s['V'],A=s['A'],H_s=s['H_s'],outcomes=outcomes,no_proposal=outcomes['no_proposal'],invalid=bad,old_style_invalid=crosswalk,illegal=native_denied,length_Q=length,wrong_hw_Q=wrong,stop=s['stop'],rows=l,confirmation={k:s['confirmation'][k] for k in ('blocks','median_paired_speedup','median_selected_ms','tier','selected_folder','base_sha','selected_sha')},prompt_sha=sha(run/'system-prompt.txt')))
assert len({s['prompt_sha'] for s in sets})==1
path=P/'evidence/final-audit.json'
path.write_text(json.dumps(sets,indent=2,ensure_ascii=False)+'\n')
with (P/'evidence/request-metrics.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(answers[0]));w.writeheader();w.writerows(answers)
print([{k:v for k,v in s.items() if k not in ('rows','confirmation')} for s in sets])
