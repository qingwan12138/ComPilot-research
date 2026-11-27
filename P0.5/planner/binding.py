"""Bind commands against each native prefix tree. No search or repair."""
from copy import deepcopy
import json
import time
from protocol import OPS

class BindingError(Exception):
    def __init__(self,outcome,reason,state,steps,calls):
        self.outcome=outcome
        self.state=state
        self.steps=steps
        self.calls=calls
        super().__init__(reason)

def native_paths(ast):
    paths={}
    stack=[]
    for i,line in enumerate(ast.splitlines()):
        fields=line.split('|')
        if len(fields)<3:
            continue
        level=int(fields[0])
        stack=stack[:level]
        if fields[1]=='iterator':
            stack.append((i,fields[2]))
        if fields[1]=='computation':
            paths.setdefault(fields[2],[]).append(tuple(stack))
    return paths

def snapshot(tree,ids,roles=None,ast=None):
    branches=native_paths(ast) if ast is not None else None
    state={}
    for cid,names in ids.items():
        block={}
        for name in names:
            nodes=[]
            try:
                depth=tree.get_iterator_of_computation(name).level
                nodes=[tree.get_iterator_of_computation(name,i) for i in range(depth+1)]
            except (KeyError,ValueError):
                pass
            known=[n.name for n in nodes] if roles is None else roles.get(name,[])
            reason=None
            if len(known)!=len(nodes):
                reason='native tree changed loop count beyond the established lineage'
            if branches is not None:
                options=branches.get(name,[])
                if len(set(options))!=1 or not options or len(options[0])!=len(nodes):
                    reason='native AST has absent or non-unique iteration paths'
            block[name]={'levels':[dict(level=i,role=known[i] if not reason else None,node_id=n.id,
                                        name=n.name,lower=n.lower_bound,upper=n.upper_bound)
                                   for i,n in enumerate(nodes)],'uncertainty':reason}
        state[cid]=block
    return state

def visible(state):
    return {cid:{name:{'levels':{f'L{x["level"]}':('@'+x['role'] if x['role'] else '?')
                                    for x in spec['levels']},'uncertainty':spec['uncertainty']}
                 for name,spec in names.items()} for cid,names in state.items()}

def feedback(reason,state):
    return reason+'\nCurrent computation IDs and loop levels of last accepted prefix:\n'+json.dumps(visible(state),separators=(',',':'))

def level_of(state,cid,ref):
    if cid not in state:
        raise ValueError(f'unknown computation ID {cid}')
    block=state[cid]
    if not block:
        raise ValueError(f'empty computation block {cid}')
    found=[]
    for name,spec in block.items():
        levels=spec['levels']
        if spec['uncertainty']:
            raise ValueError(f'{cid}/{name}: {spec["uncertainty"]}')
        if ref.startswith('@'):
            matches=[n for n in levels if n['role']==ref[1:]]
        else:
            idx=len(levels)-1 if ref=='L-1' else int(ref[1:])
            matches=levels[idx:idx+1] if 0<=idx<len(levels) else []
        if len(matches)!=1:
            raise ValueError(f'{cid}/{name} cannot bind {ref} unambiguously')
        found.append((name,matches[0]))
    if len({tuple(n['node_id']) for _,n in found})!=1:
        raise ValueError(f'computations in {cid} no longer share the requested iterator')
    return found[0]

def projected_roles(state,op,levels,affected,step):
    result={name:[node['role'] for node in s['levels']] for b in state.values() for name,s in b.items()}
    for name in set(affected):
        row=result.get(name)
        if not row or any(r is None for r in row) or any(l>=len(row) for l in levels):
            result[name]=[]
            continue
        if op=='Interchange':
            i,j=levels
            row[i],row[j]=row[j],row[i]
        if op.startswith('Tile'):
            a,b=levels[0],levels[-1]+1
            old=row[a:b]
            row[a:b]=[r+'.outer' for r in old]+[r+'.inner' for r in old]
        if op=='Skew':
            # Both transformed coordinates depend on the source pair; record
            # those parent roles separately in this step's input bindings.
            for axis,i in enumerate(levels):
                row[i]=f'skew{step}_axis{axis}'
    return result

class NativeRecorder:
    def __init__(self,server,calls):
        self.server=server
        self.calls=calls
    def run(self,operation='legality',schedule=None,**kwargs):
        event={'operation':operation,'schedule':str(schedule),'legality_dsl':schedule.get_legality_str()}
        self.calls.append(event)
        start=time.monotonic()
        try:
            result=self.server.run(operation,schedule,**kwargs)
            event.update(legality=result.legality,isl_ast=result.isl_ast,additional_info=result.additional_info)
            return result
        except Exception as exc:
            event['exception']=str(exc)
            raise
        finally:
            event['seconds']=time.monotonic()-start

def bind(program,ids,proposal):
    import compilot_utils as cu
    from tiralib.tiramisu import Schedule,tiramisu_actions as native
    classes={'Parallelize':native.Parallelization,'Reverse':native.Reversal,'Skew':native.Skewing,
             'Tile2D':native.Tiling2D,'Tile3D':native.Tiling3D,'Fuse':native.Fusion,
             'Interchange':native.Interchange,'Unroll':native.Unrolling}
    s=Schedule(program)
    state=snapshot(s.tree,ids)
    steps,calls,structure=[],[],[]
    actual_server=program.server
    program.server=NativeRecorder(actual_server,calls)
    try:
        for n,a in enumerate(proposal.actions,1):
            trace=dict(step=n,action=a.render(),before=state,bindings=[])
            steps.append(trace)
            start_calls=len(calls)
            try:
                if a.comp not in state:
                    raise ValueError(f'unknown computation ID {a.comp}')
                levels=[]
                params=[]
                for t,arg in zip(OPS[a.op.lower()][1],a.args):
                    if t=='L':
                        name,node=level_of(state,a.comp,arg)
                        levels.append(node['level'])
                        params.append((name,node['level']))
                        trace['bindings'].append(dict(comp=name,input=arg,**node))
                    if t=='N':
                        value=int(arg)
                        if not 1<=value<=2147483647:
                            raise ValueError(f'{a.op} factor {value} is outside positive native int range')
                        params.append(value)
                if a.op=='Fuse':
                    other=a.args[0]
                    name,node=level_of(state,other,'L'+str(levels[0]))
                    if tuple(trace['bindings'][0]['node_id'])==tuple(node['node_id']):
                        raise ValueError('fusion targets already share this iterator')
                    params.append((name,node['level']))
                    trace['bindings'].append(dict(comp=name,input=other,**node))
                if a.op=='Parallelize' and levels[0]>1:
                    raise ValueError('reference interface supports parallelization on L0 or L1')
                if a.op in ('Interchange','Skew') and levels[0]==levels[1]:
                    raise ValueError(f'{a.op} needs two different loop levels')
                if a.op=='Unroll':
                    node=trace['bindings'][0]
                    if isinstance(node['upper'],int) and isinstance(node['lower'],int) and params[-1]>node['upper']-node['lower']:
                        raise ValueError('unroll factor exceeds current static loop extent')
                if a.op=='Skew':
                    params.extend([0,0])  # native server computes the factors
                ctor=classes[a.op]
                pre=ctor(deepcopy(params))
                pre.initialize_action_for_tree(s.tree)
                prefix=[x.render() for x in proposal.actions[:n]]
                if not cu.is_new_optim_valid(s,pre,prefix):
                    raise ValueError('reference structural precondition rejected action')
                action=ctor(deepcopy(params))
                s.add_optimizations([action])
                # TiraLib already refreshed tiling/fusion, but leaves the other
                # actions' trees stale. Force native validation/AST in that case.
                if len(calls)==start_calls:
                    if not s.is_legal(with_ast=True):
                        raise ValueError('native legality rejected this prefix')
                event=calls[-1]
                if not event.get('legality') or not event.get('isl_ast'):
                    raise ValueError('native server returned no accepted prefix AST')
                if a.op=='Skew' and action.factors==[0,0]:
                    raise ValueError('native skew solver did not return usable factors')
                roles=projected_roles(state,a.op,levels,action.comps,n)
                state=snapshot(s.tree,ids,roles,event['isl_ast'])
                structure.append([a.comp,a.op,[(x['comp'],x['role']) for x in trace['bindings']]])
                trace.update(after=state,affected_computations=action.comps,native_action=str(action),
                             canonical_prefix=str(s),native_call_indices=list(range(start_calls,len(calls))))
            except Exception as exc:
                # Only an explicit negative native result is dependence-illegal.
                native_false=any(c.get('legality') is False for c in calls[start_calls:])
                outcome='illegal' if native_false else 'rebind_required'
                trace['error']=f'{type(exc).__name__}: {exc}'
                raise BindingError(outcome,feedback(f'{outcome} at action {n} {a.render()}: {trace["error"]}',state),
                                   state,steps,calls) from exc
        return s,state,steps,calls,structure
    finally:
        program.server=actual_server

