"""Cross-check TiraLib's tree against an independent occurrence-indexed AST walk."""
from collections import Counter
import re

def ast_graph(ast):
    stack, rows, paths, seen, roots = [], {}, {}, Counter(), []
    for pos, line in enumerate(ast.splitlines(),1):
        if not line.strip(): continue
        fields=line.split("|")
        level=int(fields[0])
        if level<0 or level>len(stack):
            raise ValueError(f"native AST skips nesting level at line {pos}")
        stack=stack[:level]
        if len(fields)==6 and fields[1]=="iterator":
            _,_,raw,lower,condition,stride=fields
            # These are the coordinate positions in Tiramisu's trimmed schedule.
            if raw!=f"c{2*level+1}" or stride!="1":
                raise ValueError(f"unresolved coordinate/stride at native line {pos}: {raw}/{stride}")
            match=re.fullmatch(re.escape(raw)+r"\s*(<=|<)\s*(.+)",condition)
            if not match:
                raise ValueError(f"unresolved native upper bound at line {pos}: {condition}")
            def numeric(value,plus=0):
                return int(value)+plus if re.fullmatch(r"[-+]?\d+",value) else value
            alias=raw if not seen[raw] else f"{raw}_{seen[raw]}"
            seen[raw]+=1
            parent=stack[-1] if stack else None
            rows[pos]=dict(level=level,name=alias,native_name=raw,lower=numeric(lower),
                           upper=numeric(match[2],1) if match[1]=="<=" else condition,condition=condition,parent=parent,children=[],
                           direct=[],members=[],line=pos)
            (roots if parent is None else rows[parent]["children"]).append(pos)
            stack.append(pos)
        elif len(fields)==3 and fields[1]=="computation":
            name=fields[2]
            if name in paths:
                raise ValueError(f"{name} occurs in multiple native AST blocks")
            paths[name]=stack.copy()
            if stack: rows[stack[-1]]["direct"].append(name)
            for k in stack: rows[k]["members"].append(name)
        else:
            raise ValueError(f"unrecognized native AST line {pos}: {line}")
    for n in rows.values():
        if not n["members"]:
            raise ValueError("native iterator has no computation")
        n["id"]=(n["members"][0],n["level"])
    if len({n["id"] for n in rows.values()})!=len(rows):
        raise ValueError("native AST contains colliding iterator identities")
    return rows,roots,paths

def checked_tree(tree,ids,roles,ast):
    rows,roots,paths=ast_graph(ast)
    targets=[name for block in ids.values() for name in block]
    if len(targets)!=len(set(targets)) or set(targets)!=set(paths) or list(tree.computations)!=list(paths):
        raise ValueError("native AST, Tree and logical block computations disagree")
    def id_of(pos): return rows[pos]["id"] if pos is not None else None
    if set(tree.iterators)!={n["id"] for n in rows.values()} or tree.roots!=[id_of(p) for p in roots]:
        raise ValueError("native AST and Tree disagree on root/iterator identities")
    for pos,n in rows.items():
        node=tree.iterators[n["id"]]
        actual=(node.id,node.name,node.level,node.lower_bound,node.upper_bound,node.parent_iterator,
                node.child_iterators,node.computations_list)
        expected=(n["id"],n["name"],n["level"],n["lower"],n["upper"],id_of(n["parent"]),
                  [id_of(p) for p in n["children"]],n["direct"])
        if actual!=expected:
            raise ValueError(f"native AST/Tree mismatch at line {pos}: {actual!r} != {expected!r}")
        if set(tree.get_iterator_subtree_computations(node.id))!=set(n["members"]):
            raise ValueError(f"subtree membership mismatch at native line {pos}")
    state={}
    for cid,comps in ids.items():
        state[cid]={}
        for name in comps:
            path=paths[name]
            labels=roles[name]
            if len(path)!=len(labels) or any(not r for r in labels) or len(set(labels))!=len(labels):
                raise ValueError(f"{cid}/{name}: native loop depth/identity cannot establish requested roles")
            levels=[]
            for i,p in enumerate(path):
                n=rows[p]
                if tree.get_iterator_of_computation(name,i).id!=n["id"]:
                    raise ValueError(f"{cid}/{name}: computation resolves to wrong Tree node on L{i}")
                levels.append(dict(level=i,role=labels[i],node_id=n["id"],name=n["name"],
                                   lower=n["lower"],upper=n["upper"],ast_line=p,ast_name=n["native_name"],
                                   condition=n["condition"],parent=id_of(n["parent"]),
                                   children=[id_of(c) for c in n["children"]],direct=n["direct"],
                                   members=n["members"]))
            state[cid][name]=dict(levels=levels,uncertainty=None)
    return state

