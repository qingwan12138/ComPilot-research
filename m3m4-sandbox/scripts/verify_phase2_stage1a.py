"""Recreate all three Stage 1A reports from the sealed local archive."""
import argparse
import json
from pathlib import Path
import sys

SANDBOX = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SANDBOX))
from phase2_stage1a.evidence import extracted_runs
from scripts import replay_stage1a_cache, replay_stage1a_lexical, replay_stage1a_qfix


def verify(archive: Path, report_dir: Path) -> None:
    audit = SANDBOX / "phase1-45-20261202/reports/phase2-stage0-rootcause-audit.json"
    with extracted_runs(archive) as (runs, manifest):
        reports = {
            "lexical": replay_stage1a_lexical.replay(runs),
            "cache": replay_stage1a_cache.replay(runs, manifest, audit),
            "qfix": replay_stage1a_qfix.replay(runs / "gemm-MEDIUM-s53-D"),
        }
    report_dir.mkdir(parents=True, exist_ok=True)
    for name, result in reports.items():
        path = report_dir / f"phase2-stage1a-{name}.json"
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=SANDBOX / "phase1-45-20261202/phase1-45runs-evidence.tar")
    parser.add_argument("--reports", type=Path, default=SANDBOX / "reports")
    args = parser.parse_args()
    verify(args.archive, args.reports)
