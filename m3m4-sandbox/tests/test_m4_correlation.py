import json
from dataclasses import replace
from pathlib import Path

import pytest
from m3_search.cache import ArtifactMemo
from m3_search.keys import KernelCodeKey
from m4_static.binary_e1 import analyze, compare
from scripts.build_m4_correlation_table import rows_for

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT.parent / "feasibility-v1.1/P1-Batch1"


def test_architecture_and_abi_separate_identical_instruction_bytes():
    row = json.loads((ROOT/"reports/a1.json").read_text())["rows"][0]
    a = analyze(row["artifact"],row["symbol"],target="q",config="c")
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


def test_selected_proposal_only_gets_confirmation_and_review_flag():
    records=json.loads((ROOT/"reports/a1.json").read_text())["rows"]
    index={(r["run_id"],r["so_sha256"]):r for r in records}
    name="3mm-MEDIUM-s11"
    rows=rows_for(BATCH,BATCH/f"evidence/completed/{name}.json",index,{name:"archived review"})
    final,=[r for r in rows if r["final_speedup"] is not None]
    assert final["proposal_id"]=="p017" and final["noise_flagged"] is True
    assert final["YMM_DELTA"]==45 and final["STACK_FRAME_BYTES_DELTA"]==80
    assert final["confirmation_rel_mad_pct"]==pytest.approx(7.52,abs=0.02)
    gc=next(r for r in rows if r["proposal_id"]=="p001")
    assert gc["static_coverage"]=="NO_ARCHIVED_KERNEL" and gc["search_speedup"]>0
    assert gc["noise_flagged"]=="UNAVAILABLE" and gc["XMM_DELTA"]=="UNAVAILABLE"
    same=next(r for r in rows if r["proposal_id"]=="p027")
    assert same["static_source"]=="base" and same["final_speedup"] is None
