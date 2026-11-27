"""Replay every historically verified proposal from its original assistant response. No model or timer."""
import ast
import csv
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sys
import traceback

from inventory import HERE, ROOT, build, digest, dump, read, sha

VG = HERE.parent/"vg"
sys.path.insert(0, str(ROOT/"P0.5/evaluator"))
sys.path.insert(0, str(VG))
sys.path.append(str(ROOT/"P0.5/planner"))
from native import DATA, compile_and_verify, setup


def modules(work):
    import binding
    import coordinates
    import semantics
    import native_tree
    import protocol
    paths = {m.__name__:Path(m.__file__).resolve() for m in (binding,coordinates,semantics,protocol,native_tree)}
    assert paths == {"binding":VG/"binding.py","coordinates":VG/"coordinates.py",
                     "semantics":VG/"semantics.py","native_tree":VG/"native_tree.py","protocol":ROOT/"P0.5/planner/protocol.py"}
    for name, module in list(sys.modules.items()):
        path = getattr(module, "__file__", None)
        if path and Path(path).resolve().parent == VG:
            paths[name] = Path(path).resolve()
    pending=[VG/"binding.py", VG/"semantics.py"]
    discovered=set()
    while pending:
        source=pending.pop()
        if source in discovered: continue
        discovered.add(source)
        paths[source.stem]=source
        for node in ast.walk(ast.parse(source.read_text())):
            names=([alias.name for alias in node.names] if isinstance(node,ast.Import) else
                   [node.module] if isinstance(node,ast.ImportFrom) and node.module else [])
            for name in names:
                local=VG/(name.split(".")[0]+".py")
                if local.is_file(): pending.append(local)
    if (VG/"ownership.py").exists():
        assert paths["ownership"]==VG/"ownership.py"
    assert Path(binding.bind.__code__.co_filename).resolve() == paths["binding"]
    assert Path(semantics.parse_output.__code__.co_filename).resolve() == paths["semantics"]
    assert semantics.parse_reply is protocol.parse_reply
    assert binding.coordinates is coordinates and binding.checked_tree is native_tree.checked_tree
    coordinates.CACHE = work/"coordinate-witnesses"
    return semantics,binding,dict(paths={k:str(p) for k,p in paths.items()},
          sha256={k:sha(p) for k,p in paths.items()}, witness_cache=str(coordinates.CACHE),
          witness_template_sha256=sha(VG/"coordinate_witness.cpp.in"))


def divergence(rec, old):
    if not rec["parsed"]:
        return dict(stage="parse", detail=rec.get("diagnostic"))
    if not rec["dsl_equal"]:
        return dict(stage="parse", old=old["proposal"], new=rec["new_dsl"])
    for step, orig in zip(rec.get("steps",[]),old["bindings"]):
        if step.get("error"):
            return dict(stage="binding", step=step["step"], action=step["action"],
                        old=orig["action"], new=step.get("native_action"), reason=step["error"])
        if step.get("native_action") != orig["action"]:
            return dict(stage="canonical_prefix", step=step["step"], action=step["action"],
                        old=orig["action"], new=step.get("native_action"))
    if not rec["bound"]:
        return dict(stage="binding", reason=rec.get("diagnostic"))
    if not rec["canonical_equal"]:
        return dict(stage="canonical", old=old["canonical"], new=rec["new_canonical"])
    if not rec["native_legal"]: return dict(stage="final_native_legality", reason=rec.get("diagnostic"))
    if not rec["compiled"]: return dict(stage="compilation", reason=rec.get("diagnostic"))
    if not rec["valid"]: return dict(stage="numerical_validation", reason=rec.get("diagnostic"))
    return None


def candidate(row, program, ids, server, root, evidence, semantics, binding, origin):
    evidence.mkdir()
    rec = dict(row, parsed=False,bound=False,dsl_equal=False,native_legal=False,build_attempted=False,
               compiled=False,verification_attempted=False,valid=False,canonical_equal=False,
               original_decision_requirement="not applicable", runtime_module_evidence=str(origin))
    query = ROOT/row["paths"]["receipt"]
    candidate_path = ROOT/row["paths"]["candidate"]
    assert sha(query)==row["sha256"]["receipt"] and sha(candidate_path)==row["sha256"]["candidate"]
    old=read(candidate_path)
    shutil.copyfile(query,evidence/"original_http.json")
    shutil.copyfile(candidate_path,evidence/"original_candidate.json")
    shutil.copyfile(ROOT/row["paths"]["measurement"],evidence/"original_measure.json")
    choice=read(query)["response"]["choices"][0]
    rec["original_finish_reason"]=choice["finish_reason"]
    reply=choice["message"]["content"]
    assert digest(reply)==row["reply_sha256"]
    (evidence/"reply.txt").write_text(reply)
    rec["schedule_blocks"]=re.findall(r"<schedule\s*>(.*?)</schedule\s*>",reply,flags=re.S|re.I)
    try:
        proposal,label,raw_tag=semantics.parse_output(reply)
        if not proposal.actions:
            raise semantics.ProposalError("expected a concrete schedule in a historically verified reply")
        rec.update(parsed=True,new_dsl=proposal.dsl,parser_form=proposal.form,declared_decision=label,
                   raw_decision_tag=raw_tag,dsl_equal=proposal.dsl==old["proposal"])
        schedule,state,steps,calls,shape=binding.bind(program,ids,proposal)
        rec.update(bound=True,new_canonical=str(schedule),canonical_equal=str(schedule)==old["canonical"],
                   steps=steps,native_prefix_calls=calls,final_state=state,skeleton=shape)
        compile_and_verify(schedule,server,program.temp_files_identifier,root/row["id"],
                           evidence,rec)
    except binding.BindingError as exc:
        rec.update(outcome=exc.outcome,diagnostic=str(exc),steps=exc.steps,native_prefix_calls=exc.calls,
                   final_state=exc.state, attempted_prefix=[s.get("canonical_prefix") for s in exc.steps])
    except semantics.ProposalError as exc:
        rec.update(outcome="parse_failure",diagnostic=str(exc))
    except Exception as exc:
        rec.update(outcome="infrastructure_error",diagnostic=str(exc),traceback=traceback.format_exc())
    rec["last_certified_prefix"]=next((step["canonical_prefix"] for step in reversed(rec.get("steps",[])) if "canonical_prefix" in step), None)
    rec["explicit_native_rejection"]=any(c.get("legality") is False for c in rec.get("native_prefix_calls",[])) or rec.get("outcome")=="illegal"
    rec["first_divergence"]=divergence(rec,old)
    rec["object_hash_equal"] = rec.get("new_object_sha256")==row["original_object_sha256"] if rec["compiled"] else None
    rec["library_hash_equal"] = rec.get("new_library_sha256")==row["original_library_sha256"] if rec["compiled"] else None
    dump(evidence/"result.json",rec)
    return rec


def summarize(results, target):
    fields=["id","kernel","p","q","request_id","parsed","dsl_equal","bound","canonical_equal","native_legal",
            "build_attempted","compiled","verification_attempted","valid","outcome","object_hash_equal","library_hash_equal",
            "new_canonical","last_certified_prefix","explicit_native_rejection","first_divergence","diagnostic"]
    with (target/"ledger.csv").open("w",newline="") as fp:
        writer=csv.DictWriter(fp,fieldnames=fields);writer.writeheader()
        for r in results:
            writer.writerow({k:json.dumps(r[k],ensure_ascii=False) if k=="first_divergence" else r.get(k) for k in fields})
    from collections import Counter
    out={k:sum(r[k] for r in results) for k in ["parsed","dsl_equal","bound","canonical_equal","native_legal",
                                                 "build_attempted","compiled","verification_attempted","valid"]}
    out["total"]=len(results)
    out["outcomes"]=dict(Counter(r["outcome"] for r in results))
    out["per_kernel"]={k:dict(Counter(r["outcome"] for r in results if r["kernel"]==k))
                       for k in sorted({r["kernel"] for r in results})}
    dump(target/"summary.json",out)


def main(attempt):
    if not re.fullmatch(r"attempt-[0-9]{2}",attempt):
        raise ValueError("expected a distinct attempt-NN directory")
    rows = build()
    assert rows == read(HERE/"inventory.json")
    evidence = HERE/attempt
    root = DATA/attempt
    evidence.mkdir()
    root.mkdir()
    semantics,binding,meta=modules(root)
    saved=evidence/"source_snapshot"
    saved.mkdir()
    for name,path in meta["paths"].items():
        shutil.copyfile(path,saved/(name+".py"))
        assert sha(saved/(name+".py"))==meta["sha256"][name]
    shutil.copyfile(VG/"coordinate_witness.cpp.in",saved/"coordinate_witness.cpp.in")
    assert sha(saved/"coordinate_witness.cpp.in")==meta["witness_template_sha256"]
    dump(evidence/"modules.json",meta)
    results=[]
    for kernel in sorted({row["kernel"] for row in rows}):
        work=root/("server-"+kernel)
        work.mkdir()
        batch=[row for row in rows if row["kernel"]==kernel]
        program,ids,server,metadata=setup(kernel,batch,work)
        logging.getLogger("tiralib").setLevel(logging.INFO)
        dump(evidence/("server-"+kernel+".json"),metadata)
        for row in batch:
            assert meta["sha256"] == {k:sha(Path(p)) for k,p in meta["paths"].items()}
            assert meta["witness_template_sha256"] == sha(VG/"coordinate_witness.cpp.in")
            r=candidate(row,program,ids,server,root,evidence/row["id"],semantics,binding,evidence/"modules.json")
            results.append(r)
            summarize(results,evidence)
            print(row["id"],r["outcome"],str(r.get("diagnostic","")).split("\n")[0],flush=True)
    assert len(results)==41
    print((evidence/"summary.json").read_text())


if __name__=="__main__":
    main(sys.argv[1])
