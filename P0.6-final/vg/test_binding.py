"""Deterministic native V-G regression matrix. No model client."""
import json,re,sys
from copy import deepcopy
from pathlib import Path
from probe import load,D
from tiralib.config import BaseConfig
import os
from binding import bind,BindingError
from protocol import parse_reply
from native_tree import checked_tree
import coordinates

HERE=Path(__file__).resolve().parent

def write(path,obj):
    temp=path.with_suffix(".partial")
    temp.write_text(json.dumps(obj,indent=1,ensure_ascii=False)+"\n")
    temp.replace(path)

def run():
    programs={}
    raw=[]
    def check(case,kernel,dsl,outcome="accepted",runtime=False):
        if kernel not in programs:
            programs[kernel]=load(kernel)
        p,ids=programs[kernel]
        workspace=D/("server_"+kernel)
        os.chdir(workspace)
        BaseConfig.base_config.workspace=str(workspace)
        row=dict(case=case,kernel=kernel,dsl=dsl)
        raw.append(row)
        try:
            sched,state,steps,calls,shape=bind(p,ids,parse_reply(dsl))
            row.update(outcome="accepted",steps=steps,calls=calls,state=state,canonical=str(sched))
            assert outcome=="accepted",case
            for step in steps:
                assert step["coordinate_proofs"] and all(x["verified"] for x in step["coordinate_proofs"].values())
            if runtime:
                result=p.server.run("execution",schedule=sched,min_runs=1,delete_files=False)
                row["native_execution"]=dict(success=result.success,legality=result.legality,
                    elapsed_samples=result.exec_times,isl_ast=result.isl_ast,additional_info=result.additional_info)
                assert result.success and result.legality and len(result.exec_times)==1,case
        except BindingError as error:
            row.update(outcome=error.outcome,reason=str(error),steps=error.steps,calls=error.calls,state=error.state)
            assert outcome==error.outcome,(case,str(error).splitlines()[0])
        finally:
            write(D/"native-test-raw.json",raw)
        print(f"PASS {case} {row['outcome']}",flush=True)
        return row
    def labels(row,comp):
        blocks=row["state"]
        spec=next(block[comp] for block in blocks.values() if comp in block)
        return [n["role"] for n in spec["levels"]]
    base="comp00."
    r=check("Fuse distinct roots","fixture",base+"Fuse(comp01,L0)",runtime=True)
    assert r["steps"][0]["shared_before"] is False
    assert labels(r,"first")[0]==labels(r,"second")[0]=="fused1_axis0"
    r=check("Skew solver coordinates","gemm","comp01.Skew(L1,L2)",runtime=True)
    assert labels(r,"C_out")==["i","skew1_axis0","skew1_axis1"]
    assert r["calls"][-1]["additional_info"].startswith("skewing_factors:")
    r=check("Reverse","fixture",base+"Reverse(L1)",runtime=True)
    assert "-x1" in r["steps"][0]["coordinate_proofs"]["first"]["expected_change"]
    r=check("Tile2D","fixture",base+"Tile2D(L0,L1,2,3)",runtime=True)
    assert labels(r,"first")==["i.outer","j.outer","i.inner","j.inner","k"]
    r=check("Tile3D","fixture",base+"Tile3D(L0,L1,L2,2,3,4)",runtime=True)
    assert labels(r,"first")==["i.outer","j.outer","k.outer","i.inner","j.inner","k.inner"]
    r=check("Interchange equal bounds","fixture",base+"Interchange(L0,L1)",runtime=True)
    assert labels(r,"first")==["j","i","k"]
    r=check("Parallelize","fixture",base+"Parallelize(L0)",runtime=True)
    assert labels(r,"first")==["i","j","k"]
    r=check("Unroll quotient and lane","fixture",base+"Unroll(L2,4)",runtime=True)
    assert labels(r,"first")==["i","j","k.outer","k.inner"]
    r=check("Fuse followed by logical alias","fixture",base+"Fuse(comp01,L0)+comp01.Parallelize(@fused1_axis0)")
    assert r["steps"][1]["bindings"][0]["node_id"]==r["steps"][0]["merged_node"] or tuple(r["steps"][0]["merged_node"])==r["steps"][1]["bindings"][0]["node_id"]
    r=check("Tile then unroll inner","gemm","comp01.Tile2D(L1,L2,16,16)+comp01.Unroll(@k.inner,4)")
    assert r["steps"][-1]["bindings"][0]["level"]==3
    r=check("Tile3D then interchange inner","fixture",base+"Tile3D(L0,L1,L2,2,3,4)+"+base+"Interchange(@i.inner,@j.inner)")
    assert labels(r,"first")[-3:]==["j.inner","i.inner","k.inner"]
    r=check("Interchange then unroll by role","gemm","comp01.Interchange(L1,L2)+comp01.Unroll(@k,4)")
    assert r["steps"][1]["bindings"][0]["level"]==2
    r=check("Fuse reversed operands already shared","2mm","comp01.Fuse(comp00,L0)")
    assert r["steps"][0]["shared_before"] and r["canonical"]=="F(L0,comps=['tmp_prod', 'tmp_init'])"
    r=check("Lower-rank guarded tile","2mm","comp01.Tile2D(L1,L2,16,16)")
    assert r["steps"][0]["tile_guards"]["tmp_init"]["value"]==0
    r=check("Unroll full and tail","cholesky","comp02.Unroll(L2,4)")
    assert r["steps"][-1]["partition_proofs"]["A_sub"]["covers_previous_domain"]
    assert r["state"]["comp02"]["A_sub"]["pieces"]["tail"]["levels"][-1]["role"]=="k"
    check("Stale source role after tile","fixture",base+"Tile2D(L0,L1,2,3)+"+base+"Reverse(@i)","rebind_required")
    check("Stale coordinate after skew","gemm","comp01.Skew(L1,L2)+comp01.Reverse(@k)","rebind_required")
    check("Stale source role after fuse","fixture",base+"Fuse(comp01,L0)+"+base+"Reverse(@i)","rebind_required")
    check("Out of range after interchange","gemm","comp01.Interchange(L1,L2)+comp01.Parallelize(L7)","rebind_required")
    check("Unknown logical computation","gemm","comp99.Unroll(L1,4)","rebind_required")
    check("Reduction illegal","gemm","comp01.Parallelize(L1)","illegal")
    from tiralib.tiramisu.tiramisu_tree import TiramisuTree
    reference=next(row for row in raw if row["case"]=="Interchange equal bounds")["steps"][0]
    ast=reference["witness_ast"]
    tree=TiramisuTree.from_isl_ast_string_list(ast.splitlines())
    ids=programs["fixture"][1]
    roles={name:[n["role"] for n in spec["levels"]] for names in reference["after"].values() for name,spec in names.items()}
    tests={}
    for label,edit in [("iterator name",lambda n:setattr(n,"name","wrong")),
                        ("parent",lambda n:setattr(n,"parent_iterator",("wrong",9))),
                        ("children",lambda n:setattr(n,"child_iterators",[])),
                        ("lower",lambda n:setattr(n,"lower_bound",33)),
                        ("upper",lambda n:setattr(n,"upper_bound",77)),
                        ("direct owner",lambda n:setattr(n,"computations_list",["wrong"]))]:
        broken=deepcopy(tree);edit(broken.iterators[broken.roots[0]])
        try: checked_tree(broken,ids,roles,ast)
        except ValueError as e: tests[label]=str(e)
        else: raise AssertionError(label)
    b=coordinates.executable(programs["fixture"][0])
    cert=reference["coordinate_proofs"]["first"]
    try: coordinates.prove(b,cert["previous"],reference["native_maps"]["first"],coordinates.coordinate_change(3,"",[],[]))
    except ValueError as e: tests["equal bounds incorrect role map"]=str(e)
    else: raise AssertionError("swapped same-size axes certified as unchanged")
    write(HERE/"tamper-tests.json",tests)
    write(HERE/"native-test-summary.json",dict(passed=True,cases=[{k:r[k] for k in ("case","kernel","dsl","outcome")} for r in raw],
         executable_checks=sum("native_execution" in x for x in raw),tamper_tests=list(tests),raw=str(D/"native-test-raw.json")))
    print("PASS all native operations, multi-step, stale references and corrupt witnesses",flush=True)

if __name__=="__main__": run()

