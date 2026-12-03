"""Bounded coordinate normalization and parameter cohorts over frozen G2/G3.

Inputs are trusted compiler states and untrusted decoded proposals. No transport,
model, archived winner, cost model, tree selection or workload-specific policy.
"""
from copy import deepcopy
from dataclasses import dataclass
import itertools
import math
import re
import time
from types import SimpleNamespace

from phase2_g import transition as g
from .billing import formed


@dataclass(frozen=True)
class Arm:
    name: str
    g11: bool
    parameters: bool
    llm: bool


ARMS = {a.name:a for a in (Arm('A',False,False,True), Arm('B',True,False,True),
                         Arm('C',True,True,True), Arm('D',True,True,False))}


class Exhausted(RuntimeError):
    pass


class Budget:
    def __init__(self,http_limit=30,candidate_limit=30):
        if any(type(v) is not int or not 0<=v<=30 for v in (http_limit,candidate_limit)):
            raise ValueError('budget limits must be integers in [0,30]')
        self.http_limit,self.candidate_limit=http_limit,candidate_limit
        self.http = self.candidates = 0
        self.input_tokens = self.output_tokens = self.missing_usage = 0
        self.costs=dict(B=0,V=0,E=0,g3_binder_calls=0,native_legality_calls=0,
                        native_prefix_replay_steps=0,state_cert_seconds=0.)
        self.physical_cost_missing=0

    @property
    def remaining(self):
        return self.candidate_limit-self.candidates

    def request(self):
        if self.http >= self.http_limit or not self.remaining:
            raise Exhausted('HTTP/candidate limit reached')
        self.http += 1

    def candidate(self):
        if not self.remaining:
            raise Exhausted('candidate limit reached')
        self.candidates += 1

    def record_cost(self,row):
        physical=row.get('physical_cost',{})
        for k in self.costs:self.costs[k]+=row.get(k,0) if k in ('B','V','E') else physical.get(k,0)
        if row.get('status')=='EXECUTION_ERROR' and not physical:self.physical_cost_missing+=1

    def usage(self, usage):
        if not isinstance(usage,dict) or any(type(usage.get(k)) is not int or usage[k]<0
                for k in ('prompt_tokens','completion_tokens')):
            self.missing_usage += 1
            return
        self.input_tokens += usage['prompt_tokens']
        self.output_tokens += usage['completion_tokens']


def normalize(state, serial, response, *, enabled, expected_base_id):
    """Only a registry-validated full state identity may authorize wire coordinates."""
    if state.state_id != expected_base_id or type(serial) is not int or serial < 0:
        raise g.Rejection('STALE_STATE','unverified full base identity/allocator')
    if not isinstance(response,dict) or response.get('control') != 'APPLY_DELTA':
        raise g.Rejection('INVALID_SUBMISSION','not an APPLY_DELTA proposal')
    if set(response) != {'control','base_state_id','state_version','deltas'}:
        raise g.Rejection('INVALID_SUBMISSION','unexpected proposal fields')
    if response['base_state_id'] != f'S{serial}' or type(response['state_version']) is not int or response['state_version'] != serial:
        raise g.Rejection('STALE_STATE','wire base identity/version differs')
    result, changes = deepcopy(response), []
    if not isinstance(result['deltas'],list) or not 1<=len(result['deltas'])<=3:
        raise g.Rejection('INVALID_SUBMISSION','frozen delta batch arity')
    roles=[r for group in state.prompt_contract(serial)['SCOPE_GROUPS'] for r in group['roles']]
    if enabled:
        for i,dsl in enumerate(result['deltas']):
            match=re.fullmatch(r'(comp[0-9]+)\.([A-Za-z0-9]+)\(([^()]*)\)',dsl) if isinstance(dsl,str) else None
            if not match or match[2] not in g._SIGNATURES:
                raise g.Rejection('INVALID_SUBMISSION','unsupported syntax/primitive')
            receiver,op,body=match.groups(); axes,integers=g._SIGNATURES[op]
            spans=list(re.finditer(r'[^,]+',body)); offset=int(op=='Fuse')
            if len(body.split(',')) != axes+integers+offset or len(spans)!=axes+integers+offset:
                raise g.Rejection('INVALID_SUBMISSION','arity is never repaired')
            edits=[]
            for span in spans[offset:offset+axes]:
                token=span.group().strip()
                if token.startswith('@'):
                    if not any(r['id']==token and r['receiver']==receiver for r in roles):
                        raise g.Rejection('STALE_ROLE','explicit role absent from current receiver/state')
                    continue
                level=re.fullmatch(r'L([0-9]+)',token)
                matches=[r for r in roles if r['receiver']==receiver and
                    (r['level']==int(level[1]) if level else r['role']==token)]
                if len(matches)!=1:
                    raise g.Rejection('INVALID_SUBMISSION','missing or ambiguous receiver coordinate')
                start=match.start(3)+span.start()+len(span.group())-len(span.group().lstrip())
                edits.append((start,start+len(token),matches[0]['id']))
                changes.append(dict(action_index=i,token=token,issued_role=matches[0]['id']))
            for start,end,replacement in reversed(edits): dsl=dsl[:start]+replacement+dsl[end:]
            result['deltas'][i]=dsl
    request={k:v for k,v in result.items() if k!='control'}
    # No changes to G2, its structure preconditions, or independence checks.
    try:
        native=g.native_submission(state,serial,request)
        g._resolve_external(state,native)
    except g.Rejection as error:
        error.normalization=dict(original=deepcopy(response),normalized=deepcopy(result),changes=changes)
        raise
    return result, dict(original=deepcopy(response), normalized=deepcopy(result), changes=changes,
                        expected_base_id=expected_base_id, enabled=enabled)


def factors(extent):
    if type(extent) is not int or not 2<=extent<=2147483647:
        raise ValueError('unsupported finite static extent')
    values=set()
    for n in range(1,math.isqrt(extent)+1):
        if extent%n==0: values.update((n,extent//n))
    values.update(1<<i for i in range(1,extent.bit_length()) if (1<<i)<=extent)
    return sorted(v for v in values if 2<=v<=extent)


def grid(extent):
    values=factors(extent)
    return sorted(set(min(values,key=lambda n:(abs(math.log(n)-target),n)) for target in
        (math.log(2)+i/3*math.log(extent/2) for i in range(4))))


def extents(state,action):
    """All affected computation entries must supply identical full static bounds."""
    specs={}
    for block in state.tree.values():
        for name,spec in block.items():specs.setdefault(name,[]).append(spec)
    answer=[]
    for level in action.levels:
        bounds=[]
        for name in action.affected:
            entries=specs.get(name)
            if not entries:
                raise ValueError('missing affected computation/level')
            for spec in entries:
                levels=spec.get('levels')
                if not isinstance(levels,(list,tuple)) or len(levels)<=level:raise ValueError('missing affected level')
                node=levels[level]
                if not isinstance(node,dict):raise ValueError('missing affected static bounds')
                lo,hi=node.get('lower'),node.get('upper')
                if type(lo) is not int or type(hi) is not int or hi-lo<2 or spec.get('pieces') or spec.get('uncertainty'):
                    raise ValueError('unknown/mixed static bounds')
                bounds.append((lo,hi))
        if not bounds or len(set(bounds))!=1:
            raise ValueError('inconsistent scope bounds')
        answer.append(bounds[0][1]-bounds[0][0])
    return tuple(answer)


def coverage(bounds,original):
    """Original first, then greedy max-min normalized log-distance over boundary grid."""
    domain=list(itertools.product(*(grid(n) for n in bounds)))
    chosen=[tuple(original)]
    def distance(a,b):
        return sum(((math.log(x)-math.log(y))/math.log(n))**2 for x,y,n in zip(a,b,bounds,strict=True))
    while len(chosen)<4 and any(p not in chosen for p in domain):
        pick=max((p for p in domain if p not in chosen),key=lambda p:(min(distance(p,c) for c in chosen),tuple(-x for x in p)))
        chosen.append(pick)
    return chosen


def instantiate(state,serial,response,*,enabled,remaining):
    if type(remaining) is not int or remaining<0: raise ValueError('invalid remaining budget')
    if not remaining:return [],dict(status='BUDGET_EXHAUSTED')
    original=deepcopy(response)
    if not enabled:return [original],dict(status='DISABLED')
    try:
        native=g.native_submission(state,serial,{k:v for k,v in response.items() if k!='control'})
        selected=g._resolve_external(state,native)
        if len(selected)!=1:raise ValueError('parameterized batches unsupported; preserve original')
        action,params=selected[0]
        if action.op not in {'Tile2D','Tile3D','Unroll'}:raise ValueError('unsupported parameter transform')
        bounds=extents(state,action)
        candidates=coverage(bounds,params)
    except ValueError as exc:
        return [original],dict(status='FALLBACK_ORIGINAL',reason=str(exc))
    plans=[original]
    text=original['deltas'][0];head,body=text.split('(',1);tokens=body[:-1].split(',')
    for values in candidates[1:]:
        action.render(values)
        concrete=deepcopy(original)
        concrete['deltas']=[head+'('+','.join(tokens[:-len(params)]+list(map(str,values)))+')']
        plans.append(concrete)
    return plans[:min(4,remaining)],dict(status='INSTANTIATED',bounds=list(bounds),
        priority='original_then_maxmin_log_coverage',available=len(plans),emitted=min(len(plans),remaining))


def execute_cohort(parent,proposals,execute,budget,sink,*,cohort_id=None):
    """Same immutable parent for every concrete attempt, including invalid/duplicate."""
    frozen=deepcopy(parent.to_dict());results=[]
    for index,proposal in enumerate(proposals[:budget.remaining]):
        budget.candidate();start=time.monotonic()
        row=dict(parent_state_id=parent.state_id,proposal=deepcopy(proposal),candidate_ordinal=budget.candidates,http=budget.http,
                 cohort_id=cohort_id,candidate_index=index)
        if callable(getattr(sink,'reserve',None)):sink.reserve(dict(row,status='CANDIDATE_STARTED'))
        try:
            result=execute(parent,deepcopy(proposal))
            row.update(result)
            from .execution import ensure_safe_outcome
            ensure_safe_outcome(row)
            if parent.to_dict()!=frozen:raise RuntimeError('backend mutated cohort parent')
            results.append(row)
        except Exception as exc:
            row.update(getattr(exc,'r2_receipt',{}))
            row.update(status='EXECUTION_ERROR',error=repr(exc));raise
        finally:
            budget.record_cost(row)
            row['wall_seconds']=time.monotonic()-start;sink(deepcopy(row))
    return results


def wire_action(state,serial,action,parameters=()):
    aliases=state.wire_roles(serial);inverse={v:k for k,v in aliases.items()}
    refs=[]
    for level,lineage in zip(action.levels,action.lineage,strict=True):
        refs.append(inverse[state.role_handle(action.comp,lineage[1],level)])
    return action.comp+'.'+action.op+'('+','.join(refs+list(map(str,parameters)))+')'


def deterministic_proposal(state,serial):
    """Linear compiler-derived region coverage followed by one inner tile skeleton."""
    actions=state.enumerate_actions()
    parallel_owners=set()
    for step in state.receipt.get('steps',[]):
        if '.Parallelize(' in step.get('action',''):
            parallel_owners.update(step['affected_computations'])
    parallel=[a for a in actions if a.op=='Parallelize' and a.levels==(0,)
              and parallel_owners.isdisjoint(a.affected)]
    if parallel:
        action=min(parallel,key=lambda a:(a.comp,a.levels));params=()
    else:
        if any('.Tile' in text for text in state.prefix):return {'control':'STOP'}
        tile=[a for a in actions if a.op=='Tile2D' and min(a.levels)>0]
        if not tile:return {'control':'STOP'}
        action=min(tile,key=lambda a:(-max(a.levels),a.comp,a.levels))
        try:params=tuple(grid(n)[len(grid(n))//2] for n in extents(state,action))
        except ValueError:return {'control':'STOP'}
    return dict(control='APPLY_DELTA',base_state_id=f'S{serial}',state_version=serial,
                deltas=[wire_action(state,serial,action,params)])


class Coordinator:
    """Small linear cohort adapter; no online service or implicit native calls."""
    def __init__(self,arm,root,sink,*,max_http_requests=30,max_candidate_attempts=30):
        if arm not in ARMS:raise ValueError('unknown arm')
        if root.prefix:raise ValueError('all arms must start from unscheduled root')
        self.arm=ARMS[arm];self.root=self.active=self.incumbent=root
        self.serials={root.state_id:0};self.budget=Budget(http_limit=max_http_requests if self.arm.llm else 0,
            candidate_limit=max_candidate_attempts);self.sink=sink
        self.best=1.;self.stopped=False;self.started=time.monotonic()
        self.history=[];self.evidence={}

    def request(self):
        """Reuse the frozen request formatter against a linear, read-only state view."""
        from phase2_g.controller import GroundedController, performance
        from m3_search.selector import DEFAULT_MIN_PAIRED_BLOCKS
        if self.arm.name=='A':raise ValueError('A uses frozen controller request')
        if self.stopped or not self.budget.remaining:return None
        states={s.state_id:s for s in (self.root,self.active,self.incumbent)}
        def summary(identity,numbers):
            return dict(node_id=identity,state_id=f'S{numbers[identity]}',
                        performance=performance(self.evidence.get(identity,{}),DEFAULT_MIN_PAIRED_BLOCKS))
        view=SimpleNamespace(mode='A+G',root=self.root.state_id,incumbent=self.incumbent.state_id,
            states=states,history=self.history,config=SimpleNamespace(min_paired_blocks=DEFAULT_MIN_PAIRED_BLOCKS),
            _parent=lambda:SimpleNamespace(node_id=self.active.state_id),
            _state_numbers=lambda:dict(self.serials),_state_summary=summary)
        return GroundedController.request(view)

    def process(self,response,execute,*,raw_text):
        if self.arm.name=='A':raise ValueError('A uses FrozenAAdapter, not the grounded protocol')
        if self.stopped or not self.budget.remaining:raise Exhausted('stopped/exhausted')
        base=self.active;serial=self.serials[base.state_id]
        log=dict(raw_model_text=raw_text,original_response=deepcopy(response),base_state_id=base.state_id)
        feedback=dict(parent_state_id=base.state_id,response=deepcopy(response),status='PENDING')
        self.history.append(feedback)
        if isinstance(response,dict) and set(response)=={'control'} and response['control'] in {'STOP','REVERT_INCUMBENT','RESET_ROOT'}:
            control=response['control']
            if control=='STOP':self.stopped=True
            elif control=='REVERT_INCUMBENT':self.active=self.incumbent
            else:self.active=self.root
            feedback.update(status=control)
            log.update(status=control);self.sink(log);return []
        if not formed(response,self.arm.name):
            feedback.update(status='NO_PROPOSAL')
            log.update(status='NO_PROPOSAL',http=self.budget.http);self.sink(log);return []
        try:
            normalized,mapping=normalize(base,serial,response,enabled=self.arm.g11,expected_base_id=base.state_id)
            plans,receipt=instantiate(base,serial,normalized,enabled=self.arm.parameters,remaining=self.budget.remaining)
            log.update(mapping=mapping,instantiation=receipt)
        except g.Rejection as error:
            self.budget.candidate();log.update(status=error.status,reason=str(error),candidate_ordinal=self.budget.candidates,
                http=self.budget.http,B=0,V=0,E=0,physical_cost={k:0 for k in self.budget.costs if k not in ('B','V','E')})
            log['mapping']=getattr(error,'normalization',None)
            feedback.update(status=error.status,error=str(error),transition=dict(rolled_back=True))
            self.sink(log);return []
        cohort_id=f'c{self.budget.candidates+1}'
        log.update(status='PARAMETER_COHORT',cohort_id=cohort_id,http=self.budget.http,
                   first_candidate_ordinal=self.budget.candidates+1,planned_proposals=deepcopy(plans))
        self.sink(log)
        results=execute_cohort(base,plans,execute,self.budget,self.sink,cohort_id=cohort_id)
        valid=[r for r in results if r.get('validation_status')=='VALID' and r.get('state') is not None]
        measured=[r for r in valid if r.get('measurement_status')=='CONFIRMED' and type(r.get('speedup')) in (int,float)
                  and math.isfinite(r['speedup']) and r['speedup']>0]
        winner=max(measured,key=lambda r:r['speedup']) if measured else (valid[0] if valid else None)
        if winner:
            self.active=winner['state'];self.serials.setdefault(self.active.state_id,len(self.serials))
            if winner in measured and winner['speedup']>self.best:
                self.incumbent=self.active;self.best=winner['speedup']
            self.evidence[self.active.state_id]=winner.get('measurement',{})
        selected=winner or (results[-1] if results else {})
        feedback.update(status=selected.get('status','NO_CANDIDATE'),transition=selected.get('transition',{}),
                        measurement=selected.get('measurement'),measurement_status=selected.get('measurement_status'))
        self.sink(dict(status='COHORT_COMPLETE',active=self.active.state_id,incumbent=self.incumbent.state_id,
                       ledger=vars(self.budget).copy(),search_wall_seconds=time.monotonic()-self.started))
        return results

    def round(self,post,execute,request=None):
        if self.stopped or not self.budget.remaining:raise Exhausted('stopped/exhausted')
        if self.arm.llm and self.budget.http>=self.budget.http_limit:raise Exhausted('HTTP limit reached')
        if self.arm.name=='D':
            before=self.active.state_id
            results=self.process(deterministic_proposal(self.active,self.serials[self.active.state_id]),execute,raw_text=None)
            if self.active.state_id==before and not self.stopped:
                self.stopped=True;self.sink(dict(status='D_NO_PROGRESS_STOP'))
            return results
        request=self.request() if request is None else request
        prepared=post.prepare(request,post_index=self.budget.http) if hasattr(post,'prepare') else None
        self.budget.request()  # charged before any transport, including an exception
        self.sink(dict(status='POST_STARTED',request=deepcopy(request),prepared=prepared,ledger=deepcopy(vars(self.budget))))
        try:receipt=post.send_prepared(prepared) if prepared is not None else post(request)
        except Exception as exc:
            self.budget.missing_usage+=1
            self.sink(dict(status='TRANSPORT_ERROR',error=repr(exc),ledger=vars(self.budget).copy()))
            raise
        self.sink(dict(status='POST_RECEIPT',receipt=deepcopy(receipt)))
        usage=receipt.get('usage') or dict(prompt_tokens=receipt.get('input_tokens'),completion_tokens=receipt.get('output_tokens'))
        self.budget.usage(usage)
        if receipt.get('status')=='HTTP_ERROR':raise RuntimeError('HTTP_ERROR: stop and preserve evidence')
        raw=receipt.get('raw_text')
        if raw is None:
            choices=(receipt.get('raw_response') or {}).get('choices') or []
            raw=(choices[0].get('message') or {}).get('content') if choices else None
        return self.process(receipt['response'],execute,raw_text=raw)


class FrozenAAdapter:
    """Retain CompleteController request/consume/STOP semantics unchanged."""
    def __init__(self,controller,*,max_http_requests=30,max_candidate_attempts=30,sink=None):
        if controller.mode!='A+':raise ValueError('requires frozen CompleteController')
        self.controller=controller;self.budget=Budget(max_http_requests,max_candidate_attempts);self.sink=sink or (lambda _:None)

    def run_round(self,post,**callbacks):
        if not self.budget.remaining or self.budget.http>=self.budget.http_limit:raise Exhausted('dual budget exhausted')
        charged=False;accounted_usage=False
        def account(receipt):
            nonlocal charged,accounted_usage
            # Reserve before the controller can certify/build/measure this response.
            # STOP is released only once the frozen parser confirms it below.
            if 'input_tokens' in receipt and 'output_tokens' in receipt:
                self.budget.usage(dict(prompt_tokens=receipt['input_tokens'],completion_tokens=receipt['output_tokens']))
                accounted_usage=True
            if formed(receipt.get('response'),'A') and not charged:
                self.budget.candidate();charged=True
            self.sink(dict(status='A_POST_RECEIPT',receipt=deepcopy(receipt),http=self.budget.http,
                           candidate_ordinal=self.budget.candidates if charged else None))
            return receipt
        def send(callback,*args,**kwargs):
            self.budget.request()
            self.sink(dict(status='POST_STARTED',http=self.budget.http,request=deepcopy(args[0]) if args else None,
                           ledger=deepcopy(vars(self.budget))))
            try:return account(callback(*args,**kwargs))
            except Exception:
                self.budget.missing_usage+=1
                raise
        def guarded(*args,**kwargs):
            return send(post,*args,**kwargs)
        if hasattr(post,'prepare'):
            guarded.prepare=post.prepare
            def send_prepared(prepared):
                return send(post.send_prepared,prepared)
            guarded.send_prepared=send_prepared
        row=self.controller.run_round(guarded,**callbacks)
        if row and charged and row.get('control')=='STOP':self.budget.candidates-=1
        if row and not charged and formed(row.get('response'),'A') and row.get('control')!='STOP':self.budget.candidate()
        if row:
            if not accounted_usage:
                self.budget.input_tokens+=row['ledger_delta']['input_tokens']
                self.budget.output_tokens+=row['ledger_delta']['output_tokens']
            self.budget.record_cost(dict(row['ledger_delta'],physical_cost=row['ledger_delta']))
            row['r2_dual_budget']=vars(self.budget).copy()
            self.sink(dict(status='A_ROW',row=deepcopy(row),candidate_ordinal=self.budget.candidates if charged else None,
                           http=self.budget.http))
        return row
