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
        feedback=dict(m.feedback(f.serials),remaining_budget=base['remaining_budget'],
            parent=dict(state_id=f'S{f.serials[s.base_state_id]}' if s.base_state_id in f.serials else 'NONE',
                speedup=m.scores.get(s.base_state_id,'UNKNOWN')),
            active=dict(state_id=f'S{serial}',speedup=m.scores.get(s.state_id,'UNKNOWN')),
            incumbent=dict(state_id=f'S{f.serials[m.incumbent_state]}',speedup=m.scores[m.incumbent_state]),
            recent_cohort=deepcopy(base.get('cohort_feedback',[])))
        # ROOT access-only metadata is identity-bound; native feasibility stays NOT_PROBED.
        c=build_cse(s,serial=serial,program_id=self.program_id,workload_size=self.size,feedback=feedback,
            record=self.root_access.record_for(s) if self.root_access is not None else None)
        c['history']['recent_rejections']=sanitize([dict(parent_state_id=h['parent_state_id'],
            response=h.get('response'),status=h.get('status'),error=h.get('error'),
            reason=(h.get('transition') or {}).get('reason'),cohort_outcomes=h.get('cohort_outcomes',[]))
            for h in f.history],f.serials)
        self.sink(dict(status='CSE_REBUILT',state=s.to_dict(),registry=deepcopy(f.serials),cse=c))
        return augment_request(base,cse_enabled=self.cse_enabled,cse=c)

    def step(self):
        request=self.request()
        if request is None:return False
        f=self.f
        prepared=self.post.prepare(request,post_index=f.budget.http)
        prepared['payload']=sanitize(prepared['payload'],f.serials)
        # prepare() already counts the exact sanitized request; after sanitation
        # recompute if the transport exposes a tokenizer (real WindowedPost does).
        if hasattr(self.post,'tokenizer'):
            tokens=self.post.tokenizer.apply_chat_template(prepared['payload']['messages'],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
            prepared['input_tokens']=len(tokens['input_ids'] if isinstance(tokens,dict) else tokens)
            if prepared['input_tokens']+prepared['reserved_output_tokens']>prepared['max_model_len']:
                raise ValueError('context window exceeded before POST reservation')
        f.budget.request();self.sink(dict(status='POST_STARTED',http_ordinal=f.budget.http,prepared=prepared))
        response=self.post.send_prepared(prepared)
        f.budget.usage(dict(prompt_tokens=response.get('input_tokens'),completion_tokens=response.get('output_tokens')))
        self.sink(dict(status='POST_FINISHED',http_ordinal=f.budget.http,receipt=response))
        ensure_safe_outcome(response)
        if f.budget.missing_usage:raise RuntimeError('missing model usage: stop and reconcile reserved POST')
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
            final=self.backend.finalize(m.states[m.incumbent_state],m.scores[m.incumbent_state])
            if final.get('status')!='PASS':raise RuntimeError('Finalizer failed')
            result.update(status='PASS',finalizer=final)
        except BaseException as exc:
            self.f.stopped=True;result.update(error=repr(exc));raise
        finally:
            b=self.f.budget;result.update(http=b.http,candidates=b.candidates,input_tokens=b.input_tokens,
                output_tokens=b.output_tokens,missing_usage=b.missing_usage,costs=deepcopy(b.costs),wall_seconds=time.monotonic()-start)
            self.sink(dict(status='RUN_FINISHED',result=result))
        return result
