"""Pure offline R2 statistics. No dependency on search, transport or compiler code."""
import math
from statistics import median

SEEDS=(17,41,89)
KERNELS=('gemm','3mm')
ARMS=('A','B','C','D')
PHYSICAL=('g3_binder_calls','native_legality_calls','native_prefix_replay_steps',
          'B','V','E','state_cert_seconds')


def positive(x):
    if type(x) not in (int,float) or not math.isfinite(x) or x<=0:
        raise ValueError('speedup must be finite and positive')
    return x


def best_of_k(values,k):
    """Median maxima of all equally likely K-subsets WITHOUT replacement.

    Exact order-statistic weights avoid random sampling or exponential enumeration.
    K cannot exceed the observed pool; no fabricated extra independent runs.
    """
    values=sorted(positive(x) for x in values)
    if type(k) is not int or not 1<=k<=len(values):raise ValueError('K exceeds observed pool')
    count=math.comb(len(values),k)
    def at(rank):
        return next(values[i-1] for i in range(k,len(values)+1) if math.comb(i,k)>=rank)
    return (at((count+1)//2)+at(count//2+1))/2


def gm(values):
    return None if not values or any(v is None for v in values) else math.exp(sum(math.log(positive(v)) for v in values)/len(values))


def complete_median(values):
    return None if not values or any(v is None for v in values) else median(values)


def number(x):
    return type(x) in (int,float) and math.isfinite(x) and x>=0


def total(values):
    values=list(values)
    if any(x is not None and not number(x) for x in values):raise ValueError('invalid cost')
    return None if any(x is None for x in values) else sum(values)


def validate(run):
    if run['arm'] not in ARMS or run['kernel'] not in KERNELS or run['size']!='MEDIUM':
        raise ValueError('outside frozen pilot')
    h=run['http_requests'];attempts=run['attempts']
    hcap=run.get('max_http_requests',30);ccap=run.get('max_candidate_attempts',30)
    if any(type(v) is not int or not 0<=v<=30 for v in (hcap,ccap)):raise ValueError('invalid budget configuration')
    if type(h) is not int or not 0<=h<=hcap or len(attempts)>ccap:raise ValueError('dual budget exceeded')
    if run['termination']=='BUDGET_EXHAUSTED' and (run['arm']=='D' or h<hcap) and len(attempts)<ccap:
        raise ValueError('budget termination without reaching either frozen cap')
    if run['arm']=='D' and (h or run.get('input_tokens')!=0 or run.get('output_tokens')!=0):
        raise ValueError('D must have zero HTTP and tokens')
    previous=0
    for i,event in enumerate(attempts,1):
        post=event['http']
        if event['ordinal']!=i or type(post) is not int or not previous<=post<=h:
            raise ValueError('noncontiguous candidate ordinal or invalid HTTP boundary')
        if run['arm']!='D' and post==0:raise ValueError('online candidate predates any POST')
        previous=post
        identity=event.get('schedule_id')
        if identity is not None and (not isinstance(identity,str) or not identity):raise ValueError('invalid schedule identity')
        if event.get('measurement_status')=='CONFIRMED':
            if event.get('validation_status')!='VALID':raise ValueError('confirmed measurement without VALID')
            positive(event['speedup'])
    if run.get('finalizer_status')=='PASS':positive(run['final_confirmed_speedup'])


def curves(run):
    """Search incumbent curves, never final-confirmed curves or future-finalizer replay."""
    validate(run)
    attempts=run['attempts'];seen=set();distinct=0;best=1.
    points={axis:{0:1.} for axis in ('candidate_attempts','distinct_schedules','http_requests')}
    known=True
    for event in attempts:
        identity=event.get('schedule_id')
        if identity is None:known=False
        elif identity not in seen:seen.add(identity);distinct+=1
        if event.get('measurement_status')=='CONFIRMED':best=max(best,positive(event['speedup']))
        points['candidate_attempts'][event['ordinal']]=best
        points['distinct_schedules'][distinct]=best
        points['http_requests'][event['http']]=best
    reached=dict(candidate_attempts=len(attempts),distinct_schedules=distinct,http_requests=run['http_requests'])
    normal=run['termination'] in ('STOP','BUDGET_EXHAUSTED')
    result={}
    for axis,data in points.items():
        if (axis=='http_requests' and run['arm']=='D') or (axis=='distinct_schedules' and not known):
            result[axis]=None;continue
        value=1.;result[axis]=[]
        for b in range(31):
            value=data.get(b,value)
            observed=b<=reached[axis]
            result[axis].append(dict(budget=b,speedup=value if observed or normal else None,
                observed=observed,carried_after_stop=not observed and normal))
    result['distinct_identity_complete']=known
    result['reached']=reached
    return result


def ratio(a,b):
    return None if a is None or b is None else a/b


def rate(numerator,denominator,unknown=0):
    return dict(numerator=numerator,denominator=denominator,unknown=unknown,
                value=None if not denominator or unknown else numerator/denominator)


def summarize(runs,historical_reference=None):
    historical_reference=historical_reference or []
    historical_max={}
    for record in historical_reference:
        if record.get('kernel') not in KERNELS or not record.get('source'):raise ValueError('historical result needs workload and provenance')
        value=positive(record['speedup']);key=record['kernel']
        historical_max[key]=max(value,historical_max.get(key,value))
    expected={(a,k,s) for a in ARMS for k in KERNELS for s in SEEDS}
    keys=[(r['arm'],r['kernel'],r['seed']) for r in runs]
    if any(r.get('max_http_requests',0 if r['arm']=='D' else 30)!=(0 if r['arm']=='D' else 30)
           or r.get('max_candidate_attempts',30)!=30 for r in runs):raise ValueError('pilot budgets differ from frozen 30/30')
    if len(keys)!=24 or set(keys)!=expected or len({r['id'] for r in runs})!=24:
        raise ValueError('require exact frozen 24-run cohort, including failed runs; no seed omission/replacement')
    by_key=dict(zip(keys,runs));performance={};geomeans={};costs={};diagnostics={};all_curves={}
    for r in runs:all_curves[r['id']]=curves(r)
    for arm in ARMS:
        performance[arm]={}
        for kernel in KERNELS:
            pool=[by_key[arm,kernel,s] for s in SEEDS]
            values=[positive(r['final_confirmed_speedup']) if r.get('finalizer_status')=='PASS'
                    and r['termination'] in ('STOP','BUDGET_EXHAUSTED') else None for r in pool]
            performance[arm][kernel]=dict(median_at30=complete_median(values),
                best_of_3_at30=best_of_k(values,3) if all(v is not None for v in values) else None,
                n_expected=3,n_confirmed=sum(v is not None for v in values),
                per_seed=[dict(seed=s,speedup=v,finalizer_status=r.get('finalizer_status')) for s,v,r in zip(SEEDS,values,pool)])
        geomeans[arm]={metric:gm([performance[arm][k][metric] for k in KERNELS])
                        for metric in ('median_at30','best_of_3_at30')}
        arm_runs=[r for r in runs if r['arm']==arm];events=[e for r in arm_runs for e in r['attempts']]
        c={key:total(r.get(key) for r in arm_runs) for key in ('input_tokens','output_tokens','search_wall_seconds','http_requests')}
        c.update({key:total(e.get(key) for e in events) for key in PHYSICAL})
        c.update(candidate_attempts=len(events),total_tokens=total([c['input_tokens'],c['output_tokens']]))
        c['distinct_schedules']=total(all_curves[r['id']]['reached']['distinct_schedules']
            if all_curves[r['id']]['distinct_identity_complete'] else None for r in arm_runs)
        costs[arm]=c
        checked=[e for e in events if e.get('native_legality') in ('LEGAL','ILLEGAL')]
        diagnostics[arm]=dict(
            native_legality_rate=rate(sum(e['native_legality']=='LEGAL' for e in checked),len(checked)),
            native_legality_unknown=len(events)-len(checked),
            certification_rate=rate(sum(e.get('g3_status')=='CERTIFIED' for e in events),len(events),
                                    sum(e.get('g3_status') not in ('CERTIFIED','REJECTED','NOT_REACHED') for e in events)),
            numerical_valid_rate=rate(sum(e.get('validation_status')=='VALID' for e in events),len(events)))
    relative={}
    for baseline in ('B','A','D'):
        relative['C/'+baseline]={metric:ratio(geomeans['C'][metric],geomeans[baseline][metric])
                                 for metric in ('median_at30','best_of_3_at30')}
        relative['C/'+baseline]['per_kernel']={k:{m:ratio(performance['C'][k][m],performance[baseline][k][m])
            for m in ('median_at30','best_of_3_at30')} for k in KERNELS}
    aggregated_curves={}
    for arm in ARMS:
        aggregated_curves[arm]={}
        for axis in ('candidate_attempts','distinct_schedules','http_requests'):
            if arm=='D' and axis=='http_requests':aggregated_curves[arm][axis]=None;continue
            points=[]
            for b in range(31):
                per_kernel={}
                for k in KERNELS:
                    values=[all_curves[by_key[arm,k,s]['id']][axis] for s in SEEDS]
                    values=[None if v is None else v[b]['speedup'] for v in values]
                    per_kernel[k]=dict(median=complete_median(values),
                        best_of_3=best_of_k(values,3) if all(v is not None for v in values) else None)
                points.append(dict(budget=b,per_kernel=per_kernel,
                    geomean_median=gm([v['median'] for v in per_kernel.values()]),
                    geomean_best_of_3=gm([v['best_of_3'] for v in per_kernel.values()])))
            aggregated_curves[arm][axis]=points
    return dict(schema='r2-evaluation-v1',status='COMPLETE' if all(v is not None for a in geomeans.values() for v in a.values()) else 'INCOMPLETE',
        performance_source='independent Finalizer; dual-cap endpoint, not exactly 30 distinct schedules',
        best_of_k_method='exact median of maxima over uniform subsets WITHOUT replacement; pilot K=3 only',
        performance=performance,geomeans=geomeans,relative=relative,costs=costs,diagnostics=diagnostics,
        run_curves=all_curves,aggregate_search_curves=aggregated_curves,
        cost_completeness={a:all(v is not None for v in c.values()) for a,c in costs.items()},
        historical_reference=dict(auxiliary_only=True,comparable=False,records=historical_reference,max_by_kernel=historical_max))
