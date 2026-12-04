"""Shared B/C execution loop. Transport and native work are injected explicitly."""
from copy import deepcopy
from dataclasses import asdict,is_dataclass
import json
import os
from pathlib import Path
import time
from .pipeline import Foundations
from .cse import build_cse,augment_request
from .prompt import sanitize
from r2.execution import ensure_safe_outcome


class Journal:
    def __init__(self,path):
        self.path=Path(path)
        if self.path.exists():raise ValueError('fresh journal required')
        self.path.parent.mkdir(parents=True,exist_ok=True)
    def __call__(self,row):
        def encode(x):
            if hasattr(x,'to_dict'):return x.to_dict()
            if is_dataclass(x):return asdict(x)
            if isinstance(x,Path):return str(x)
            raise TypeError(type(x).__name__)
        with self.path.open('a',encoding='utf8') as stream:
            stream.write(json.dumps(row,ensure_ascii=False,default=encode,allow_nan=False)+'\n');stream.flush();os.fsync(stream.fileno())


class Session:
    def __init__(self,root,backend,post,*,program_id,size='MEDIUM',cse_enabled=True,http_limit=6,candidate_limit=12,sink=None,root_access=None):
        if type(cse_enabled) is not bool:raise ValueError('explicit CSE boolean required')
        self.sink=sink or (lambda r:None)
        self.root_access=root_access
        self.f=Foundations(root,http_limit=http_limit,candidate_limit=candidate_limit,event_sink=self.sink)
        self.backend,self.post=backend,post;self.program_id,self.size=program_id,size;self.cse_enabled=cse_enabled

    def request(self):
        f=self.f;base=f.request()
        if base is None:return None
        m=f.manager;s=m.states[m.active_state];serial=f.serials[s.state_id]
        if base['state_id']!=f'S{serial}' or base['state_version']!=serial:raise ValueError('wire registry identity mismatch')
        if not self.cse_enabled:return base
        feedback=deepcopy(base['feedback'])
        # ROOT access-only metadata is identity-bound; native feasibility stays NOT_PROBED.
        c=build_cse(s,serial=serial,program_id=self.program_id,workload_size=self.size,feedback=feedback,
            record=self.root_access.record_for(s) if self.root_access is not None else None)
        c['history'].update(deepcopy(base['history']))
        self.sink(dict(status='CSE_REBUILT',state=s.to_dict(),registry=deepcopy(f.serials),cse=c))
        return augment_request(base,cse_enabled=self.cse_enabled,cse=c)

    def step(self):
        request=self.request()
        if request is None:return False
        f=self.f
        from phase2_g.messages import WindowExceeded
        try:prepared=self.post.prepare(request,post_index=f.budget.http)
        except WindowExceeded as exc:prepared=exc.evidence
        prepared['payload']=sanitize(prepared['payload'],f.serials)
        # prepare() already counts the exact sanitized request; after sanitation
        # recompute if the transport exposes a tokenizer (real WindowedPost does).
        if hasattr(self.post,'tokenizer'):
            from .context import enforce_window
            window=enforce_window(prepared,self.post.tokenizer)
            self.sink(dict(status='CONTEXT_WINDOW',decision=window['status'],**{k:v for k,v in window.items() if k not in ('prepared','status')}))
            prepared=window['prepared']
            if window['status']=='CONTEXT_BUDGET_EXHAUSTED':
                self.stop_reason='CONTEXT_BUDGET_EXHAUSTED';f.stopped=True
                self.sink(dict(status=self.stop_reason,prepared=prepared))
                return False
        f.budget.request();self.sink(dict(status='POST_STARTED',http_ordinal=f.budget.http,prepared=prepared))
        response=self.post.send_prepared(prepared)
        f.budget.usage(dict(prompt_tokens=response.get('input_tokens'),completion_tokens=response.get('output_tokens')))
        self.sink(dict(status='POST_FINISHED',http_ordinal=f.budget.http,receipt=response))
        ensure_safe_outcome(response)
        if f.budget.missing_usage:raise RuntimeError('missing model usage: stop and reconcile reserved POST')
        if response.get('response')=={'control':'STOP'}:self.stop_reason='MODEL_STOP'
        rows=f.process(response.get('response'),certify=self.backend.certify,build=self.backend.build,
            evaluate=self.backend.evaluate,contract=self.backend.contract)
        self.sink(dict(status='ROUND_FINISHED',http=f.budget.http,candidates=f.budget.candidates,
            costs=deepcopy(f.budget.costs),results=rows,registry=deepcopy(f.serials),active=f.manager.active_state,incumbent=f.manager.incumbent_state))
        return not f.stopped

    def run(self):
        start=time.monotonic();result={'status':'FAIL'}
        try:
            while self.f.budget.http<self.f.budget.http_limit and self.f.budget.remaining and not self.f.stopped:
                if not self.step():break
            m=self.f.manager
            if not hasattr(self,'stop_reason'):
                self.stop_reason='CANDIDATE_BUDGET_EXHAUSTED' if not self.f.budget.remaining else 'HTTP_BUDGET_EXHAUSTED'
            # Observations, not additional early-stop or exploration policies.
            candidates=[r for r in self.f.log if 'candidate_ordinal' in r]
            certified=[r for r in candidates if r.get('state') is not None]
            measured=[r for r in certified if r.get('validation_status')=='VALID' and r.get('measurement_status')=='CONFIRMED']
            outcomes=[]
            if candidates and not certified:outcomes.append('NO_LEGAL_CANDIDATE')
            if measured and all(r['speedup']<m.scores[r['parent_state_id']] for r in measured):outcomes.append('ALL_CANDIDATES_DEGRADED')
            final=self.backend.finalize(m.states[m.incumbent_state],m.scores[m.incumbent_state])
            if final.get('status')!='PASS':raise RuntimeError('Finalizer failed')
            result.update(status='PASS',finalizer=final,stop_reason=self.stop_reason,search_outcomes=outcomes)
        except BaseException as exc:
            self.f.stopped=True;result.update(error=repr(exc));raise
        finally:
            b=self.f.budget;result.update(http=b.http,candidates=b.candidates,input_tokens=b.input_tokens,
                output_tokens=b.output_tokens,missing_usage=b.missing_usage,costs=deepcopy(b.costs),wall_seconds=time.monotonic()-start)
            self.sink(dict(status='RUN_FINISHED',result=result))
        return result
