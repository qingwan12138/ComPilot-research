"""Deterministic conversion of durable R2 lifecycle logs to evaluation evidence."""
import hashlib
import json
import math
from pathlib import Path
from .evaluation import curves,PHYSICAL


def read(path):return json.loads(Path(path).read_bytes())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def native_illegal(value):
    if isinstance(value,dict):
        return value.get('legality') is False or any(native_illegal(v) for v in value.values())
    if isinstance(value,list):return any(map(native_illegal,value))
    return False


def attempt(event):
    a=event.get('status') in ('A_ATTEMPT','A_ROW')
    row=(event.get('row') or {}) if a else event
    measurement=row.get('measurement') or {};validation=row.get('validation') or {}
    state=event.get('certified_state') or row.get('certified_state') or {}
    transition=row.get('transition') or {}
    certified=bool(state) or transition.get('status')=='CERTIFIED'
    canonical=(state.get('receipt') or {}).get('canonical') if state else row.get('canonical')
    identity_source='native_canonical' if canonical is not None else None
    if canonical is None and (transition.get('status')=='CERTIFIED' or transition.get('transition_status')=='CERTIFIED'):
        canonical=transition.get('canonical')
        if canonical is not None:identity_source='certified_transition_canonical'
    full=event.get('full_schedule',row.get('full_schedule'))
    if full is None and state:full=state.get('prefix')
    full_dsl=None
    if isinstance(full,(list,tuple)) and full and all(isinstance(s,str) and s.strip() for s in full):full_dsl='+'.join(full)
    elif a and isinstance(row.get('canonical_schedule'),str) and row['canonical_schedule'].strip():full_dsl=row['canonical_schedule']
    if canonical is None and full_dsl is not None:
        canonical={'complete_dsl':full_dsl};identity_source='full_schedule_dsl'
    physical=event.get('physical_cost') or {}
    if a and not physical:physical=row.get('ledger_delta') or {}
    pending=event.get('status') in ('CANDIDATE_STARTED','A_POST_RECEIPT')
    out=dict(ordinal=event['candidate_ordinal'],http=event['http'],raw_status=row.get('status',event.get('status')),
        schedule_id=hashlib.sha256(json.dumps(canonical,sort_keys=True,separators=(',',':')).encode()).hexdigest() if canonical is not None else None,
        schedule_identity_source=identity_source or 'UNKNOWN',
        full_schedule_dsl=full_dsl,
        g3_status='CERTIFIED' if certified else ('UNKNOWN' if pending or physical.get('g3_binder_calls') is None else
            ('REJECTED' if physical['g3_binder_calls']>0 else 'NOT_REACHED')),
        native_legality='LEGAL' if certified else ('ILLEGAL' if native_illegal(transition) else 'UNKNOWN'),
        validation_status=row.get('validation_status',validation.get('validation_status')),
        measurement_status=row.get('measurement_status',measurement.get('measurement_status')),
        speedup=row.get('speedup',measurement.get('paired_speedup')))
    for key in PHYSICAL:
        out[key]=event.get(key) if key in ('B','V','E') else physical.get(key)
        if a and key in ('B','V','E') and key not in event:out[key]=(row.get('ledger_delta') or {}).get(key)
    return out


def p_coverage(events):
    """Require an executed, non-original member of the same parameter cohort; no speedup threshold."""
    groups={};witnesses=[]
    for event in events:
        group=event.get('cohort_id')
        if event.get('status')=='PARAMETER_COHORT':
            if group in groups:raise ValueError('duplicate parameter cohort ID')
            groups[group]=event
            continue
        header=groups.get(group)
        if not header or event.get('status') not in ('CONFIRMED','UNCONFIRMED'):continue
        plans=header.get('planned_proposals',[]);instantiation=header.get('instantiation') or {};index=event.get('candidate_index')
        if (instantiation.get('status')!='INSTANTIATED' or instantiation.get('emitted')!=len(plans)
            or type(index) is not int or not 1<=index<len(plans)):continue
        if (event.get('parent_state_id')!=header.get('base_state_id') or event.get('http')!=header.get('http')
            or event.get('candidate_ordinal')!=header.get('first_candidate_ordinal',-1)+index
            or event.get('proposal')!=plans[index] or plans[index]==plans[0]):continue
        transition=event.get('transition') or {};validation=event.get('validation') or {};measurement=event.get('measurement') or {}
        if (transition.get('transition_status',transition.get('status'))!='CERTIFIED' or not event.get('certified_state')
            or any(type(event.get(k)) is not int or event[k]<1 for k in ('B','V','E'))
            or event.get('validation_status')!='VALID' or validation.get('validation_status')!='VALID'
            or event.get('measurement_status') not in ('CONFIRMED','UNCONFIRMED')
            or measurement.get('measurement_status')!=event.get('measurement_status')):continue
        blocks=measurement.get('paired_blocks')
        if (not isinstance(blocks,list) or not blocks or any(not isinstance(b,(list,tuple)) or len(b)!=2
            or any(type(t) not in (int,float) or not math.isfinite(t) or t<=0 for t in b) for b in blocks)):continue
        if (not measurement.get('measurement_ref') or not isinstance(measurement.get('paired_raw_sha256'),str)
            or len(measurement['paired_raw_sha256'])!=64 or not isinstance(event.get('elf_sha256'),str)
            or len(event['elf_sha256'])!=64):continue
        witnesses.append(dict(cohort_id=group,candidate_ordinal=event['candidate_ordinal'],candidate_index=index,
            parent_state_id=event['parent_state_id'],elf_sha256=event['elf_sha256'],measurement_ref=measurement['measurement_ref'],
            paired_raw_sha256=measurement['paired_raw_sha256']))
    return dict(status='PASS' if witnesses else 'UNKNOWN',witnesses=witnesses)


def export_run(spec,folder,mode):
    folder=Path(folder);events=[]
    path=folder/'events.jsonl'
    if path.exists():
        # A torn final line is not silently discarded: operator must preserve and reconcile it.
        events=[json.loads(line) for line in path.read_text(encoding='utf8').splitlines()]
    starts=[e for e in events if e.get('status')=='RUN_START']
    if starts and (len(starts)!=1 or starts[0]['spec']!=spec or starts[0]['experiment_mode']!=mode):
        raise ValueError('run identity differs from experiment plan')
    ends=[e for e in events if e.get('status')=='RUN_END']
    if len(ends)>1:raise ValueError('duplicate run end')
    end=ends[0] if ends else {};ledger=end.get('ledger',{});selected={}
    for e in events:
        n=e.get('candidate_ordinal')
        if n is not None:
            if type(n) is not int or n<1:raise ValueError('invalid candidate ordinal')
            selected[n]=e
    rows=[attempt(selected[n]) for n in sorted(selected)]
    aliases={}
    for r in rows:
        if r['full_schedule_dsl'] and r['schedule_identity_source'] in ('native_canonical','certified_transition_canonical'):
            aliases.setdefault(r['full_schedule_dsl'],set()).add(r['schedule_id'])
    for r in rows:
        matches=aliases.get(r['full_schedule_dsl'],set())
        if r['schedule_identity_source']=='full_schedule_dsl' and matches:
            r['schedule_id']=next(iter(matches)) if len(matches)==1 else None
            r['schedule_identity_source']='full_dsl_matched_native_canonical' if len(matches)==1 else 'UNKNOWN'
    if [r['ordinal'] for r in rows]!=list(range(1,len(rows)+1)):raise ValueError('candidate records have gaps')
    if ends and ledger['candidates']!=len(rows):raise ValueError('candidate ledger differs from raw evidence')
    observed_http=sum(e.get('status')=='POST_STARTED' for e in events)
    if ends and ledger['http']!=observed_http:raise ValueError('HTTP ledger differs from durable POST reservations')
    final=end.get('finalizer') or {}
    unknown_usage=not ends or bool(ledger.get('missing_usage'))
    result=dict(id=spec['id'],arm=spec['arm'],kernel=spec['kernel'],size=spec['size'],seed=spec['seed'],
        termination=end.get('termination','INTERRUPTED' if events else 'NOT_STARTED'),
        max_http_requests=spec['max_http_requests'],max_candidate_attempts=spec['max_candidate_attempts'],
        finalizer_status=final.get('status','UNKNOWN'),final_confirmed_speedup=final.get('final_confirmed_speedup'),
        http_requests=observed_http,input_tokens=0 if spec['arm']=='D' else (None if unknown_usage else ledger['input_tokens']),
        output_tokens=0 if spec['arm']=='D' else (None if unknown_usage else ledger['output_tokens']),
        search_wall_seconds=end.get('search_wall_seconds'),attempts=rows,
        setup_certification_costs=starts[0].get('setup_certification_costs') if starts else None,
        finalizer_receipt=final,error=end.get('error'),result=end.get('result','UNKNOWN'))
    if ends and (folder/'run-end.json').exists() and read(folder/'run-end.json')!=end:raise ValueError('run-end copy differs')
    return result


def export_experiment(folder):
    folder=Path(folder).resolve();index=read(folder/'experiment.json');runs=[];refs={}
    def register(path):
        path=path.resolve()
        if not path.is_relative_to(folder):raise ValueError('evidence escaped experiment directory')
        name=path.relative_to(folder).as_posix();refs[name]=dict(path=name,sha256=sha(path));return name
    plan_ref=register(folder/'experiment.json')
    experiment_end=read(folder/'experiment-end.json') if (folder/'experiment-end.json').exists() else {'status':'UNKNOWN'}
    for name in ('experiment-end.json','preflight.json','environment-fingerprint.json','r2-smoke-gate.json'):
        if (folder/name).is_file():register(folder/name)
    for spec in index['runs']:
        # Run IDs are fixed plan values, never arbitrary traversal paths.
        if Path(spec['id']).name!=spec['id'] or '/' in spec['id'] or '\\' in spec['id']:raise ValueError('invalid run ID')
        location=folder/'runs'/spec['id'];run=export_run(spec,location,index['experiment_mode'])
        run['evidence_paths']=[plan_ref]+[register(p) for p in sorted(location.rglob('*')) if p.is_file() and p.suffix in ('.json','.jsonl')]
        runs.append(run)
    return dict(mode=index['provenance'],experiment_mode=index['experiment_mode'],runs=runs,evidence=list(refs.values()),
                export_schema='r2-raw-export-v1',manifest_sha256=index['manifest_sha256'],experiment_result=experiment_end)


def smoke_summary(runs):
    expected={(k,a) for k in ('gemm','3mm') for a in 'ABCD'}
    if len(runs)!=8 or {(r['kernel'],r['arm']) for r in runs}!=expected or any(r['seed']!=5 for r in runs):
        raise ValueError('require exactly eight seed-5 smoke runs')
    result=[]
    for r in runs:
        if r['max_http_requests']!=(0 if r['arm']=='D' else 3) or r['max_candidate_attempts']!=4:
            raise ValueError('smoke budgets differ')
        c=curves(r)
        for axis in ('candidate_attempts','distinct_schedules','http_requests'):
            if c[axis] is not None:c[axis]=c[axis][:1+(3 if axis=='http_requests' else 4)]
        result.append(dict(r,curves=c))
    return dict(schema='r2-smoke-evaluation-v1',status='PASS' if all(r['result']=='PASS' for r in runs) else 'INCOMPLETE',
                runs=result,note='Smoke only; no @30 or Best-of-3 performance claim')
