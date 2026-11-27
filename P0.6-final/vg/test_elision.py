import json,os
from pathlib import Path
from probe import D,ROOT,load,try_one
from tiralib.tiramisu import TiramisuProgram
from tiralib.config import BaseConfig
import compilot_utils as cu
def records():
    p,ids=load("fixture")
    out=[]
    for dsl,ok in [
        ("comp00.Tile2D(L0,L1,24,4)",True),
        ("comp00.Tile2D(L0,L1,4,24)+comp00.Parallelize(L0)",True),
        ("comp00.Tile2D(L0,L1,24,4)+comp00.Parallelize(L0)",True),
        ("comp00.Tile2D(L0,L1,24,4)+comp00.Reverse(L0)",False),
        ("comp00.Tile2D(L0,L1,24,4)+comp01.Parallelize(L0)",True)]:
        r=try_one(p,ids,dsl)
        assert (r["outcome"]=="ok")==ok
        if not ok: assert "different coordinate" in r["reason"]
        else: assert r["steps"][0]["elided_coordinates"]["first"][0]["value"]==0
        if dsl=="comp00.Tile2D(L0,L1,24,4)+comp00.Parallelize(L0)":
            assert r["steps"][-1]["parallel_axis_proofs"][0]["lowered_parallel_verified"]
        out.append(r)
    p,ids=load("gemm")
    negative=try_one(p,ids,"comp01.Tile2D(L1,L2,1200,1100)+comp01.Parallelize(L1)")
    out.append(negative)
    assert negative["outcome"]=="illegal"
    assert negative["calls"][-1]["operation"]=="materialized_parallel_legality"
    assert negative["calls"][-1]["legality"] is False
    cwd=D/"elision-server-2mm-MEDIUM";cwd.mkdir(exist_ok=True)
    os.chdir(cwd);BaseConfig.base_config.workspace=str(cwd)
    gen=next((ROOT/"dependencies/polybench-tiramisu").rglob("function_2mm_MEDIUM_generator.cpp"))
    p=TiramisuProgram.init_server(gen.read_text(),load_annotations=True,load_tree=True)
    _,_,ids=cu.annots_to_c_prog(p.annotations,True)
    for run,case in [("s11","p033"),("s23","p039"),("s23","p044"),("s23","p045")]:
        original=json.loads((ROOT/"runs"/("P0-2mm-MEDIUM-"+run)/case/"candidate.json").read_text())
        r=try_one(p,ids,original["proposal"])
        r["historical_id"]=run+"-"+case
        assert r["outcome"]=="ok" and r["schedule"]==original["canonical"]
        if case=="p044":
            proof=r["steps"][-1]["parallel_axis_proofs"][0]
            assert proof["visible_level"]==0 and proof["schedule_level"]==2
            assert proof["legality"] and proof["lowered_parallel_verified"]
            assert proof["target_iterator"]=="c5" and proof["comps"]==["D_beta","D_prod"]
        out.append(r)
    return out
if __name__=="__main__":
    rows=records()
    raw=D/"native-elision-raw.json"
    raw.write_text(json.dumps(rows,indent=1))
    summary=dict(passed=True,cases=[dict(dsl=r["dsl"],outcome=r["outcome"],historical_id=r.get("historical_id")) for r in rows],
                 raw=str(raw))
    (Path(__file__).resolve().parent/"native-elision-summary.json").write_text(json.dumps(summary,indent=1))
    print("PASS 10 axis-elision cases, including four historical canonical schedules",flush=True)

