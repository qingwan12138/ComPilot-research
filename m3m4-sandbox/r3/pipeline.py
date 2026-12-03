"""Dependency-injected local adapter. This module supplies no native/HTTP backend."""
from copy import deepcopy
from types import SimpleNamespace
from r2.core import Budget, Exhausted, normalize
from r2.billing import formed
from r2.execution import ensure_safe_outcome
from phase2_g import transition as g
from .parameters import instantiate
from .filters import parallel_noop, CertifiedFilter, ElfCache
from .state import StateManager
from .prompt import sanitize, payload_bytes


class Foundations:
    def __init__(self,root,*,http_limit=30,candidate_limit=30):
        if root.prefix:raise ValueError('R3 starts from ROOT')
        self.manager=StateManager(root);self.budget=Budget(http_limit,candidate_limit)
        self.serials={root.state_id:0};self.log=[];self.history=[];self.stopped=False
        self.certified=CertifiedFilter();self.certified.observe(root);self.elf=ElfCache();self.evidence={}

    def request(self):
        if self.stopped or not self.budget.remaining or self.budget.http>=self.budget.http_limit:return None
        from phase2_g.controller import GroundedController, performance
        from m3_search.selector import DEFAULT_MIN_PAIRED_BLOCKS
        m=self.manager
        def summary(identity,numbers):
            return dict(node_id=identity,state_id=f'S{numbers[identity]}',
                        performance=performance(self.evidence.get(identity,{}),DEFAULT_MIN_PAIRED_BLOCKS))
        view=SimpleNamespace(mode='A+G',root=m.base_state,incumbent=m.incumbent_state,
            states=m.states,history=self.history,config=SimpleNamespace(min_paired_blocks=DEFAULT_MIN_PAIRED_BLOCKS),
            _parent=lambda:SimpleNamespace(node_id=m.active_state),_state_numbers=lambda:dict(self.serials),_state_summary=summary)
        raw=GroundedController.request(view)
        raw['remaining_budget']=dict(http=self.budget.http_limit-self.budget.http,candidates=self.budget.remaining)
        self.log.append(dict(status='REQUEST_INTERNAL',request=deepcopy(raw)))
        return sanitize(raw,self.serials)

    def bytes(self,payload):return payload_bytes(payload,self.serials)

    def _rejected_feedback(self,response,row):
        self.history.append(dict(parent_state_id=self.manager.active_state,response=deepcopy(response),
            status=row['status'],error=row.get('reason'),transition=dict(rolled_back=True,reason=row['status'])))

    def process(self,response,*,certify,build,evaluate,contract):
        """A decoded reply, with transport reservation performed separately.

        certify(parent, normalized) returns a certified State receipt; build(state)
        returns artifact evidence; evaluate(state, artifact) returns VALID measurement.
        Each callback's physical B/V/E and certification costs must be reported.
        """
        if self.stopped or not self.budget.remaining:raise Exhausted('stopped/exhausted')
        if isinstance(response,dict) and response=={'control':'STOP'}:
            self.stopped=True;return []
        if isinstance(response,dict) and response in ({'control':'RESET_ROOT'},{'control':'REVERT_INCUMBENT'}):
            self.manager.active_state=self.manager.base_state if response['control']=='RESET_ROOT' else self.manager.incumbent_state
            self.manager.branch=None;self.log.append(deepcopy(response));return []
        if not formed(response,'C'):
            self.log.append(dict(status='NO_PROPOSAL'));return []
        rows=[]
        try:
            wanted=response.get('base_state_id')
            inverse={f'S{v}':k for k,v in self.serials.items()}
            if wanted not in inverse:raise g.Rejection('STALE_STATE','unknown short state')
            identity=inverse[wanted]
            parent=self.manager.states[identity];serial=self.serials[identity]
            if response.get('state_version')!=serial:raise g.Rejection('STALE_STATE','version mismatch')
            if identity!=self.manager.active_state:
                self.manager.select(identity,remaining=self.budget.remaining)
            proof=parallel_noop(parent,response,serial)
            if proof:
                self.budget.candidate();row=dict(proof,candidate_ordinal=self.budget.candidates,B=0,V=0,E=0)
                self._rejected_feedback(response,row)
                self.manager.rejected_attempt()
                self.log.append(row);return [row]
            normalized,mapping=normalize(parent,serial,response,enabled=True,expected_base_id=identity)
            plans,receipt=instantiate(parent,serial,normalized,remaining=self.budget.remaining)
            self.log.append(dict(status='PARAMETER_COHORT',parent_state_id=identity,mapping=mapping,instantiation=receipt,plans=deepcopy(plans)))
        except ValueError as exc:
            self.budget.candidate()
            self.manager.rejected_attempt()
            row=dict(status=getattr(exc,'status','INVALID_SUBMISSION'),reason=str(exc),candidate_ordinal=self.budget.candidates,B=0,V=0,E=0)
            self._rejected_feedback(response,row)
            self.log.append(row);return [row]
        frozen=parent.to_dict()
        for plan in plans:
            self.budget.candidate()
            row=dict(candidate_ordinal=self.budget.candidates,parent_state_id=identity,proposal=deepcopy(plan),B=0,V=0,E=0)
            try:
                row.update(certify(parent,deepcopy(plan)));ensure_safe_outcome(row)
                child=row.get('state')
                if child is None:continue
                self.manager.states[child.state_id]=child
                self.serials.setdefault(child.state_id,len(self.serials))
                duplicate=self.certified.observe(child)
                if duplicate:
                    row.update(duplicate);continue
                artifact=build(child);row.update(artifact);ensure_safe_outcome(row)
                if artifact.get('status')=='COMPILE_REJECTED':continue
                if not artifact.get('elf_sha256'):
                    row['status']='ARTIFACT_UNAVAILABLE';ensure_safe_outcome(row)
                reuse=self.elf.lookup(artifact['elf_sha256'],contract,child.state_id)
                if reuse:row.update(reuse)
                else:
                    row.update(evaluate(child,artifact));ensure_safe_outcome(row)
                    self.elf.store(artifact['elf_sha256'],contract,child.state_id,row)
            except Exception as exc:
                self.stopped=True;row.update(status='EXECUTION_ERROR',error=repr(exc));raise
            finally:
                if parent.to_dict()!=frozen:
                    self.stopped=True;raise RuntimeError('cohort parent mutated')
                self.budget.record_cost(row);rows.append(row);self.log.append(row)
        valid=[r for r in rows if r.get('validation_status')=='VALID' and r.get('measurement_status')=='CONFIRMED' and r.get('state') is not None]
        if valid:
            import math
            valid=[r for r in valid if type(r.get('speedup')) in (int,float) and math.isfinite(r['speedup']) and r['speedup']>0]
        for r in valid:
            self.manager.scores[r['state'].state_id]=r['speedup']
            self.evidence[r['state'].state_id]=deepcopy(r.get('measurement',{}))
        if valid:
            winner=max(valid,key=lambda r:r['speedup'])
            child=winner['state']
            structural=(child.tree!=parent.tree or child.receipt.get('canonical',child.receipt.get('schedule'))!=parent.receipt.get('canonical',parent.receipt.get('schedule')))
            decision=self.manager.observe(identity,child,winner['speedup'],changed=structural)
            winner['state_decision']=decision
            winner['transition']=dict(winner.get('transition',{}),new_state_id=child.state_id,reason=decision['decision'])
        else:self.manager.rejected_attempt()
        if rows:
            last=max(valid,key=lambda r:r['speedup']) if valid else rows[-1]
            self.history.append(dict(parent_state_id=identity,response=deepcopy(response),status=last.get('status'),
                transition=deepcopy(last.get('transition',{})),measurement=deepcopy(last.get('measurement')),
                measurement_status=last.get('measurement_status')))
        return rows
