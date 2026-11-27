"""Track which computations share each projected coordinate on the next tree."""
def expected_ownership(state,op,levels,affected,bindings,roles,step):
    rows={name:spec["levels"] for block in state.values() for name,spec in block.items()}
    ownership={name:[set(m) for m in spec.get("schedule_members",[n["members"] for n in spec["levels"]])]
               for block in state.values() for name,spec in block.items()}
    prior_ranks={name:len(members) for name,members in ownership.items()}
    if op=="Fuse":
        # Fusing at Lk also merges any previously separate ancestor coordinates.
        # Computations outside the selected innermost blocks can share ancestors.
        left,right=(b["comp"] for b in bindings)
        for i in range(levels[0]+1):
            a,b=rows[left][i],rows[right][i]
            if a["node_id"]==b["node_id"]:
                continue
            merged=set(a["members"])|set(b["members"])
            for name in merged:
                roles[name][i]=f"fused{step}_axis{i}"
                ownership[name][i]=merged.copy()
    else:
        for name in affected:
            row=ownership[name]
            if op=="Interchange":
                i,j=levels
                row[i],row[j]=row[j],row[i]
            if op.startswith("Tile") or op=="Unroll":
                start,stop=levels[0],levels[-1]+1
                real=row[start:stop]
                padded=op.startswith("Tile") and len(row)==levels[-1]
                row[start:stop]=real+([set(bindings[-1]["members"])|{name}] if padded else [])+real
        if op.startswith("Tile"):
            padded={name for name in affected if prior_ranks[name]==levels[-1]}
            for name in affected:
                ownership[name][levels[-1]]=ownership[name][levels[-1]]|padded
    return ownership

def verify_ownership(state,expected,old_roles,levels):
    for block in state.values():
        for name,spec in block.items():
            if "pieces" in spec:
                full=spec["pieces"]["full"]["levels"]
                tail=spec["pieces"]["tail"]["levels"]
                if [set(n["members"]) for n in full]!=expected[name]:
                    raise ValueError(f"{name}: full unroll update membership mismatch")
                tail_expected=expected[name].copy()
                del tail_expected[levels[0]+1]
                if [set(n["members"]) for n in tail]!=tail_expected:
                    raise ValueError(f"{name}: unroll tail membership mismatch")
                continue
            observed=[set(n["members"]) for n in spec["levels"]]
            if [expected[name][n.get("schedule_level",n["level"])] for n in spec["levels"]]!=observed:
                raise ValueError(f"{name}: native AST block ownership changed outside the requested transformation")

