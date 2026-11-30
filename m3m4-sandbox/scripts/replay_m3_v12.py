"""Replay archived decisions and timing receipts without an online backend."""
import argparse
import json
from collections import Counter
from pathlib import Path
import sys

SANDBOX = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SANDBOX))
from m3_search.keys import MeasurementCacheKey
from m3_search.paired_retest import marginal_positive, paired_summary
from m3_search.program_features import extract_program_features, temporal_proposal_violation
from scripts.replay_v12_selector import replay


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def checked_blocks(folder, receipt, contract):
    rows = [json.loads(s) for s in (folder / "times.jsonl").read_text().splitlines()]
    pairs = {}
    for row in rows:
        if row["phase"] == "warmup":
            continue
        if row["phase"] != "measured" or row["arm"] not in {"baseline", "candidate"}:
            raise ValueError(f"unexpected timing row in {folder}")
        arm = row["arm"]
        expected = contract.paired_baseline if arm == "baseline" else contract.artifact.so_sha256
        group = pairs.setdefault(row["block"], {})
        if row["sha256"] != expected or arm in group:
            raise ValueError(f"invalid identity or duplicate reading in {folder}")
        group[arm] = row["ms"]
    result = [[pairs[b]["baseline"], pairs[b]["candidate"]] for b in sorted(pairs)]
    if result != receipt["paired_blocks"]:
        raise ValueError(f"timing blocks disagree with receipt in {folder}")
    return result


def inspect_run(path):
    checkpoint = load(path / "controller/state.json")
    config = checkpoint["config"]
    features = extract_program_features(load(path / "program.json"))
    minimum = config["min_paired_blocks"]
    triggered, guards, measurements = [], [], 0
    for attempt_file in sorted(path.glob("p[0-9][0-9][0-9]/attempt.json")):
        folder = attempt_file.parent
        attempt = load(attempt_file)
        result = attempt["stages"].get("RESULT", {})
        if temporal_proposal_violation(features, attempt.get("proposal")):
            guards.append({"proposal": folder.name, "observed_status": attempt["status"]})
        if not attempt["ledger_delta"]["E"] or result.get("validation_status") != "VALID":
            continue
        contract_file = load(folder / "measurement-contract.json")
        contract = MeasurementCacheKey.from_dict(contract_file["key"])
        if contract.digest != contract_file["digest"]:
            raise ValueError(f"invalid measurement contract in {folder}")
        blocks = checked_blocks(folder, result, contract)
        measurements += 1
        if marginal_positive(result, minimum):
            center, band = paired_summary(blocks, minimum)
            triggered.append(dict(proposal=folder.name, paired_blocks=blocks, speedup=center,
                                  noise_band=band, archived_status=result["measurement_status"],
                                  archived_ref=result["measurement_ref"], measurement_key=contract.digest,
                                  decision="ELIGIBLE_FOR_ONE_RETEST", repeat_outcome="UNOBSERVED"))
    return dict(graph_kind=features["graph_kind"], stages=features["stage_count"],
                statements=features["statement_count"],
                producer_edges=features["stage_edges"], m4_auto=features["m4_enabled"],
                physical_search_measurements=measurements, tie_breaker=triggered,
                temporal_guard_before_binding=guards,
                guard_by_observed_status=dict(Counter(g["observed_status"] for g in guards)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, nargs="?", default=SANDBOX/"pilot-c9i-multiseed")
    archive = parser.parse_args().archive
    runs = {p.name: inspect_run(p) for p in sorted((archive/"runs/C").iterdir()) if p.is_dir()}
    if not runs:
        raise ValueError("empty C-arm archive")
    selection = replay(archive / "runs/C/gemm-MEDIUM-s23/controller/state.json")
    print(json.dumps(dict(archive=archive.name, executed=dict(B=0,V=0,E=0,LLM=0),
                          runs=runs, selector_counterfactual=selection), indent=2))


if __name__ == "__main__":
    main()
