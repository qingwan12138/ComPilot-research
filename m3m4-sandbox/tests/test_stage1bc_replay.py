import json
from pathlib import Path

from scripts.verify_phase2_stage1bc import ARCHIVE, verify


def test_stage1bc_sealed_replay():
    report = verify(ARCHIVE)
    expected = Path(__file__).resolve().parents[1] / "reports/phase2-route2-replay.json"
    assert report == json.loads(expected.read_bytes())
    assert len(report["ownership_conflicts"]) == 124
    assert all(row["outcome"] == "SCOPE_CONFLICT" for row in report["ownership_conflicts"])
    assert len(report["sequences"]) == 6
    assert report["recall"] == {"DIRECT": 21, "UNKNOWN_CERTIFIED": 1}
    unknown = [step for case in report["sequences"] for step in case["steps"] if "UNKNOWN" in step["flags"]]
    assert [(s["action"], s["transition_status"]) for s in unknown] == [("comp01.Fuse(comp00,L0)", "CERTIFIED")]
    for case in report["sequences"]:
        assert all(step["recall"] in {"DIRECT", "UNKNOWN_CERTIFIED"} for step in case["steps"])
    assert round(report["winners"]["3mm-MEDIUM-s11-D"]["paired_speedup"], 3) == 5.574
