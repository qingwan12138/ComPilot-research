"""Independent build and verifier fixtures. This entry point never consumes historical replies."""
from pathlib import Path
import os
import sys
import tempfile
import json
from inventory import HERE, ROOT, build, dump
sys.path.insert(0, str(ROOT/"P0.5/evaluator"))
from native import DATA, setup, compile_and_verify, raw
from tiralib.tiramisu import Schedule
from measure import Measurement
import yaml


def main():
    root = DATA/"fixtures"
    root.mkdir(parents=True,exist_ok=True)
    data=Path(tempfile.mkdtemp(prefix="independent-",dir=root))
    evidence=HERE/"fixtures"/data.name
    evidence.mkdir(parents=True)
    rows = build()
    out = []
    for kernel in ("gemm", "2mm", "jacobi2d", "cholesky"):
        work=data/kernel
        work.mkdir()
        result=evidence/kernel
        result.mkdir()
        p,ids,server,meta=setup(kernel,[r for r in rows if r["kernel"]==kernel],work)
        dump(result/"setup.json",meta)
        rec=dict(kernel=kernel,size="MEDIUM",seed=11,fixture="unscheduled compile/check only")
        compile_and_verify(Schedule(p),server,p.temp_files_identifier,work/"candidate",result,rec)
        dump(result/"result.json",rec)
        assert rec["valid"]
        out.append(rec)
        print("fixture",kernel,rec["outcome"],flush=True)
    # Fresh candidate with the correct ABI and no output mutation must fail the independent oracle.
    stub=data/"noop.c"
    stub.write_text("int function_gemm_MEDIUM(void *a,void *b,void *c){return 0;}\n")
    so=data/"noop.so"
    compile_result=raw("negative_build",["/usr/bin/gcc","-fPIC","-shared",str(stub),"-o",str(so)],data,dict(os.environ),evidence)
    assert compile_result.returncode == 0
    m=Measurement("gemm","MEDIUM",data,[23,85,89,94],23,11,
                  lambda event, **d: dump(evidence/("negative_"+event+".json"),d))
    negative=m.verify(so,False,11)
    assert negative["status"]=="INVALID" and negative["verify_rc"]==1
    dump(evidence/"fixtures.json",dict(baselines=out,negative=negative,formal_candidates_executed=0))
    print("negative fixture INVALID",flush=True)


if __name__ == "__main__":
    main()
