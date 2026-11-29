from scripts.audit_p1_search_behavior import bound_identity

CTX=("fixture","source",(32,32),("a","b"),("a.i","b.j"))


def step(name, op, args, roles, native):
    return {"action":f"{name}.{op}({args})","native_action":native,"affected_computations":["a","b"],
            "bindings":[{"role":r,"node_id":["a",i],"members":["a","b"]} for i,r in enumerate(roles)]}


def key(*steps):
    return bound_identity({"bindings":steps,"canonical":"|".join(s["native_action"] for s in steps)},CTX)


def test_shared_parallel_targets_and_different_roles():
    a=step("comp00","Parallelize","L0",["i"],"P(L0)")
    b=step("comp01","Parallelize","L0",["i"],"P(L0)")
    c=step("comp01","Parallelize","L0",["k"],"P(L0)")
    assert key(a)[0]==key(a,b)[0]
    assert key(a)[1]!=key(a,b)[1]
    assert key(a)[0]!=key(c)[0]


def test_skew_uses_solved_native_factors():
    def skew(factors):
        return step("comp00","Skew","L0,L1",["i","j"],f"S(L0,L1,{factors},comps=['a','b'])")
    assert key(skew("-1,2"))[0]!=key(skew("1,2"))[0]
    assert key(skew("unknown"))[:2]==(None,None)
