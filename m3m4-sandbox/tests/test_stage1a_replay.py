from pathlib import Path
import json
import pytest
from scripts.replay_stage1a_cache import replay_run
from phase2_stage1a.evidence import extracted_runs
from scripts.verify_phase2_stage1a import verify

ARCHIVE = Path(__file__).resolve().parents[1] / 'phase1-45-20261202' / 'phase1-45runs-evidence.tar'

def test_verified_archive_drives_cache_and_preserves_parent(tmp_path):
    run_id = "gemm-MEDIUM-s53-E"
    with extracted_runs(ARCHIVE, tmp_path, {run_id}) as (runs, manifest):
        row = next(r for r in manifest["runs"] if r["id"] == run_id)
        report = replay_run(runs / run_id, row, manifest)
    assert report["historical"] == {"B": 18, "V": 3, "E": 3}
    assert len(report["events"]) == 28
    assert all(e["parent"] == "root" for e in report["events"])
    assert sum(e["replayed"]["B"] for e in report["events"]) == report["replayed"]["B"]
    assert report["hits"]["L1"] > 0
    assert report["real_native_calls"] == 0

def test_evidence_refuses_non_preregistered_run(tmp_path):
    with pytest.raises(ValueError, match="run"):
        with extracted_runs(ARCHIVE, tmp_path, {"not-a-run"}):
            pytest.fail("unregistered trajectory accepted")


def test_all_45_archives_reproduce_checked_in_results(tmp_path):
    verify(ARCHIVE, tmp_path)
    reports = Path(__file__).resolve().parents[1] / "reports"
    for name in ("lexical", "cache", "qfix"):
        path = f"phase2-stage1a-{name}.json"
        assert json.loads((tmp_path / path).read_bytes()) == json.loads((reports / path).read_bytes())

