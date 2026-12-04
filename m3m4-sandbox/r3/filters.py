"""Conservative compiler-scope proof and contract-qualified ELF reuse."""
from copy import deepcopy
import json
import math
import re
from types import SimpleNamespace
from phase2_g import transition as g


def scope(tree,receiver,level):
    owner,axis=g.binding.level_of(tree,receiver,f'L{level}')
    members=set(axis['members']);paths=[]
    if owner not in members:raise ValueError('owner absent')
    for block in tree.values():
        for name,spec in block.items():
            if name in members:
                nodes=spec['levels'][:level+1]
                if len(nodes)!=level+1 or nodes[-1]['node_id']!=axis['node_id'] or set(nodes[-1]['members'])!=members:
                    raise ValueError('ownership/path mismatch')
                paths.append((name,nodes))
    if {name for name,_ in paths}!=members:raise ValueError('missing owners')
    return json.dumps(sorted(paths),sort_keys=True,separators=(',',':'))


def _parallel_member(state,response,serial):
    """Inspect compiler-issued roles without running G2/G3 or a native binder.

    A structural step intersecting the owners invalidates historical proof.
    This helper proves one member only; the caller classifies the whole batch.
    """
    roles={r['id']:r for group in state.prompt_contract(serial)['SCOPE_GROUPS'] for r in group['roles']}
    for dsl in response.get('deltas',[]):
        match=re.fullmatch(r'(comp\d+)\.Parallelize\(([^(),]+)\)',dsl)
        if not match:continue
        receiver,token=match.groups();role=roles.get(token)
        if not token.startswith('@'):
            level_match=re.fullmatch(r'L(\d+)',token)
            matches=[r for r in roles.values() if r['receiver']==receiver and
                     (r['level']==int(level_match[1]) if level_match else r['role']==token)]
            role=matches[0] if len(matches)==1 else None
        if not role or role['receiver']!=receiver:continue
        level=role['level']
        try:current=scope(state.tree,receiver,level)
        except (ValueError,KeyError,TypeError):continue
        for index,step in reversed(list(enumerate(state.receipt.get('steps',[])))):
            owners=set(step.get('affected_computations',[]))
            target=set(g.binding.level_of(state.tree,receiver,f'L{level}')[1]['members'])
            if not owners or owners.isdisjoint(target):continue
            previous=re.fullmatch(r'(comp\d+)\.Parallelize\(L(\d+)\)',step.get('action',''))
            if not previous:
                break  # no proof across a structural transform on these owners
            try:
                old=scope(step['after'],previous[1],int(previous[2]))
                if old==current and owners==target:
                    return dict(status='IDEMPOTENT_SCOPE',layer='PRE_G2',action=dsl,
                                prior_step=index,prior_action=step['action'],owners=sorted(target),scope=current,
                                base_state_id=state.state_id)
            except (KeyError,ValueError,TypeError):break
    return None


def parallel_noop(state,response,serial):
    members=[]
    for index,dsl in enumerate(response.get('deltas',[])):
        proof=_parallel_member(state,{'deltas':[dsl]},serial) if isinstance(dsl,str) else None
        members.append(dict(index=index,action=dsl,status='IDEMPOTENT_SCOPE' if proof else 'UNKNOWN',proof=proof))
    proven=[m['index'] for m in members if m['proof'] is not None]
    unproven=[m['index'] for m in members if m['proof'] is None]
    status='UNKNOWN' if not proven else ('PARTIAL_IDEMPOTENT' if unproven else 'IDEMPOTENT_SCOPE')
    result=dict(status=status,layer='PRE_G2',members=members,proven_indices=proven,unproven_indices=unproven,
                base_state_id=state.state_id,policy='reject_whole_proposal_no_member_rewrite' if proven else 'continue_certification')
    if len(members)==1 and proven:
        result.update({k:v for k,v in members[0]['proof'].items() if k not in result})
    return result


class CertifiedFilter:
    """Prove whole-result equivalence separately from per-member repetition."""
    def __init__(self):
        self.seen={}; self.states={}

    def observe(self,state):
        parent=self.states.get(state.base_state_id)
        steps=state.receipt.get('steps',[]); members=[]; complete=True
        if parent is not None:
            offset=len(parent.prefix)
            complete=(tuple(state.prefix[:offset])==tuple(parent.prefix) and
                      steps[:offset]==parent.receipt.get('steps',[]) and len(steps)==len(state.prefix))
            current=parent.tree
            for index,step in enumerate(steps[offset:],offset):
                row=dict(index=index,action=step.get('action'),repeated=False,scope=None)
                before,after=step.get('before'),step.get('after')
                complete=complete and before==current and isinstance(after,dict)
                match=re.fullmatch(r'(comp\d+)\.Parallelize\(L(\d+)\)',step.get('action',''))
                try:
                    if match and before and after:
                        row['scope']=scope(before,match[1],int(match[2]))
                        owners=set(step.get('affected_computations',[]))
                        actual=set(g.binding.level_of(before,match[1],f'L{match[2]}')[1]['members'])
                        if before==after and owners==actual:
                            for previous in reversed(steps[:index]):
                                affected=set(previous.get('affected_computations',[]))
                                if not affected: break
                                if affected.isdisjoint(actual): continue
                                old=re.fullmatch(r'(comp\d+)\.Parallelize\(L(\d+)\)',previous.get('action',''))
                                if old and affected==actual and scope(previous['after'],old[1],int(old[2]))==row['scope']:
                                    row['repeated']=True
                                break
                    else:
                        row['scope']=dict(affected_computations=step.get('affected_computations'),
                                          bindings=deepcopy(step.get('bindings')),
                                          before=deepcopy(before),after=deepcopy(after))
                except (KeyError,ValueError,TypeError):
                    complete=False
                members.append(row); current=after
            complete=complete and current==state.tree
            if not complete:
                return dict(status='UNKNOWN',layer='CERTIFIED_STATE',members=members,
                            reason='incomplete per-action state chain',state_id=state.state_id)
            if members and all(m['repeated'] for m in members) and state.tree==parent.tree:
                return dict(status='CERTIFIED_DUPLICATE',layer='CERTIFIED_STATE',members=members,
                            prior_state_id=parent.state_id,state_id=state.state_id)
        self.states[state.state_id]=state
        canonical=state.receipt.get('canonical',state.receipt.get('schedule'))
        if isinstance(canonical,str):
            key=json.dumps([state.program,state.tree,canonical],sort_keys=True,separators=(',',':'))
            prior=self.seen.setdefault(key,state.state_id)
            if prior!=state.state_id:
                return dict(status='CERTIFIED_DUPLICATE',layer='CERTIFIED_STATE',members=members,
                            prior_state_id=prior,state_id=state.state_id,canonical=canonical)
        if members:
            return dict(status='CERTIFIED_PARTIAL_IDEMPOTENT' if any(m['repeated'] for m in members) else 'UNKNOWN',
                        layer='CERTIFIED_STATE',members=members,state_id=state.state_id)
        return None


class ElfCache:
    from .evidence import DIMENSIONS as REQUIRED
    def __init__(self):self.rows={}

    def key(self,digest,contract):
        from .evidence import MeasurementIdentity
        if type(contract) is not MeasurementIdentity:return None
        try:
            key=contract.checked_key()
            return key if key[0]==digest else None
        except (RuntimeError,ValueError,TypeError):return None

    def matches(self,digest,contract,row):
        if self.key(digest,contract) is None or row.get('measurement_status')!='CONFIRMED':return False
        try:contract.validate(row);return True
        except (RuntimeError,ValueError,TypeError):return False

    def store(self,digest,contract,state_id,row):
        key=self.key(digest,contract)
        if key is not None and self.matches(digest,contract,row):
            self.rows.setdefault(key,(state_id,contract,deepcopy(row)))

    def lookup(self,digest,contract,state_id):
        cached=self.rows.get(self.key(digest,contract))
        if cached is None:return None
        source,old_contract,row=cached
        if not self.matches(digest,old_contract,row) or not self.matches(digest,contract,row):return None
        return dict(state_id=state_id,reused_from_state=source,elf_sha256=digest,
                    validation_status='VALID',measurement_status='CONFIRMED',speedup=row['speedup'],
                    measurement=deepcopy(row['measurement']),validation=deepcopy(row['validation']),
                    evaluation_contract=json.loads(contract.identity_json),evaluation_reused=True,V=0,E=0)
