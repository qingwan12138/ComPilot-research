"""Dependency-injected local adapter. This module supplies no native/HTTP backend."""
from copy import deepcopy
from types import SimpleNamespace
import inspect
from r2.core import Budget, Exhausted
from .grounding import normalize
from r2.billing import formed
from r2.execution import ensure_safe_outcome
from phase2_g import transition as g
from phase2_g.state import State
from .parameters import instantiate
from .filters import parallel_noop, CertifiedFilter, ElfCache
from .state import StateManager
from .prompt import sanitize, payload_bytes


class Foundations:
    def __init__(self,root,*,http_limit=30,candidate_limit=30,event_sink=None):
        if root.prefix:raise ValueError('R3 starts from ROOT')
        self.manager=StateManager(root);self.budget=Budget(http_limit,candidate_limit)
        self.serials={root.state_id:0};self.log=[];self.history=[];self.stopped=False
        self.certified=CertifiedFilter();self.certified.observe(root);self.elf=ElfCache();self.evidence={}
        self.measurements={};self.state_origins={}
        self.event_sink=event_sink or (lambda row:None)

    def reserve_candidate(self):
        self.budget.candidate()
        self.event_sink(dict(status='CANDIDATE_RESERVED',candidate_ordinal=self.budget.candidates))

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
        raw['state_management']=m.feedback(self.serials)
        if self.history and 'idempotence' in self.history[-1]:
            raw['idempotence_feedback']=deepcopy(self.history[-1]['idempotence'])
        if self.history and 'cohort_outcomes' in self.history[-1]:
            raw['cohort_feedback']=deepcopy(self.history[-1]['cohort_outcomes'])
        from .feedback import feedback_view,history_view
        raw['feedback']=feedback_view(self)
        raw['history']=history_view(self.history)
        parent=m.states[m.active_state].base_state_id
        raw['history']['parent_state']=parent if parent in self.serials else 'NONE'
        raw['historical_role_context']=dict(original_program_state='S0',current_roles='SCOPE_GROUPS',
            historical_actions='Roles inside history belong to their recorded parent state, not necessarily the current state.')
        self.log.append(dict(status='REQUEST_INTERNAL',request=deepcopy(raw)))
        return sanitize(raw,self.serials)

    def bytes(self,payload):return payload_bytes(payload,self.serials)

    def _rejected_feedback(self,response,row,parent=None):
        from .feedback import outcome
        parent=parent or self.manager.active_state
        self.history.append(dict(parent_state_id=parent,response=deepcopy(response),
            status=row['status'],error=row.get('reason'),transition=dict(rolled_back=True,reason=row['status']),
            cohort_outcomes=[outcome(dict(row,proposal=response),parent)]))
        if 'members' in row:
            self.history[-1]['idempotence']={k:deepcopy(row[k]) for k in ('status','members','proven_indices','unproven_indices','policy')}
            self.history[-1]['idempotence']['members']=[{k:deepcopy(member[k]) for k in ('index','action','status')} for member in row['members']]

    def _callback(self,row,phase,callback,*args):
        """Keep phase-local receipts and costs even when a callback raises.

        Callbacks may checkpoint via keyword-only record_receipt (phase-cumulative
        counters), or attach partial results via r3_receipt (or r2_receipt).
        Missing partial costs are explicitly UNKNOWN, never claimed as zero.
        """
        receipts=row.setdefault('callback_receipts',{})
        receipts[phase]={'B':1} if phase=='build' else {}
        self.event_sink(dict(status='PHASE_RESERVED',phase=phase,candidate_ordinal=row['candidate_ordinal'],receipt=deepcopy(receipts[phase])))
        progress=False
        def merge(receipt):
            nonlocal progress
            if not isinstance(receipt,dict):raise RuntimeError('callback receipt must be a dictionary')
            progress=True
            receipts[phase].update(deepcopy(receipt))
            row.update({k:v for k,v in receipt.items() if k not in ('B','V','E','physical_cost','state','callback_receipts')})
            if phase=='certify' and 'state' in receipt:row['state']=receipt['state']
            self.event_sink(dict(status='PHASE_RECEIPT',phase=phase,candidate_ordinal=row['candidate_ordinal'],receipt=deepcopy(receipt)))
        try:
            try:supports_progress='record_receipt' in inspect.signature(callback).parameters
            except (ValueError,TypeError):supports_progress=False
            result=callback(*args,record_receipt=merge) if supports_progress else callback(*args)
            merge(result);return result
        except Exception as exc:
            partial=getattr(exc,'r3_receipt',getattr(exc,'r2_receipt',None))
            if isinstance(partial,dict):merge(partial)
            elif not progress:
                row.setdefault('unknown_cost_phases',[]).append(phase)
            raise
        finally:
            for field in ('B','V','E'):
                row[field]=sum(r.get(field,0) for r in receipts.values())
            keys={k for r in receipts.values() for k in r.get('physical_cost',{})}
            row['physical_cost']={k:sum(r.get('physical_cost',{}).get(k,0) for r in receipts.values()) for k in keys}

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
        rows=[];request_parent=self.manager.active_state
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
            if proof['status']!='UNKNOWN':
                self.reserve_candidate();row=dict(proof,candidate_ordinal=self.budget.candidates,B=0,V=0,E=0)
                self._rejected_feedback(response,row)
                self.manager.rejected_attempt()
                self.log.append(row);return [row]
            normalized,mapping=normalize(parent,serial,response,enabled=True,expected_base_id=identity)
            plans,receipt=instantiate(parent,serial,normalized,remaining=self.budget.remaining)
            self.log.append(dict(status='PARAMETER_COHORT',parent_state_id=identity,mapping=mapping,instantiation=receipt,plans=deepcopy(plans)))
        except ValueError as exc:
            self.reserve_candidate()
            self.manager.rejected_attempt()
            row=dict(status=getattr(exc,'status','INVALID_SUBMISSION'),reason=str(exc),candidate_ordinal=self.budget.candidates,B=0,V=0,E=0)
            self._rejected_feedback(response,row,identity if 'identity' in locals() else request_parent)
            self.log.append(row);return [row]
        frozen=parent.to_dict()
        for plan in plans:
            self.reserve_candidate()
            row=dict(candidate_ordinal=self.budget.candidates,parent_state_id=identity,proposal=deepcopy(plan),B=0,V=0,E=0)
            try:
                certification=self._callback(row,'certify',certify,parent,deepcopy(plan));ensure_safe_outcome(row)
                child=row.get('state')
                if child is None:
                    if certification.get('status')=='CERTIFIED':raise RuntimeError('CERTIFIED receipt missing State')
                    continue
                if certification.get('status')!='CERTIFIED' or not isinstance(child,State):
                    raise RuntimeError('State without CERTIFIED receipt')
                if child.base_state_id!=identity:raise RuntimeError('certified state parent mismatch')
                State.from_dict(child.to_dict())
                self.manager.states[child.state_id]=child
                self.serials.setdefault(child.state_id,len(self.serials))
                duplicate=self.certified.observe(child)
                if duplicate:
                    row['certified_filter']=duplicate
                    if duplicate['status']=='CERTIFIED_DUPLICATE':
                        from .feedback import duplicate_reference
                        row.update(duplicate)
                        row['duplicate_of']=duplicate_reference(duplicate['prior_state_id'],self.state_origins)
                        continue
                artifact=self._callback(row,'build',build,child);ensure_safe_outcome(row)
                if artifact.get('status')=='COMPILE_REJECTED':continue
                if not artifact.get('elf_sha256'):
                    row['status']='ARTIFACT_UNAVAILABLE';ensure_safe_outcome(row)
                from .evidence import RuntimeContract
                runtime_contract=contract(artifact) if callable(contract) else contract
                if type(runtime_contract) is not RuntimeContract:
                    raise RuntimeError('trusted runtime evidence contract required')
                bound_contract=runtime_contract.bind(artifact)
                if self.elf.key(artifact['elf_sha256'],bound_contract) is None:
                    raise RuntimeError('invalid ELF SHA-256 or incomplete measurement contract')
                reuse=self.elf.lookup(artifact['elf_sha256'],bound_contract,child.state_id)
                if reuse:row.update(reuse)
                else:
                    evaluation=self._callback(row,'evaluate',evaluate,child,artifact);ensure_safe_outcome(row)
                    bound_contract.validate(evaluation)
                    if evaluation['measurement_status']=='CONFIRMED':
                        self.elf.store(artifact['elf_sha256'],bound_contract,child.state_id,row)
                    else:
                        row['status']='UNCONFIRMED'
            except Exception as exc:
                self.stopped=True;row.update(status='EXECUTION_ERROR',error=repr(exc));raise
            finally:
                if parent.to_dict()!=frozen:
                    self.stopped=True;raise RuntimeError('cohort parent mutated')
                self.budget.record_cost(row);rows.append(row);self.log.append(row)
                self.event_sink(dict(status='CANDIDATE_FINISHED',result=deepcopy(row)))
        valid=[r for r in rows if r.get('validation_status')=='VALID' and r.get('measurement_status')=='CONFIRMED' and r.get('state') is not None]
        if valid:
            import math
            valid=[r for r in valid if type(r.get('speedup')) in (int,float) and math.isfinite(r['speedup']) and r['speedup']>0]
        for r in valid:
            self.manager.retain(identity,r['state'],r['speedup'])
            self.evidence[r['state'].state_id]=deepcopy(r.get('measurement',{}))
        if valid:
            winner=max(valid,key=lambda r:r['speedup'])
            child=winner['state']
            structural=(child.tree!=parent.tree or child.receipt.get('canonical',child.receipt.get('schedule'))!=parent.receipt.get('canonical',parent.receipt.get('schedule')))
            decision=self.manager.observe(identity,child,winner['speedup'],changed=structural,
                evaluation_reused=winner.get('evaluation_reused',False))
            winner['state_decision']=decision
            winner['transition']=dict(winner.get('transition',{}),new_state_id=child.state_id,reason=decision['decision'])
        elif not any(r.get('measurement_status')=='UNCONFIRMED' for r in rows):
            self.manager.rejected_attempt()
        if rows:
            from .feedback import outcome
            outcomes=[outcome(r,identity,self.manager.classifications.get(r['state'].state_id,'UNKNOWN') if r.get('state') is not None else 'UNKNOWN') for r in rows]
            for item in outcomes:
                if item['state_id']!='UNKNOWN' and item['status']!='CERTIFIED_DUPLICATE':
                    self.state_origins.setdefault(item['state_id'],deepcopy(item))
                    if item['validation_status']=='VALID' and item['measurement_status'] in ('CONFIRMED','UNCONFIRMED'):
                        self.measurements[item['state_id']]=deepcopy(item)
            last=max(valid,key=lambda r:r['speedup']) if valid else rows[-1]
            self.history.append(dict(parent_state_id=identity,response=deepcopy(response),status=last.get('status'),
                transition=deepcopy(last.get('transition',{})),measurement=deepcopy(last.get('measurement')),
                measurement_status=last.get('measurement_status'),cohort_outcomes=outcomes))
        return rows
