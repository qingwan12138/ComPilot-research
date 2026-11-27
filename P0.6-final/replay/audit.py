"""Independently reconstruct the regression funnel from raw native and verifier receipts."""
import collections
import csv
import json
import sys
from pathlib import Path

from inventory import HERE, ROOT, build, read, sha, dump


def check(attempt):
    folder = HERE/attempt
    current = build()
    grouped = collections.defaultdict(list)
    inputs = {r["id"]:r for r in current}
    records = sorted(folder.glob("P0-*/result.json"))
    assert {p.parent.name for p in records} == set(inputs)
    modules=read(folder/"modules.json")
    assert modules["sha256"] == {name:sha(folder/"source_snapshot"/(name+".py")) for name in modules["paths"]}
    assert modules["witness_template_sha256"]==sha(folder/"source_snapshot/coordinate_witness.cpp.in")
    assert all(Path(path).parent == HERE.parent/"vg" for name,path in modules["paths"].items() if name!="protocol")
    ledger = {r["id"]: r for r in csv.DictReader((folder/"ledger.csv").open())}
    assert len(ledger)==41
    for file in records:
        row=read(file)
        source=inputs[row["id"]]
        src=file.parent
        assert row["reply_sha256"] == sha(src/"reply.txt") == source["reply_sha256"]
        assert sha(src/"original_http.json") == source["sha256"]["receipt"]
        assert sha(src/"original_candidate.json") == source["sha256"]["candidate"]
        assert sha(src/"original_measure.json") == source["sha256"]["measurement"]
        assert row["original_dsl"] == source["original_dsl"]
        assert row["original_canonical"] == source["original_canonical"]
        expected = {k:row[k] for k in ["parsed","bound","native_legal","compiled","verification_attempted","valid"]}
        for key,v in expected.items():assert str(v)==ledger[row["id"]][key]
        if row["bound"]:
            assert len(row["steps"])>0 and all("error" not in st for st in row["steps"])
            assert row["steps"][-1]["canonical_prefix"] == row["new_canonical"]
            assert read(src/"final_legality.json")["argv"] == row["final_legality_argv"]
        if row["build_attempted"]:
            assert row["native_legal"]
            meta=read(src/"compile.json")
            assert meta["argv"]==row["compile_argv"]
            assert meta["argv"][1:]==["execution_no_check",row["new_canonical"]]
            assert meta["cwd"]==row["native_cwd"] and Path(meta["cwd"]).name==row["id"]
            assert sha(src/"compile.stdout")==meta["stdout_sha256"] and sha(src/"compile.stderr")==meta["stderr_sha256"]
        if row["compiled"]:
            assert row["empty_candidate_outputs"] and row["build_attempted"]
            assert sha(Path(row["object_path"]))==row["new_object_sha256"]
            assert sha(Path(row["library_path"]))==row["new_library_sha256"]
            assert Path(row["object_path"]).parent==Path(row["library_path"]).parent==Path(row["native_cwd"])
        if row["verification_attempted"]:
            assert row["compiled"]
            meta=read(src/"verification.json")
            raw=json.loads(meta["stdout"])
            argv=meta["argv"]
            assert argv[-6:] == [str(ROOT/"P0.5/verify/verify.py"),row["kernel"],"MEDIUM",row["library_path"],"--seed",str(row["seed"])]
            assert raw["status"]==row["verify_status"] and meta["rc"]==row["verify_rc"]
            if row["valid"]:
                assert raw["status"]=="VALID" and meta["rc"]==0 and raw["library_sha256"]==row["new_library_sha256"]
                assert raw["deterministic"] and len(raw["trials"])==2 and all(all(t["checks"].values()) for t in raw["trials"])
        if not row["valid"]:
            assert row["first_divergence"] and row.get("diagnostic")
            div=row["first_divergence"]
            short=row["diagnostic"].splitlines()[0]
            grouped[short.split(": ",1)[-1]].append(dict(id=row["id"],p=row["p"],q=row["q"],first_divergence=div))
    summary=read(folder/"summary.json")
    assert summary["total"]==len(records)==41 and summary["valid"]==sum(read(r)["valid"] for r in records)
    result=dict(records_checked=len(records),component_fingerprints=modules["sha256"],new_native_rebuilds=summary["compiled"],
          valid=summary["valid"],failed_with_diagnostics=41-summary["valid"],by_diagnostic=dict(grouped))
    dump(folder/"audit.json",result)
    print(json.dumps({k:v for k,v in result.items() if k not in ["by_diagnostic","component_fingerprints"]}))


if __name__=="__main__":
    check(sys.argv[1])
