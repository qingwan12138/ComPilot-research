"""Paired inference with the historical context (both seeds together) as the resampling unit."""
from pathlib import Path
from collections import Counter
from itertools import combinations
import csv,hashlib,json,math
import numpy as np
P=Path(__file__).resolve().parent; I=P/'interface';E=P/'evidence'
def writecsv(path,records):
 with path.open('w',newline='') as out:
  w=csv.DictWriter(out,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
def armname(x):
 return {'Rprime':"R'",'R_prime':"R'",'R′':"R'",'RP':"R'",'Rp':"R'"}.get(x,x)
def exact(x,y):
 n=x+y
 return min(1.0,2*sum(math.comb(n,i) for i in range(min(x,y)+1))/2**n) if n else 1.0
def main():
 plan=json.loads((I/'preregistration.json').read_text())
 rows=[json.loads(l) for l in (I/'requests.jsonl').read_text().splitlines()]
 ids=[x['context_id'] for x in plan['rows']]
 arms=['A','B','C','D','R',"R'"]; seeds=(11,23)
 for r in rows:r['arm']=armname(r['arm'])
 db={(r['arm'],r['context_id'],int(r['seed'])):r for r in rows}
 assert len(ids)==24 and len(rows)==len(db)==288
 assert set(db)=={(a,c,s) for a in arms for c in ids for s in seeds}
 kernels=[x['kernel'] for x in plan['rows']]
 groups=[np.where(np.array(kernels)==k)[0] for k in sorted(set(kernels))]
 assert all(len(g)==6 for g in groups)
 policy=json.loads((E/'gate-policy.json').read_text())
 rng=np.random.default_rng(policy['random_seed'])
 n=policy['cluster_bootstrap_n']
 resample=np.concatenate([rng.choice(g,size=(n,len(g)),replace=True) for g in groups],axis=1)
 funnel=[]; summaries={}
 for arm in arms:
  for context in ids:
   for metric in ('effective','novel_legal'):
    seen=set()
    for seed in seeds:
     row=db[arm,context,seed]
     sig=json.dumps(row.get('canonical'),sort_keys=True)
     row[metric+'_unique']=bool(row[metric]) and sig not in seen
     if row[metric]:
      assert row['canonical']
      seen.add(sig)
  rr=[r for r in rows if r['arm']==arm]; selected=[r for r in rr if r['P0_success_context']]
  counts={f:sum(bool(r[f]) for r in rr) for f in ('complete','parsed','bound','legal','novel_legal','effective')}
  countstop=Counter(str(r.get('stop_class') or '') for r in rr)
  retention=sum(r['effective'] for r in selected)
  denom=48
  pairs=[('complete_n',counts['complete'],'logical_n',48),('parsed_n',counts['parsed'],'complete_den',counts['complete']),('bound_n',counts['bound'],'parsed_den',counts['parsed']),('legal_n',counts['legal'],'bound_den',counts['bound']),('novel_native_n',counts['novel_legal'],'logical_den',48),('effective_n',counts['effective'],'effective_den',48)]
  entry={'arm':arm}
  for nom,num,den,raw in pairs:entry[nom]=num;entry[den]=raw;entry[nom+'_rate']=num/raw if raw else None
  entry.update(novel_unique_n=sum(r['novel_legal_unique'] for r in rr),effective_unique_n=sum(r['effective_unique'] for r in rr),unique_den=48,historical_exact_n=sum(bool(r['historical_exact']) for r in selected),retention_n=retention,retention_den=len(selected),proven_abnormal_stop=countstop['CONFIRMED_PREMATURE'],stop_unjudged=sum(v for k,v in countstop.items() if 'UNJUDGED' in k.upper()))
  summaries[arm]=entry;funnel.append(entry)
 comparisons=[]
 for a in arms:
  for ref in ['A','R',"R'"]:
   if a==ref:continue
   p=np.array([[bool(db[a,c,s]['effective']) for s in seeds] for c in ids],dtype=float)
   q=np.array([[bool(db[ref,c,s]['effective']) for s in seeds] for c in ids],dtype=float)
   dif=(p-q).mean(axis=1);dist=dif[resample].mean(axis=1)
   lo,hi=np.quantile(dist,[.025,.975])
   lp=np.array([[bool(db[a,c,s]['legal']) for s in seeds] for c in ids])
   lq=np.array([[bool(db[ref,c,s]['legal']) for s in seeds] for c in ids])
   n10=int((lp.any(axis=1)&~lq.any(axis=1)).sum());n01=int((~lp.any(axis=1)&lq.any(axis=1)).sum())
   item=dict(arm=a,reference=ref,effective_delta_pp=100*dif.mean(),ci95_lo_pp=lo*100,ci95_hi_pp=hi*100,mean_delta_effective_count_per_context=2*dif.mean(),count_ci_lo=2*lo,count_ci_hi=2*hi,legal_discordant10_context=n10,legal_discordant01_context=n01,mcnemar_context_p=exact(n10,n01))
   for metric in ('legal','novel_legal','effective','novel_legal_unique','effective_unique'):
    ax=np.array([[bool(db[a,c,s][metric]) for s in seeds] for c in ids])
    bx=np.array([[bool(db[ref,c,s][metric]) for s in seeds] for c in ids])
    dx=(ax.astype(float)-bx.astype(float)).mean(axis=1)
    lox,hix=np.quantile(dx[resample].mean(axis=1),[.025,.975])
    t=int((ax.any(axis=1)&~bx.any(axis=1)).sum());u=int((~ax.any(axis=1)&bx.any(axis=1)).sum())
    item.update({f'{metric}_delta_pp':100*dx.mean(),f'{metric}_ci95_lo_pp':100*lox,f'{metric}_ci95_hi_pp':100*hix,f'{metric}_mcnemar_context_p':exact(t,u)})
   for j,seed in enumerate(seeds):
    v,w=lp[:,j],lq[:,j];t=int((v&~w).sum());u=int((~v&w).sum())
    item.update({f'legal10_seed{seed}':t,f'legal01_seed{seed}':u,f'mcnemar_p_seed{seed}':exact(t,u)})
   comparisons.append(item)
 writecsv(E/'funnel.csv',funnel);writecsv(E/'paired-contrasts.csv',comparisons)
 writecsv(E/'context-counts.csv',[dict(context=c,kernel=kernels[i],arm=a,legal_of_two=sum(bool(db[a,c,s]['legal']) for s in seeds),effective_of_two=sum(bool(db[a,c,s]['effective']) for s in seeds),unique_effective_of_two=sum(bool(db[a,c,s]['effective_unique']) for s in seeds),unique_native_of_two=sum(bool(db[a,c,s]['novel_legal_unique']) for s in seeds)) for i,c in enumerate(ids) for a in arms])
 pre=json.loads((E/'preflight.json').read_text()); result={}
 for a in 'BCD':
  diff=next(x for x in comparisons if x['arm']==a and x['reference']=='A')
  current=summaries[a]
  checks=dict(delta_at_least_10pp=diff['effective_delta_pp']>=10-1e-8,
              paired_CI_positive=diff['ci95_lo_pp']>0,novel_native_delta_at_least_10pp=diff['novel_legal_delta_pp']>=10-1e-8,novel_native_CI_positive=diff['novel_legal_ci95_lo_pp']>0,cross_seed_unique_improves_10pp=diff['novel_legal_unique_delta_pp']>=10-1e-8,cross_seed_unique_CI_positive=diff['novel_legal_unique_ci95_lo_pp']>0,parser_and_rebuild_all_41=pre['parser_valid']==pre['verified_rebuilds']==pre['same_canonical_native']==41,
              retention_reaches_R=current['retention_n']>0 and current['retention_n']>=summaries['R']['retention_n'],
              no_proven_abnormal_stop=current['proven_abnormal_stop']==0)
  checks={name:bool(ok) for name,ok in checks.items()}
  result[a]=dict(checks=checks,pass_all=all(checks.values()),lower_ci=diff['ci95_lo_pp'],effective=current['effective_n'])
 passed=sorted([a for a in 'BCD' if result[a]['pass_all']],key=lambda a:(-result[a]['effective'],-result[a]['lower_ci'],a))
 verdict=dict(winner=passed[0] if passed else None,arms=result,logical_requests=len(rows),policy_sha256=hashlib.sha256((E/'gate-policy.json').read_bytes()).hexdigest())
 (E/'gate.json').write_text(json.dumps(verdict,indent=2)+'\n')
 print(json.dumps(verdict))
if __name__=='__main__':main()
