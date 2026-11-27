"""Matched four-cell comparison; no model calls."""
from panel import OLD,HERE,read,sha,write
from collections import Counter
import math,importlib.util,json,csv
import numpy as np
def csvfile(path,rows):
    with path.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
def inputs():
    old=[json.loads(x) for x in (OLD/'requests.jsonl').read_text().splitlines()]
    new=[json.loads(x) for x in (HERE/'requests.jsonl').read_text().splitlines()]
    return [r for r in old if r['arm'] in ('A','B',"R'")]+new
def main():
    p=OLD.parent/'paired_statistics.py'
    spec=importlib.util.spec_from_file_location('stats06',p);base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
    policy=read(OLD.parent/'evidence/gate-policy.json');rows=inputs();ids=[r['context_id'] for r in read(OLD/'preregistration.json')['rows']]
    arms=['A',"R'",'B','Bprime'];seeds=[11,23]
    db={(r['arm'],r['context_id'],r['seed']):r for r in rows}
    assert set(db)=={(a,c,s) for a in arms for c in ids for s in seeds} and len(rows)==192
    groups=np.array([db['B',c,11]['kernel'] for c in ids]);rng=np.random.default_rng(policy['random_seed'])
    bootstrap=np.concatenate([rng.choice(ix,size=(policy['cluster_bootstrap_n'],len(ix)),replace=True) for k in sorted(set(groups)) for ix in [np.where(groups==k)[0]]],axis=1)
    funnel=[];pairs=[];ctx=[]
    metrics=('legal','novel_legal','effective','novel_legal_unique','effective_unique')
    for a in arms:
        for c in ids:
            pair=[db[a,c,s] for s in seeds]
            for m in ('effective','novel_legal'):
                seen=set()
                for r in pair:
                    sig=r.get('canonical')
                    r[m+'_unique']=bool(r[m] and sig not in seen)
                    if r[m]:assert sig;seen.add(sig)
            ctx.append(dict(arm=a,context=c,kernel=pair[0]['kernel'],**{k:sum(bool(r[k]) for r in pair) for k in metrics}))
        rr=[r for r in rows if r['arm']==a];ok=[r for r in rr if r['P0_success_context']]
        counts={k:sum(bool(r[k]) for r in rr) for k in ('complete','action','parsed','bound','legal','novel_legal','effective','novel_legal_unique','effective_unique','duplicate_text','duplicate_ast','stop')}
        assert all(not r[y] or r[x] for r in rr for x,y in zip(('complete','parsed','bound','legal','novel_legal'),('parsed','bound','legal','novel_legal','effective')))
        item=dict(arm=a,examples=a in ('B','Bprime'),model_declares=a in ('A','B'),logical_den=48,http_attempts=sum(r['http_attempts'] for r in rr),**counts)
        item.update(parsed_den=counts['complete'],bound_den=counts['parsed'],legal_den=counts['bound'],retention_den=len(ok),retention_effective=sum(r['effective'] for r in ok),historical_exact=sum(r['historical_exact'] for r in ok),stop_premature=sum(r['stop_class']=='CONFIRMED_PREMATURE' for r in rr),stop_unjudged=sum(r['stop_class']=='UNJUDGED' for r in rr),union_duplicate=sum(r['duplicate_text'] or r['duplicate_ast'] for r in rr))
        funnel.append(item)
    for a,b in [('Bprime','B'),('Bprime',"R'"),('Bprime','A'),('B','A'),("R'",'A')]:
        for m in metrics:
            x,y=(np.array([[bool(db[z,c,s][m]) for s in seeds] for c in ids]) for z in (a,b))
            diff=(x.astype(float)-y.astype(float)).mean(axis=1)
            lo,hi=np.quantile(diff[bootstrap].mean(axis=1),[.025,.975])*100
            f=dict(arm=a,reference=b,metric=m,arm_n=int(x.sum()),reference_n=int(y.sum()),den=48,delta_pp=100*diff.mean(),ci95_lo_pp=lo,ci95_hi_pp=hi)
            for lab,xa,ya in [('context',x.any(axis=1),y.any(axis=1)),('seed11',x[:,0],y[:,0]),('seed23',x[:,1],y[:,1])]:
                win=int((xa & ~ya).sum());loss=int((~xa & ya).sum())
                f.update({lab+'_10':win,lab+'_01':loss,lab+'_exact_mcnemar_p':base.exact(win,loss)})
            pairs.append(f)
    csvfile(HERE/'funnel.csv',funnel);csvfile(HERE/'paired-contrasts.csv',pairs);csvfile(HERE/'context-counts.csv',ctx)
    new=[r for r in rows if r['arm']=='Bprime']
    write(HERE/'decision-audit.json',dict(derived=dict(Counter(r['derived_decision'] or 'none' for r in new)),B_contract_effective=sum(r['B_contract_effective'] for r in new),Bprime_contract_effective=sum(r['effective'] for r in new),semantic_duplicate=sum(r['semantic_duplicate'] for r in new),historical_B_file_sha=sha(OLD/'requests.jsonl'),paired_bootstrap_seed=policy['random_seed'],paired_bootstrap_n=policy['cluster_bootstrap_n']))
if __name__=='__main__':main()
