"""Exploratory risk-difference factorial effects, preserving original contracts."""
from statistics61 import HERE,OLD,inputs,read,csvfile
import numpy as np
rows=inputs();db={(r['arm'],r['context_id'],r['seed']):r for r in rows}
plan=read(OLD/'preregistration.json')
ids=[r['context_id'] for r in plan['rows']];kernels=np.array([r['kernel'] for r in plan['rows']])
policy=read(OLD.parent/'evidence/gate-policy.json')
rng=np.random.default_rng(policy['random_seed'])
resample=np.concatenate([rng.choice(ix,size=(policy['cluster_bootstrap_n'],len(ix)),replace=True) for k in sorted(set(kernels)) for ix in [np.where(kernels==k)[0]]],axis=1)
out=[]
for metric in ('legal','novel_legal','effective'):
    def arm(a):return np.array([np.mean([db[a,c,s][metric] for s in (11,23)]) for c in ids])
    a,r,b,p=map(arm,('A',"R'",'B','Bprime'))
    for label,formula,d in [('examples','((B-A)+(Bprime-Rprime))/2',((b-a)+(p-r))/2),('remove_declaration','((Rprime-A)+(Bprime-B))/2',((r-a)+(p-b))/2),('interaction','(Bprime-Rprime)-(B-A)',(p-r)-(b-a))]:
        lo,hi=np.quantile(d[resample].mean(axis=1),[.025,.975])*100
        out.append(dict(metric=metric,effect=label,formula=formula,delta_pp=d.mean()*100,ci95_lo_pp=lo,ci95_hi_pp=hi))
csvfile(HERE/'factorial-exploratory.csv',out)
