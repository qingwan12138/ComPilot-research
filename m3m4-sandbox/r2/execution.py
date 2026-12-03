"""Explicit run driver and durable lifecycle records; no work at import time."""
from copy import deepcopy
from pathlib import Path
import json
import hashlib
import time


def ensure_safe_outcome(row):
    """Uniform stop boundary; ordinary search rejection and noisy results are not failures."""
    fatal={'HOOK_ERROR','ARTIFACT_UNAVAILABLE','INVALID','UNKNOWN','VALIDATION_UNAVAILABLE',
           'INVALID_VALIDATION_RECEIPT','INVALID_MEASUREMENT_RECEIPT','INVALID_COMPILER_RECEIPT',
           'MEASUREMENT_UNAVAILABLE','HTTP_ERROR','TRANSPORT_ERROR','TRANSPORT_FAILURE',
           'EXECUTION_ERROR','RESOURCE_STOP'}
    def receipt_failure(receipt):
        if not isinstance(receipt,dict):return None
        for field in ('status','transition_status'):
            if receipt.get(field) in fatal:return receipt[field]
        if any(c.get('exception') for c in receipt.get('calls',[]) if isinstance(c,dict)):
            return 'NATIVE_CALL_EXCEPTION'
        for step in receipt.get('steps',[]):
            result=receipt_failure(step.get('compiler_receipt'))
            if result:return result
        return None
    reason=receipt_failure(row) or receipt_failure(row.get('transition'))
    validation=row.get('validation') or {}
    for status in (row.get('validation_status'),validation.get('validation_status',validation.get('status'))):
        if status is not None and status!='VALID':reason=reason or 'VALIDATION_'+str(status)
    measurement=row.get('measurement') or {}
    for status in (row.get('measurement_status'),measurement.get('measurement_status')):
        if status is not None and status not in ('CONFIRMED','UNCONFIRMED','UNMEASURED','NOISY_RETRY_EXHAUSTED'):
            reason=reason or 'MEASUREMENT_'+str(status)
    if reason:
        error=RuntimeError('R2_STOP: '+reason)
        error.r2_receipt=dict(row,fatal_status=reason)
        raise error


def plan(mode,manifest,max_http_requests=None,max_candidate_attempts=None):
    if mode not in ('smoke','pilot'):raise ValueError('unknown experiment mode')
    h,c=(3,4) if mode=='smoke' else (30,30)
    if max_http_requests not in (None,h) or max_candidate_attempts not in (None,c):
        raise ValueError('CLI budgets must match the frozen mode; no silent override')
    if mode=='pilot':rows=deepcopy(manifest['runs'])
    else:rows=[dict(id=f'smoke-{k}-MEDIUM-s5-{a}',arm=a,kernel=k,size='MEDIUM',seed=5,
                   g11=a!='A',parameters=a in 'CD') for k in ('gemm','3mm') for a in 'ABCD']
    for row in rows:row.update(max_http_requests=0 if row['arm']=='D' else h,max_candidate_attempts=c)
    return rows


def write(path,value):
    from phase2_g.runner import _write_json
    _write_json(Path(path),value)


def validate_waiver_options(mode,enabled,reason):
    if enabled and (mode!='pilot' or not isinstance(reason,str) or not reason.strip()):
        raise ValueError('smoke waiver requires pilot mode and a nonempty reason')
    if not enabled and reason is not None:
        raise ValueError('smoke waiver reason requires explicit allow flag')


def validate_smoke_gate(path,*,head,manifest,hardware,allow_unknown=False,reason=None,supplement=None):
    """Read-only admission: waive only the explicitly sealed coverage gap, never a failed run."""
    validate_waiver_options('pilot',allow_unknown,reason)
    if allow_unknown and supplement is None:raise ValueError('UNKNOWN requires supplemental functional acceptance (--smoke-supplement)')
    path=Path(path);raw=path.read_bytes();gate=json.loads(raw)
    if gate.get('hardware')!=hardware:raise ValueError('smoke hardware/boot differs')
    if not allow_unknown:
        if gate.get('status')!='PASS' or gate.get('commit')!=head or gate.get('manifest_sha256')!=manifest['sha256']:
            raise ValueError('smoke gate is not PASS for identical code/manifest/hardware')
        return None
    anchor=manifest.get('smoke_coverage_waiver',{})
    if (gate.get('status')!='UNKNOWN' or gate.get('token_accounting') is not True
        or any(type(gate.get(k)) is not bool for k in ('native_coverage','p_expansion_coverage'))
        or all(gate[k] for k in ('native_coverage','p_expansion_coverage'))
        or gate.get('automatic_pilot_start') is not False):
        raise ValueError('only native/P coverage UNKNOWN with valid token accounting can be waived')
    digest=hashlib.sha256(raw).hexdigest()
    if (digest!=anchor.get('gate_sha256') or gate.get('commit')!=anchor.get('smoke_commit')
        or gate.get('manifest_sha256')!=anchor.get('smoke_manifest_sha256')):
        raise ValueError('smoke gate differs from explicitly approved sealed evidence')
    from .export import export_experiment,smoke_summary
    folder=path.parent;normalized=(folder/'normalized-evidence.json').read_bytes()
    if hashlib.sha256(normalized).hexdigest()!=anchor.get('normalized_sha256'):
        raise ValueError('smoke normalized evidence seal differs')
    evidence=export_experiment(folder)
    regenerated=json.dumps(evidence,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    if normalized!=regenerated:raise ValueError('smoke raw evidence differs from normalized export')
    if evidence.get('mode')!='real' or smoke_summary(evidence['runs'])['status']!='PASS':
        raise ValueError('smoke runs/budgets/Finalizers are not all complete')
    expected=dict(status='FAIL',completed_runs=8,error='smoke native coverage UNKNOWN',smoke_gate_status='UNKNOWN')
    if evidence.get('experiment_result')!=expected or json.loads((folder/'preflight.json').read_bytes()).get('status')!='PASS':
        raise ValueError('smoke has a non-coverage failure or missing preflight')
    for run in evidence['runs']:
        if (run.get('result')!='PASS' or run.get('error') is not None or run['finalizer_status']!='PASS'
            or run['finalizer_receipt'].get('status')!='PASS'
            or run.get('input_tokens') is None or run.get('output_tokens') is None):
            raise ValueError('smoke Finalizer/infrastructure/token failure cannot be waived')
        events=[json.loads(line) for line in (folder/'runs'/run['id']/'events.jsonl').read_text(encoding='utf8').splitlines()]
        def reject_faults(value):
            if isinstance(value,dict):
                if value.get('exception') or value.get('fatal_status'):
                    raise ValueError('smoke nested infrastructure exception cannot be waived')
                for key in ('status','transition_status'):
                    if value.get(key) in ('HOOK_ERROR','ARTIFACT_UNAVAILABLE','INVALID','EXECUTION_ERROR','HTTP_ERROR',
                        'TRANSPORT_ERROR','TRANSPORT_FAILURE','RESOURCE_STOP','MEASUREMENT_UNAVAILABLE',
                        'INVALID_VALIDATION_RECEIPT','INVALID_COMPILER_RECEIPT','INVALID_MEASUREMENT_RECEIPT'):
                        raise ValueError('smoke nested infrastructure/validation failure cannot be waived')
                for key,item in value.items():
                    if key not in ('raw_request','raw_response','original_response','proposal','submission'):reject_faults(item)
            elif isinstance(value,list):
                for item in value:reject_faults(item)
        for event in events:
            if event.get('candidate_ordinal') is not None:
                row=event.get('row') or event
                ensure_safe_outcome(row);reject_faults(row)
    from scripts.accept_r2_gemm_supplement import validate_record
    supplemental=validate_record(supplement,hardware=hardware,smoke_sha=digest,head=head)
    return dict(smoke_gate_sha256=digest,smoke_commit=gate['commit'],pilot_commit=head,
                admission='original_UNKNOWN_plus_functional_PASS',supplement=supplemental,
                original_status=gate['status'],waiver_reason=reason,
                waived_coverage_fields=[k for k in ('native_coverage','p_expansion_coverage') if not gate[k]],
                normalized_sha256=anchor['normalized_sha256'])


def experiment_record(mode,head,manifest,rows,waiver=None):
    value=dict(experiment_mode=mode,provenance='real',commit=head,manifest_sha256=manifest['sha256'],runs=rows)
    if waiver is not None:value['smoke_waiver']=deepcopy(waiver)
    return value


def run_one(spec,folder,runtime,post,*,mode,provenance='real',executor_factory=None,controller_factory=None):
    """Runtime is already initialized; search wall excludes setup and Finalizer."""
    from phase2_g.runner import CompleteController
    from phase2_g.transition import physical_cost_delta
    from .core import Coordinator,FrozenAAdapter
    from .native import JsonlSink,NativeExecutor
    executor_factory=executor_factory or NativeExecutor
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    sink=JsonlSink(folder/'events.jsonl');arm=spec['arm']
    sink(dict(status='RUN_START',spec=spec,experiment_mode=mode,provenance=provenance,
              root_state=runtime.root_state.to_dict(),setup_certification_costs=
              runtime.engine.cost_snapshot() if hasattr(runtime,'engine') else None))
    budget_args=dict(max_http_requests=spec['max_http_requests'],max_candidate_attempts=spec['max_candidate_attempts'])
    controller=None
    if arm=='A':
        cls=controller_factory or CompleteController
        controller=cls('A+',runtime.root_node,runtime.root_state,runtime.scope,runtime.config,
                       folder/'controller',baseline=runtime.baseline)
        controller.runtime=runtime
        if hasattr(runtime,'guard_cache'):controller.cache=runtime.guard_cache(controller.cache)
        driver=FrozenAAdapter(controller,sink=sink,**budget_args)
    else:driver=Coordinator(arm,runtime.root_state,sink,**budget_args)
    executor=executor_factory(runtime);started=time.monotonic()
    termination='INTERRUPTED';failure=None;final=None
    try:
        while True:
            b=driver.budget
            if (controller.stopped if controller else driver.stopped):
                termination='STOP';break
            if not b.remaining or (arm!='D' and b.http>=b.http_limit):
                termination='BUDGET_EXHAUSTED';break
            if controller:
                before=runtime.engine.cost_snapshot();counts=dict(B=0,V=0,E=0)
                def call(key,fn,*args):
                    counts[key]+=1;return fn(*args)
                ordinal=b.candidates;row=None
                try:
                    row=driver.run_round(post,engine=runtime.engine,
                        build=lambda s:call('B',runtime.build,s),verify=lambda s:call('V',runtime.verify,s),
                        measure=lambda s,v:call('E',runtime.measure,s,v),bind_node=getattr(runtime,'bind_node',None))
                finally:
                    if b.candidates>ordinal:
                        # This record replaces the corresponding A_ROW, not a second attempt.
                        state=controller.states.get((row or {}).get('child_id'))
                        sink(dict(status='A_ATTEMPT',candidate_ordinal=b.candidates,http=b.http,row=row,
                            certified_state=state.to_dict() if state else None,**counts,
                            physical_cost=physical_cost_delta(before,runtime.engine.cost_snapshot())))
                if row:ensure_safe_outcome(row)
                if hasattr(runtime,'audit_evidence'):runtime.audit_evidence(controller)
            else:driver.round(post,executor)
    except Exception as error:failure=repr(error)
    search_seconds=time.monotonic()-started
    sink(dict(status='SEARCH_END',termination=termination,error=failure,ledger=deepcopy(vars(driver.budget)),
              search_wall_seconds=search_seconds))
    if failure is None:
        try:
            final=runtime.finalize(controller) if controller else executor.finalize(driver.incumbent,driver.best,folder/'finalization')
            if not isinstance(final,dict) or final.get('status')!='PASS':raise RuntimeError('FINALIZER_FAILED')
        except Exception as error:
            failure=repr(error)
            if final is None:final=getattr(error,'r2_finalizer',dict(status='FAIL',error=failure,final_confirmed_speedup=None))
    end=dict(status='RUN_END',spec=spec,experiment_mode=mode,provenance=provenance,
        termination=termination,search_wall_seconds=search_seconds,ledger=deepcopy(vars(driver.budget)),
        finalizer=final,error=failure,result='FAIL' if failure else 'PASS')
    sink(end);write(folder/'run-end.json',end)
    return end
