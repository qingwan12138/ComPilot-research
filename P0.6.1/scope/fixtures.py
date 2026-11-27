"""Run predeclared LARGE Cholesky fixtures through the frozen binder and independent oracle."""
import os
from pathlib import Path
import sys
import traceback

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = Path("/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.6.1/scope")
sys.path[:0] = [str(ROOT/"P0.6-final/replay"), str(ROOT/"P0.5/evaluator")]
from inventory import dump, read, sha
from native import setup, raw, PROFILE, VERIFY
from replay import modules
from measure import Measurement, timing_lock
from scope_summary import scope_prompt
from tiralib.tiramisu.function_server import ResultInterface
import yaml

CASES = [
    ("inner-reduction", "comp02.Unroll(L2,4)"),
    ("diagonal-branch", "comp03.Unroll(L1,4)"),
    ("inner-tiling", "comp02.Tile2D(L1,L2,8,8)"),
    ("sibling-negative", "comp02.Interchange(L0,L1)"),
]

def run(attempt):
    evidence = HERE/attempt
    evidence.mkdir()
    work = DATA/attempt
    work.mkdir(parents=True)
    sem, bind, origin = modules(work)
    dump(evidence/"modules.json",origin)
    historic = ROOT/"P0.5/runs/P05-cholesky-LARGE-s11"
    backend = read(historic/"backend-setup.json")
    src = Path(backend["source"])
    row = dict(paths=dict(generator=str(src),program=str(historic/"program.json")),
               sha256=dict(generator=backend["generator_sha256"]))
    server_dir=work/"server"
    server_dir.mkdir()
    p,ids,server,meta = setup("cholesky",[row],server_dir)
    assert p.name == "function_cholesky_LARGE"
    dump(evidence/"server.json",meta)
    (evidence/"scope.txt").write_text(scope_prompt(p.tree,ids)+"\n")
    profile = yaml.safe_load(PROFILE.read_text())["execution_profile"]
    results = []
    for label,dsl in CASES:
        out = evidence/label
        out.mkdir()
        build = work/label
        build.mkdir()
        res = dict(label=label,dsl=dsl,size="LARGE",kernel="cholesky",valid=False)
        try:
            proposal,_,_ = sem.parse_output(f"<schedule>{dsl}</schedule>")
            sched,state,steps,calls,skeleton = bind.bind(p,ids,proposal)
            dump(out/"binding.json",dict(state=state,steps=steps,calls=calls,skeleton=skeleton))
            res["canonical"] = str(sched)
            env = dict(os.environ,MIN_RUNS="1",MAX_RUNS="1",TIME_BUDGET="-1")
            proc = raw("legality",[str(server),"legality",sched.get_legality_str()],build,env,out)
            assert proc.returncode == 0 and ResultInterface(proc.stdout).legality
            res["legal"] = True
            stem = p.temp_files_identifier
            (build/(stem+"_wrapper")).symlink_to("/bin/true")
            obj = build/(stem+".o")
            so = build/(stem+".o.so")
            assert not obj.exists() and not so.exists()
            proc = raw("compile",[str(server),"execution_no_check",str(sched)],build,env,out)
            assert proc.returncode == 0 and ResultInterface(proc.stdout).success and obj.is_file() and so.is_file()
            res.update(object=str(obj),library=str(so),object_sha256=sha(obj),library_sha256=sha(so))
            m = Measurement("cholesky","LARGE",build,profile["cpu_affinity"],profile["primary_cpu"],11,
                            lambda event, **details: dump(out/(event+".json"),details))
            with timing_lock():
                verdict = m.verify(so,False,11)
            dump(out/"verifier.json",verdict)
            assert verdict["status"]=="VALID" and verdict["verify_rc"]==0 and verdict["deterministic"]
            assert len(verdict["trials"])==2 and all(all(t["checks"].values()) for t in verdict["trials"])
            assert verdict["library_sha256"]==res["library_sha256"]
            res.update(valid=True,outcome="VALID")
        except bind.BindingError as exc:
            res.update(outcome=exc.outcome,error=str(exc))
            dump(out/"binding.json",dict(state=exc.state,steps=exc.steps,calls=exc.calls))
        except Exception:
            res.update(outcome="fixture_error",error=traceback.format_exc())
        results.append(res)
        dump(out/"result.json",res)
        dump(evidence/"results.json",results)
        print(label,res["outcome"],flush=True)
    assert sum(r["valid"] for r in results)>=2
    assert results[-1]["outcome"] != "VALID"

if __name__ == "__main__":
    run(sys.argv[1])

