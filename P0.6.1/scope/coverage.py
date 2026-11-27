"""Audit scope_prompt against each frozen generator's original annotation paths."""
import csv
import hashlib
import json
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = Path("/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.6.1/scope/coverage")
EXPECTED = "a8af0101bbc9f19744e7891bf28c8dee38de2285891488e01f8fd3e9a46a7ea2"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def dump(path,obj):
    path.write_text(json.dumps(obj,indent=2)+"\n")

def main():
    assert set(os.sched_getaffinity(0)) <= set(range(4,10))
    assert sha(HERE/"scope_summary_v1.py") == EXPECTED
    DATA.mkdir(parents=True,exist_ok=True)
    os.chdir(DATA)
    import compilot_utils as cu
    from measure import timing_lock
    from tiralib.config import BaseConfig
    from tiralib.tiramisu import TiramisuProgram
    from tiralib.tiramisu.tiramisu_tree import TiramisuTree
    from scope_summary_v1 import scope_prompt as old_prompt
    from scope_summary import scope_prompt
    out=HERE/"coverage"
    out.mkdir(exist_ok=True)
    records=[]
    historic={}
    for pattern in ("runs/*-s11/program.json","P0.5/runs/*-s11/program.json"):
        for path in sorted(ROOT.glob(pattern)):
            record=json.loads(path.read_text())
            historic[record["annotations"]["function_name"]]=(path,record)
    for inv in sorted((ROOT/"analyses/P0/workload-inventory").glob("*.json")):
        name=inv.stem
        spec=json.loads(inv.read_text())
        src=ROOT/spec["generator"]
        rec=dict(kernel=spec["kernel"],size=spec["size"],source=str(src.relative_to(ROOT)),source_sha256=sha(src))
        path=out/(name+".annotations.json")
        if name in historic:
            path,record=historic[name]
            assert Path(record["source"])==src
            ann=record["annotations"]
            origin="frozen program.json"
        else:
            origin="native annotations"
            if path.exists():
                ann=json.loads(path.read_text())
            else:
                target=DATA/name
                target.mkdir(exist_ok=True)
                BaseConfig.base_config.workspace=str(target)
                random.seed(name)
                with timing_lock():
                    program=TiramisuProgram.init_server(src.read_text(),load_annotations=True,load_tree=True)
                ann=program.annotations
                dump(path,ann)
        rec.update(origin=origin,annotation_file=str(path.relative_to(ROOT)),annotation_file_sha256=sha(path))
        assert ann["function_name"]==name
        tree=TiramisuTree.from_annotations(ann)
        _,_,ids=cu.annots_to_c_prog(ann,True)
        if name in historic:
            assert ids==record["ids"] and str(tree)==record["tree"]
        owners={comp:cid for cid,comps in ids.items() for comp in comps}
        displayed=set(ids)
        missing=sorted(set(ann["computations"])-set(owners))
        rec["missing_native_computations"]=",".join(missing)
        prompt=scope_prompt(tree,ids)
        rec["formal_summary_available"]=True
        if not missing:
            assert prompt.encode()==old_prompt(tree,ids).encode()
        assert len(owners)==sum(map(len,ids.values()))
        expected_rows=[]
        covered=set()
        for key,node in tree.iterators.items():
            actual={c for c,v in ann["computations"].items() if node.name in v["iterators"]}
            expected={owners[c] for c in actual if c in owners}
            human=",".join(sorted(expected))
            unmapped=sorted(actual-set(owners))
            if unmapped:
                human=(human or "(none)")+" unmapped/not selectable="+",".join(unmapped)
            parent=tree.iterators[node.parent_iterator] if node.parent_iterator else None
            p=f"{parent.name}[{parent.id[0]},L{parent.id[1]}]" if parent else "forest"
            expected_rows.append(f"L{node.level} {node.name}[{key[0]},L{key[1]}] parent={p} shared={human}")
            covered.update(expected)
        assert set(expected_rows)=={row for row in prompt.splitlines() if row.startswith("L")}
        assert displayed==covered
        forks=int(len(tree.roots)>1)+sum(len(n.child_iterators)>1 for n in tree.iterators.values())
        assert forks==sum(line.startswith("Mutually exclusive") for line in prompt.splitlines())
        path=out/(name+".txt")
        path.write_text(prompt+"\n")
        rec.update(nodes=len(tree.iterators),roots=len(tree.roots),branch_points=forks,covered_ids=",".join(sorted(displayed)),
                   computations=len(ann["computations"]),summary=path.name,summary_sha256=sha(path))
        records.append(rec)
        print(name,rec["nodes"],forks,flush=True)
    assert len(records)==24
    kernels={r["kernel"] for r in records}
    assert len(kernels)==12
    assert all({r["size"] for r in records if r["kernel"]==k}=={"MEDIUM","LARGE"} for k in kernels)
    with (out/"index.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,list(records[0]))
        w.writeheader()
        w.writerows(records)
    dump(out/"audit.json",dict(instances=24,all_displayed_ids_accounted_for=True,formal_summaries=sum(r["formal_summary_available"] for r in records),node_members_verified_from_annotation_paths=True,
         original_summary_generator=EXPECTED,default_summary_generator=sha(HERE/"scope_summary.py"),cpu_affinity=sorted(os.sched_getaffinity(0)),rows=records))
if __name__=="__main__":
    sys.path.insert(0,str(ROOT/"P0.5/evaluator"))
    main()
