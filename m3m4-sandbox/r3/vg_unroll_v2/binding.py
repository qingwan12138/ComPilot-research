"""Bind commands against each native prefix tree. No search or repair."""
from copy import deepcopy
import json
import time
from protocol import OPS
import coordinates
from native_tree import checked_tree,ast_graph
import split_proof
import re
from ownership import expected_ownership, verify_ownership

def role_table(state):
    return {name:block.get("schedule_roles",[entry["role"] for entry in block["levels"]])
            for names in state.values() for name,block in names.items()}

def check_source(program, initial, result,binary,maps,evidence):
    evidence["source_bound_differences"]=[]
    for cid,block in initial.items():
        for name,src in block.items():
            ann = program.annotations["computations"][name]["iterators"]
            before = src["levels"]
            after = result[cid][name]["levels"]
            if ann != [n["name"] for n in before] or len(before)!=len(after):
                raise ValueError(f"{name}: source iterator identity mismatch")
            for old,new in zip(before,after):
                if old["node_id"]!=new["node_id"]:
                    raise ValueError(f"{name}: source/native AST computation ownership changed")
                for edge in ("lower","upper"):
                    a,b=old[edge],new[edge]
                    if isinstance(a,int) and isinstance(b,int) and a!=b:
                        representative,level=old["node_id"]
                        native_bounds=coordinates.extrema(binary,maps[representative],level)
                        member_bounds={comp:coordinates.extrema(binary,maps[comp],level)[edge]
                                       for comp in new["members"]}
                        union=(min if edge=="lower" else max)(member_bounds.values())
                        if native_bounds[edge]!=a or union!=b:
                            raise ValueError(f"{name}: source/native {edge} bound mismatch")
                        evidence["source_bound_differences"].append(dict(comp=name,edge=edge,
                            representative=representative,source=a,native=b,member_bounds=member_bounds))

def certified(binary, schedule, tree, ids, roles, old_roles, previous, op, levels,
              factors, affected, server_ast, evidence):
    paths=ast_graph(server_ast)[2]
    # For normal computations read every logical coordinate, even if the
    # optimizer erased an axis from the materialized AST. Update pieces have
    # their own (independently verified) ranks.
    ranks={name:roles.get(name,path) for name,path in paths.items()}
    ast,maps=coordinates.capture(binary,schedule,ranks,evidence)
    evidence.update(witness_ast=ast,native_maps=maps,coordinate_proofs={})
    if ast != server_ast:
        raise ValueError("replayed native AST differs from the actual legality operation")
    if set(paths)!=set(roles):
        return split_proof.certify(binary,tree,ids,roles,old_roles,previous,op,levels,factors,
                                   affected,ast,paths,maps,evidence)
    if evidence["source_computations"]!={name:name for name in roles}:
        raise ValueError("native computation source identity changed")
    state=checked_tree(tree,ids,roles,ast,allow_omitted=True)
    for block in state.values():
        for name,spec in block.items():
            materialized={n["schedule_level"] for n in spec["levels"]}
            spec["elided"]=[]
            for axis,role in enumerate(roles[name]):
                if axis in materialized: continue
                bounds=coordinates.extrema(binary,maps[name],axis)
                if bounds["upper"]!=bounds["lower"]+1:
                    raise ValueError(f"{name}: missing native schedule axis {axis} is not constant")
                item=dict(schedule_level=axis,role=role,value=bounds["lower"])
                spec["elided"].append(item)
                evidence.setdefault("elided_coordinates",{}).setdefault(name,[]).append(item)
    for name,relation in maps.items():
        origin=None
        if op=='Unroll' and name in affected:
            origin=coordinates.unroll_origin(binary,previous.get(name) if previous else None,levels[0])
            evidence.setdefault('unroll_coordinate_origins',{})[name]=dict(
                previous=previous[name],level=levels[0],lower=origin,source='certified_previous_schedule_map')
        change=coordinates.coordinate_change(len(old_roles[name]),op if name in affected else "",
                                            levels,factors,unroll_lower=origin)
        if str(op).startswith("Tile") and name in affected and len(old_roles[name])==levels[-1]:
            guard_level=levels[0]+len(levels)-1
            iterator=f"c{2*guard_level+1}"
            pattern=r"if \("+iterator+r" == 0\)\s+"+re.escape(name)+r"\("
            if not re.search(pattern,evidence["isl_c_ast"]):
                raise ValueError(f"{name}: padded tile has no matching native zero guard")
            evidence.setdefault("tile_guards",{})[name]=dict(level=guard_level,iterator=iterator,value=0)
        prior=previous[name] if previous is not None else "IDENTITY"
        evidence["coordinate_proofs"][name]=dict(previous=prior,expected_change=change,verified=False)
        coordinates.prove(binary,prior,relation,change)
        evidence["coordinate_proofs"][name]["verified"]=True
    return state,maps

def ensure_scope(state, action, op, levels, bindings):
    byname={name:spec["levels"] for block in state.values() for name,spec in block.items()}
    if op=="Fuse":
        scope=set(bindings[0]["members"]+bindings[1]["members"])
    else:
        scope=set(bindings[levels.index(min(levels))]["members"])
    if set(action.comps)!=scope:
        raise ValueError("action computation scope differs from native iterator ownership")
    for name in scope:
        for i,level in enumerate(levels):
            if op.startswith("Tile") and level==levels[-1]==len(byname[name]):
                continue
            if level>=len(byname[name]):
                raise ValueError(f"{op}: {name} has no L{level} in affected native subtree")
            if op!="Fuse" and byname[name][level]["node_id"]!=bindings[i]["node_id"]:
                raise ValueError(f"{op}: {name} does not share the requested iterator on L{level}")


def certify_parallel_axes(schedule,state,binary,ast,trace,calls):
    # Tiramisu checks dependencies by schedule slot, but tags generated
    # Halide loops by materialized AST depth. Inspect both whenever they differ.
    import subprocess
    physical={name:spec for block in state.values() for name,spec in block.items()}
    marked=set()
    for tag in schedule.optims_list:
        if tag.is_parallelization():
            for name in tag.comps:
                marked.add((name,tag.iterator_id[1]))
    targets={}
    for name,depth in marked:
        spec=physical.get(name)
        if spec is None or depth>=len(spec["levels"]):
            raise ValueError("parallelized computation no longer has its materialized loop")
        node=spec["levels"][depth]
        slot=node.get("schedule_level",depth)
        if slot!=depth:
            targets[node["ast_line"]]=node
    if not targets:
        return
    rows=ast_graph(ast)[0]
    ordered=list(rows)
    for line,node in targets.items():
        members=sorted(node["members"])
        command=[str(binary),"--parallel",str(schedule),str(node["schedule_level"]),*members]
        result=subprocess.run(command,cwd=binary.parent,text=True,capture_output=True,timeout=60)
        if result.returncode:
            raise ValueError(f"parallel lowering witness exited {result.returncode}: {result.stderr[-500:]}")
        match=re.search(r"^AXIS_LEGAL ([01])$",result.stdout,re.M)
        if not match: raise ValueError("parallel axis witness returned no decision")
        legal=match[1]=="1"
        ir=result.stdout.split("HALIDE_BEGIN\n",1)[1].split("\nHALIDE_END",1)[0]
        loops=re.findall(r"^\s*(for|parallel|unrolled|vectorized) \((c\d+),",ir,re.M)
        audit=dict(operation="materialized_parallel_legality",schedule=str(schedule),
            legality=legal,visible_level=node["level"],schedule_level=node["schedule_level"],
            target_iterator=node["ast_name"],ast_line=line,comps=members,halide_ir=ir)
        trace.setdefault("parallel_axis_proofs",[]).append(audit)
        calls.append(audit)
        if not legal:
            raise ValueError("native dependence test rejected parallelization of the materialized coordinate")
        if [name for _,name in loops]!=[rows[i]["native_name"] for i in ordered]:
            raise ValueError("Halide loop occurrences differ from the validated native AST")
        if loops[ordered.index(line)]!=("parallel",node["ast_name"]):
            raise ValueError("Halide IR did not parallelize the requested physical loop occurrence")
        audit["lowered_parallel_verified"]=True

class BindingError(Exception):
    def __init__(self,outcome,reason,state,steps,calls):
        self.outcome=outcome
        self.state=state
        self.steps=steps
        self.calls=calls
        super().__init__(reason)

def snapshot(tree,ids,roles=None,ast=None):
    if ast is not None:
        if roles is None:
            raise ValueError("native snapshots need established role identities")
        return checked_tree(tree,ids,roles,ast)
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
    result={name:row.copy() for name,row in role_table(state).items()}
    for name in set(affected):
        row=result.get(name)
        if not row or any(r is None for r in row) or any(l>=len(row) for l in levels):
            result[name]=[]
            continue
        if op=='Interchange':
            i,j=levels
            row[i],row[j]=row[j],row[i]
        if op.startswith('Tile') or op=='Unroll':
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
        try:
            from tiralib.tiramisu.tiramisu_tree import TiramisuTree
            roles=role_table(state)
            binary=coordinates.executable(program)
            baseline=program.server.run("legality",s)
            if not baseline.legality or not baseline.isl_ast:
                raise ValueError("empty native schedule supplied no legal AST")
            canonical_tree=TiramisuTree.from_isl_ast_string_list(baseline.isl_ast.splitlines())
            initial,maps=certified(binary,"",canonical_tree,ids,roles,roles,None,"",[],[],[],
                                   baseline.isl_ast,calls[-1])
            check_source(program,state,initial,binary,maps,calls[-1])
            for group in initial.values():
                for spec in group.values():
                    spec["schedule_members"]=[n["members"] for n in spec["levels"]]
            state,s.tree=initial,canonical_tree
        except Exception as exc:
            raise BindingError("rebind_required",feedback(f"rebind_required before action 1: {exc}",state),
                               state,steps,calls) from exc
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
                        if a.op!="Parallelize" and node.get("schedule_level",node["level"])!=node["level"]:
                            raise ValueError(f"{a.comp}/{name}: {arg} resolves to materialized L{node['level']} "
                                             f"({node['ast_name']}, native schedule L{node['schedule_level']}); "
                                             "the current TiraLib action would address a different coordinate")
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
                    if node.get("schedule_level",node["level"])!=node["level"]:
                        raise ValueError("fusion counterpart physical and schedule axes disagree")
                    if a.comp==other or name==trace['bindings'][0]['comp']:
                        raise ValueError('fusion needs two distinct concrete computations')
                    if len(ids[a.comp])!=1 or len(ids[other])!=1:
                        raise ValueError('fusion target is not a unique concrete computation')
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
                ensure_scope(state,pre,a.op,levels,trace["bindings"])
                prefix=[x.render() for x in proposal.actions[:n]]
                if not cu.is_new_optim_valid(s,pre,prefix):
                    raise ValueError('reference structural precondition rejected action')
                before_order=list(s.tree.computations)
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
                old_roles=role_table(state)
                roles=projected_roles(state,a.op,levels,action.comps,n)
                if a.op.startswith("Tile"):
                    for name in action.comps:
                        if len(old_roles[name])==levels[-1]:
                            start=levels[0]
                            real=old_roles[name][start:]
                            guard=trace["bindings"][-1]["role"]+".outer.guard0"
                            roles[name]=old_roles[name][:start]+[r+".outer" for r in real]+[guard]+[r+".inner" for r in real]
                owners=expected_ownership(state,a.op,levels,action.comps,trace["bindings"],roles,n)
                factors=(action.factors if a.op=="Skew" else
                         [int(arg) for typ,arg in zip(OPS[a.op.lower()][1],a.args) if typ=="N"])
                candidate,new_maps=certified(binary,str(s),s.tree,ids,roles,old_roles,maps,a.op,levels,
                                  factors,set(action.comps),event["isl_ast"],trace)
                if trace.get("partition_proofs") and n!=len(proposal.actions):
                    raise ValueError("subsequent action would require rebinding across separate native update blocks")
                verify_ownership(candidate,owners,old_roles,levels)
                certify_parallel_axes(s,candidate,binary,event["isl_ast"],trace,calls)
                if a.op=="Fuse":
                    merged={tuple(candidate[cid][name]["levels"][levels[0]]["node_id"])
                            for cid,block in ids.items() for name in block if name in action.comps}
                    if len(merged)!=1:
                        raise ValueError("native fuse did not merge requested computation blocks")
                    left,right=(b["comp"] for b in trace["bindings"])
                    # The pinned native fuse is symmetric and normalizes the
                    # schedule chain to its original relative execution order.
                    pair={left,right}
                    old_order=[c for c in before_order if c in pair]
                    new_order=[c for c in s.tree.computations if c in pair]
                    if old_order!=new_order:
                        raise ValueError("native AST changed relative fusion statement ordering")
                    trace["fusion_statement_order"]=new_order
                    trace["shared_before"]=(trace["bindings"][0]["node_id"]==trace["bindings"][1]["node_id"])
                    trace["merged_node"]=list(next(iter(merged)))
                for group in candidate.values():
                    for name,spec in group.items():
                        spec["schedule_members"]=[sorted(m) for m in owners[name]]
                state,maps=candidate,new_maps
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
