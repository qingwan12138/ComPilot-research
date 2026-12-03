"""Explicit native callback adapter. Importing this module executes nothing."""
import json
from pathlib import Path
import time
import os

from .core import execute_cohort
from phase2_g.transition import native_submission, physical_cost_delta


class JsonlSink:
    def __init__(self,path):
        self.path=Path(path)
        if self.path.exists():raise ValueError('fresh evidence path required')
    def reserve(self,row):
        self(row)
    def __call__(self,row):
        with self.path.open('a',encoding='utf8') as f:
            f.write(json.dumps(row,ensure_ascii=False,allow_nan=False,
                default=lambda v:v.to_dict())+'\n')
            f.flush()
            os.fsync(f.fileno())


class NativeExecutor:
    def __init__(self,runtime):
        self.runtime=runtime;self.canonicals=set();self.builds={}

    def __call__(self,base,response):
        from .execution import ensure_safe_outcome
        runtime=self.runtime;before=runtime.engine.cost_snapshot();start=time.monotonic()
        row=dict(B=0,V=0,E=0)
        try:
            submission=native_submission(base,response['state_version'],{k:v for k,v in response.items() if k!='control'})
            if hasattr(runtime.engine,'preview'):
                try:row['full_schedule']=list(runtime.engine.preview(base,submission))
                except ValueError:pass  # Identity remains UNKNOWN; preserve the original rejection path.
            transition=runtime.engine.apply(base,submission)
            row.update(status=transition.status,transition=transition.receipt)
            ensure_safe_outcome(row)
            if transition.status!='CERTIFIED':return row
            state=transition.state;canonical=state.receipt['canonical']
            row.update(certified_state=state.to_dict(),canonical=canonical)
            if canonical in self.canonicals:
                row['status']='DUPLICATE';return row
            self.canonicals.add(canonical)
            row['B']+=1;build=runtime.build(state)
            if not hasattr(build,'intact'):
                row['status']=getattr(build,'status','HOOK_ERROR')
                ensure_safe_outcome(row)
                return row
            if not build.intact():raise RuntimeError('artifact identity changed')
            row.update(elf_sha256=build.key.artifact.so_sha256)
            row['V']+=1;validation=runtime.verify(build)
            row.update(validation=validation,validation_status=validation.get('validation_status'))
            if row['validation_status']!='VALID':raise RuntimeError('numerical verification failed')
            row['E']+=1;measurement=runtime.measure(build,validation)
            row.update(measurement=measurement,measurement_status=measurement.get('measurement_status'),
                speedup=measurement.get('paired_speedup'),state=state,status=measurement.get('measurement_status'))
            if row['measurement_status'] not in ('CONFIRMED','UNCONFIRMED'):
                raise RuntimeError('measurement unavailable: stop and preserve evidence')
            self.builds[state.state_id]=build
            return row
        except Exception as exc:
            exc.r2_receipt=row
            raise
        finally:
            row.update(physical_cost=physical_cost_delta(before,runtime.engine.cost_snapshot()),
                       native_wall_seconds=time.monotonic()-start)

    def finalize(self,state,speedup,folder):
        from phase2_g.finalizer import Finalizer
        from phase2_g.native_runner import timing_lock
        r=self.runtime
        build=r.baseline[0] if state.state_id==r.root_state.state_id else self.builds[state.state_id]
        result=Finalizer(folder=folder,baseline=r.baseline[0],selected=build,selected_schedule=state.prefix,
            selected_canonical=state.receipt['canonical'],search_seed=r.b.seed,
            search_incumbent_speedup=speedup,baseline_latency_ms=r.baseline[2]['latency_ms'],
            measurement=r.b.measure,timing_lock=lambda:timing_lock(r.lock)).run()
        if result['status']!='PASS':
            error=RuntimeError('FINALIZER_FAILED: evidence retained')
            error.r2_finalizer=result
            raise error
        return result
