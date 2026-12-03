"""Explicit run driver and durable lifecycle records; no work at import time."""
from copy import deepcopy
from pathlib import Path
import json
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
