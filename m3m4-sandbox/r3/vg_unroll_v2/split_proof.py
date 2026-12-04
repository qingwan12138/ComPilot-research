"""Piecewise native representation of a peeled unroll with a full-tile and tail domain."""
import subprocess
from copy import deepcopy
import coordinates
from native_tree import checked_tree

def certify(binary, tree, ids, roles, old_roles, previous, op, levels, factors,
            affected, ast, paths, maps, evidence):
    owners=evidence["source_computations"]
    if op!="Unroll" or set(owners)!=set(paths) or set(owners.values())!=set(roles):
        raise ValueError("unresolved native computation aliases or partitions")
    pieces={name:[p for p,owner in owners.items() if owner==name] for name in roles}
    physical_ids={cid:[p for name in names for p in pieces[name]] for cid,names in ids.items()}
    labels={}
    split={}
    for name,children in pieces.items():
        if children==[name]:
            labels[name]=roles[name]
            continue
        if name not in affected or len(children)!=2:
            raise ValueError(f"{name}: unsupported native split")
        full=[p for p in children if len(paths[p])==len(roles[name])]
        tail=[p for p in children if len(paths[p])==len(old_roles[name])]
        if len(full)!=1 or len(tail)!=1 or full==tail:
            raise ValueError(f"{name}: cannot identify full-tile and tail partitions")
        full,tail=full[0],tail[0]
        cmd=[str(binary),"--partition",previous[name],maps[full],maps[tail]]
        part=subprocess.run(cmd,cwd=binary.parent,capture_output=True,text=True,timeout=10)
        if part.returncode:
            raise ValueError(f"{name}: update domains overlap or incompletely cover source")
        split[name]=(full,tail)
        labels[full],labels[tail]=roles[name],old_roles[name]
        evidence.setdefault("partition_proofs",{})[name]=dict(full=full,tail=tail,disjoint=True,
                                                              covers_previous_domain=True)
    physical=checked_tree(tree,physical_ids,labels,ast)
    for p,source in owners.items():
        changes=(op if source in affected and (source not in split or p==split[source][0]) else "")
        origin=None
        if changes=='Unroll':
            origin=coordinates.unroll_origin(binary,previous.get(source) if previous else None,levels[0])
            evidence.setdefault('unroll_coordinate_origins',{})[p]=dict(
                previous=previous[source],level=levels[0],lower=origin,source='certified_previous_schedule_map')
        change=coordinates.coordinate_change(len(old_roles[source]),changes,levels,factors,unroll_lower=origin)
        coordinates.prove(binary,previous[source],maps[p],change,piece=source in split)
        evidence["coordinate_proofs"][p]=dict(previous=previous[source],expected_change=change,
                                               verified=True,source=source)
    result={}
    for cid,names in ids.items():
        result[cid]={}
        for source in names:
            for p in pieces[source]:
                for n in physical[cid][p]["levels"]:
                    n["physical_members"]=n["members"]
                    n["members"]=list(dict.fromkeys(owners[c] for c in n["members"]))
            if source not in split:
                result[cid][source]=physical[cid][source]
                continue
            full,tail=split[source]
            both=[physical[cid][p]["levels"] for p in (full,tail)]
            common=[]
            for a,b in zip(*both):
                if a["node_id"]!=b["node_id"] or a["role"]!=b["role"]: break
                common.append(deepcopy(a))
            result[cid][source]=dict(levels=common,uncertainty=None,pieces={
                "full":dict(computation=full,levels=both[0]),
                "tail":dict(computation=tail,levels=both[1])})
    return result,maps
