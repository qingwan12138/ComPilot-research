"""Recompile the original interface's translation only for unsuccessful strict rows. Never updates strict results."""
import json
import logging
import os
import sys
import traceback
from pathlib import Path
from inventory import HERE,ROOT,build,read,dump,sha
sys.path.insert(0,str(ROOT/"P0.5/evaluator"))
from native import DATA,setup,compile_and_verify


def main(attempt):
    primary=HERE/attempt
    original=build()
    failures=[r for r in original if not read(primary/r["id"]/"result.json")["valid"]]
    target=primary/"historical_interface_controls"
    target.mkdir()
    data=DATA/attempt/"historical_interface_controls"
    data.mkdir()
    summary=[]
    for kernel in sorted({r["kernel"] for r in failures}):
        batch=[r for r in failures if r["kernel"]==kernel]
        work=data/("server-"+kernel)
        work.mkdir()
        program,ids,server,meta=setup(kernel,batch,work)
        logging.getLogger("tiralib").setLevel(logging.INFO)
        import compilot_utils as cu
        assert Path(cu.__file__).resolve()==ROOT/"reference/src/compilot_utils.py"
        meta["legacy_translator_sha256"]=sha(Path(cu.__file__))
        dump(target/("setup-"+kernel+".json"),meta)
        for row in batch:
            evidence=target/row["id"]
            evidence.mkdir()
            rec=dict(id=row["id"],kernel=row["kernel"],seed=row["seed"],size="MEDIUM",valid=False,
                     compiled=False,primary_result=str(primary/row["id"]/"result.json"),
                     independent_of_strict_counts=True,translator=str(Path(cu.__file__).resolve()))
            try:
                raw=read(ROOT/row["paths"]["receipt"])["response"]["choices"][0]["message"]["content"]
                dsl=cu.extract_transformation_commands(raw)
                assert dsl==row["original_dsl"]
                s=cu.llm_sched_str_to_sched(dsl,program,program.annotations,ids)
                rec.update(dsl=dsl,canonical=str(s),original_canonical=row["original_canonical"],
                           canonical_equal=str(s)==row["original_canonical"])
                if not rec["canonical_equal"]:
                    raise ValueError("original frozen translator did not reproduce historical canonical")
                compile_and_verify(s,server,program.temp_files_identifier,data/row["id"],evidence,rec)
            except Exception as exc:
                rec.update(outcome="diagnostic_failure",diagnostic=str(exc),traceback=traceback.format_exc())
            dump(evidence/"result.json",rec)
            summary.append(rec)
            print(row["id"],rec["outcome"],flush=True)
    dump(target/"summary.json",dict(control_rows=len(summary),from_strict_failures_only=True,
        canonical_equal=sum(r.get("canonical_equal",False) for r in summary),
        compiled=sum(r["compiled"] for r in summary),verified=sum(r["valid"] for r in summary),
        ids=[r["id"] for r in summary],never_counted_in_new_interface=True))


if __name__=="__main__":
    main(sys.argv[1])
