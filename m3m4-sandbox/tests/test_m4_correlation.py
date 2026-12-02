import json
import hashlib
from dataclasses import replace
from pathlib import Path

import pytest
from m3_search.cache import ArtifactMemo
from m3_search.keys import KernelCodeKey
from m4_static.binary_e1 import analyze, compare
from scripts.build_m4_correlation_table import rows_for, METRICS
from test_m4_binary import fixture_elf

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT.parent / "feasibility-v1.1/P1-Batch1"


def test_architecture_and_abi_separate_identical_instruction_bytes(tmp_path):
    a = analyze(fixture_elf(tmp_path/"elf"),target="q",config="c")
    key = KernelCodeKey(**a["KernelCodeKey"])
    assert key.architecture=="EM_X86_64" and key.abi.startswith("ELF64-LE:")
    memo = ArtifactMemo()
    memo.static_put(key,{"YMM":5})
    for field,value in (("architecture","EM_RISCV"),("abi",key.abi+"-variant")):
        other = replace(key,**{field:value})
        assert key.digest!=other.digest and memo.static_get(other) is None
        different = dict(a,**{field:value})
        assert compare(a,different)["COMPARABILITY"]=="NOT_COMPARABLE"
        assert compare(a,different)["IDENTITY_STATUS"]=="KERNEL_IDENTITY_UNKNOWN"
    old = memo.to_dict()
    del old["static"][0]["key"]["architecture"]
    assert ArtifactMemo.from_dict(old).static_get(key) is None


def test_selected_proposal_only_gets_confirmation_and_review_flag(tmp_path):
    # Self-contained sealed unit fixture. Historical P1 outputs stay read-only;
    # their host-specific paths are not prerequisites for testing the join rule.
    name="3mm-MEDIUM-s11"
    run = tmp_path/"runs"/name
    run.mkdir(parents=True)
    (run/"checkpoint.json").write_text(json.dumps(dict(completed=True)))
    files = {}
    def sealed(relative, value):
        path = run/relative
        path.parent.mkdir(parents=True,exist_ok=True)
        raw = json.dumps(value).encode()
        path.write_bytes(raw)
        files[str(Path("/sealed/P1/runs")/name/relative)] = hashlib.sha256(raw).hexdigest()
    baseline, winner, missing = "b"*64, "c"*64, "d"*64
    for proposal, artifact in (("unscheduled",baseline),("p001",missing),("p017",winner),("p027",baseline)):
        sealed(proposal+"/candidate.json",dict(outcome="ran",object=artifact,paired_speedup=1.25,
                                              verification=dict(status="VALID"),proposal=proposal))
        if proposal != "unscheduled":
            sealed(proposal+"/planner.json",dict(candidate_text=proposal,q_prior=0,q_after=1))
    sealed("confirmation/result.json",dict(selected_folder="p017",selected_sha=winner,
        paired_speedup=2.,noise_flagged=False,baseline_raw_ms=[1.8496,2.,2.1504],raw_ms=[1.,1.,1.]))
    seal = tmp_path/"evidence/completed"/(name+".json")
    seal.parent.mkdir(parents=True)
    seal.write_text(json.dumps(dict(run=name,audit=dict(run="/sealed/P1/runs/"+name),files=files)))
    static = dict(KernelCodeKey={},IDENTITY_STATUS="KERNEL_CODE_CHANGED",PARALLEL_CODEGEN="PARALLEL_REGION_GENERATED",
                  **dict.fromkeys(METRICS,0))
    index={(name,baseline):dict(static,label="base"),
           (name,winner):dict(static,label="selected",YMM_DELTA=45,STACK_FRAME_BYTES_DELTA=80)}
    rows=rows_for(tmp_path,seal,index,{name:"archived review"})
    final,=[r for r in rows if r["final_speedup"] is not None]
    assert final["proposal_id"]=="p017" and final["noise_flagged"] is True
    assert final["YMM_DELTA"]==45 and final["STACK_FRAME_BYTES_DELTA"]==80
    assert final["confirmation_rel_mad_pct"]==pytest.approx(7.52,abs=0.02)
    gc=next(r for r in rows if r["proposal_id"]=="p001")
    assert gc["static_coverage"]=="NO_ARCHIVED_KERNEL" and gc["search_speedup"]>0
    assert gc["noise_flagged"]=="UNAVAILABLE" and gc["XMM_DELTA"]=="UNAVAILABLE"
    same=next(r for r in rows if r["proposal_id"]=="p027")
    assert same["static_source"]=="base" and same["final_speedup"] is None
    (run/"p017/candidate.json").write_text("{}")
    with pytest.raises(ValueError,match="Sealed file mismatch"):
        rows_for(tmp_path,seal,index,{})
