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


def parallel_noop(state,response,serial):
    """Inspect compiler-issued roles without running G2/G3 or a native binder.

    A structural step intersecting the owners invalidates historical proof.
    Batches are rejected atomically if any member is provably redundant.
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


class CertifiedFilter:
    """Full tree + native canonical identity, not textual primitive matching."""
    def __init__(self):self.seen={}

    def observe(self,state):
        receipt=state.receipt
        steps=receipt.get('steps',[])
        if len(steps)>1:
            earlier=deepcopy(receipt);earlier['steps']=steps[:-1]
            view=SimpleNamespace(tree=state.tree,receipt=earlier,state_id=state.state_id,prompt_contract=state.prompt_contract)
            proof=parallel_noop(view,{'deltas':[steps[-1].get('action','')]},0)
            if proof:
                return dict(proof,status='CERTIFIED_DUPLICATE',layer='CERTIFIED_STATE',state_id=state.state_id)
        canonical=state.receipt.get('canonical')
        if canonical is None:
            canonical=state.receipt.get('schedule')
        if not isinstance(canonical,str):return None
        key=json.dumps([state.program,state.tree,canonical],sort_keys=True,separators=(',',':'))
        prior=self.seen.setdefault(key,state.state_id)
        return dict(status='CERTIFIED_DUPLICATE',layer='CERTIFIED_STATE',prior_state_id=prior,
                    state_id=state.state_id,canonical=canonical) if prior!=state.state_id else None


class ElfCache:
    REQUIRED=('program','input','validation','measurement','hardware','libraries','target','affinity','threads')
    def __init__(self):self.rows={}

    def key(self,digest,contract):
        if not re.fullmatch('[0-9a-f]{64}',digest or '') or any(not contract.get(k) for k in self.REQUIRED):return None
        return (digest,json.dumps(contract,sort_keys=True,separators=(',',':'),allow_nan=False))

    def store(self,digest,contract,state_id,row):
        key=self.key(digest,contract);speed=row.get('speedup')
        if key is not None and row.get('validation_status')=='VALID' and row.get('measurement_status')=='CONFIRMED' and type(speed) in (int,float) and math.isfinite(speed) and speed>0:
            self.rows.setdefault(key,(state_id,deepcopy(row)))

    def lookup(self,digest,contract,state_id):
        cached=self.rows.get(self.key(digest,contract))
        if cached is None:return None
        source,row=cached
        # Do not carry the old state's tree/transition into the new candidate.
        return dict(state_id=state_id,reused_from_state=source,elf_sha256=digest,
                    validation_status='VALID',measurement_status='CONFIRMED',speedup=row['speedup'],
                    measurement=deepcopy(row.get('measurement')),validation=deepcopy(row.get('validation')),
                    evaluation_reused=True,V=0,E=0)
