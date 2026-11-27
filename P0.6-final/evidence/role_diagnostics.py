"""Descriptive role and STOP diagnostics, with per-logical-request evidence paths."""
import csv,json,re
from pathlib import Path
P=Path(__file__).resolve().parents[1];D=P/'interface'
rows=[json.loads(x) for x in (D/'requests.jsonl').read_text().splitlines()]
def write(n,rr):
 with (P/'evidence'/n).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rr[0]) if rr else ['arm','context_id','seed','example']);w.writeheader();w.writerows(rr)
sums=[];examples=[]
for a in ['A','B','C','D','R',"R'"]:
 rr=[x for x in rows if x['arm']==a]
 counts={'arm':a,'requests':len(rr),'L_only':0,'L_only_bound':0,'role_only':0,'mixed':0,'actual_role_mentions':0,'role_unresolved':0,'resolved_L_same_reply_bad_role':0,'same_context_seed_other_arm_L_only_valid_bad_role':0,'duplicate_text':0,'duplicate_ast':0,'either_duplicate':0,'confirmed_abnormal':0,'stop_unjudged':0,'historical_exact':0}
 for x in rr:
  mode=x.get('role_mode');counts['L_only']+=mode=='L_ONLY';counts['L_only_bound']+=mode=='L_ONLY' and x['bound'];counts['role_only']+=mode=='ROLE_ONLY';counts['mixed']+=mode=='MIXED'
  raw=x.get('raw_role_mentions',[]); counts['actual_role_mentions']+=bool(raw)
  err=str(x.get('first_unresolved_ref') or ''); bad=err.startswith('@') and not x['bound']
  counts['role_unresolved']+=bad;counts['resolved_L_same_reply_bad_role']+=bad and x.get('L_resolved',0)>0
  other=[y for y in rows if y['arm']!=a and y['context_id']==x['context_id'] and y['seed']==x['seed'] and y.get('role_mode')=='L_ONLY' and y['legal']]
  counts['same_context_seed_other_arm_L_only_valid_bad_role']+=bool(bad and other)
  for k in ['duplicate_text','duplicate_ast','historical_exact']:counts[k]+=bool(x.get(k))
  counts['either_duplicate']+=bool(x.get('duplicate_ast') or x.get('duplicate_text'))
  counts['confirmed_abnormal']+=x['stop_class']=='CONFIRMED_PREMATURE';counts['stop_unjudged']+=x['stop_class']=='UNJUDGED'
  if raw or x.get('stop_class') in ('CONFIRMED_PREMATURE','UNJUDGED'):
   examples.append(dict(arm=a,context_id=x['context_id'],seed=x['seed'],role_mode=mode,bad_role=bad,first_unresolved_ref=err,L_resolved=x.get('L_resolved'),role_resolved=x.get('role_resolved'),stop_class=x['stop_class'],judgment=x['judgment_path'],other_L_only=[z['judgment_path'] for z in other][:2]))
 sums.append(counts)
write('role-stop-duplicates.csv',sums);write('role-stop-examples.csv',examples)
