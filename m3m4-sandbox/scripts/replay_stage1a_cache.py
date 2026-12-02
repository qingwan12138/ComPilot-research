"""Sequential offline replay of the three production cache layers on the 30 D/E runs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

SANDBOX = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SANDBOX))
from m3_search.keys import MeasurementCacheKey
from phase2_stage1a.cache import Build, BuildFailure, RunCache, Scope
from phase2_stage1a.evidence import extracted_runs


def read(path):
    return json.loads(path.read_bytes())


def product(run, folder):
    record = read(folder / "measurement-contract.json")
    key = MeasurementCacheKey.from_dict(record["key"])
    if key.digest != record["digest"] or key.execution_contract_fingerprint != record["execution_contract_fingerprint"]:
        raise ValueError(f"{folder}: measurement contract mismatch")
    return Build(run / "native-artifacts" / key.artifact.so_sha256, key)


def verification(raw, ref):
    return {"validation_status": raw["status"], "validation_ref": ref,
            "library_sha256": raw["library_sha256"], "deterministic": raw.get("deterministic")}


def replay_run(run, registered, manifest):
    with (run / "controller/history.jsonl").open(encoding="utf8") as journal:
        root = json.loads(next(journal))["snapshot"]["tree"]["nodes"]["root"]
    base = product(run, run / "unscheduled")
    scope = Scope(run.name, registered["seed"], registered["kernel"], manifest["machine_id"],
                  base.key.execution_contract_fingerprint)
    cache = RunCache(scope)
    if base.key.digest != root["measurement_key"]:
        raise ValueError("Root key does not match initial snapshot")
    val = verification(read(run / "unscheduled/candidate.json")["verification"], root["validation_ref"])
    base_measure = {field: root[field] for field in ("measurement_status","noise_flagged","paired_blocks","measurement_ref")}
    cache.seed("unscheduled", base, val, base_measure)
    totals, original, hits = Counter(), Counter(), Counter()
    events = []
    for folder in sorted(run.glob("p[0-9][0-9][0-9]")):
        attempt = read(folder / "attempt.json")
        stages, delta = attempt["stages"], attempt["ledger_delta"]
        old = {k: delta[k] for k in "BVE"}
        original.update(old)
        row = dict(step=folder.name, parent=attempt["parent_id"], status=attempt["status"],
                   proposal=attempt["proposal"], historical=old)
        costs = dict.fromkeys("BVE", 0)
        sources = dict.fromkeys(("L1","L2","L3"))
        if "BIND" in stages:
            def build():
                if not old["B"]:
                    return BuildFailure(attempt["status"], False)
                obj = product(run, folder)
                if (stages["COMPILE"]["measurement_key"] != obj.key.digest
                        or read(folder / "adapter.json")["object"] != obj.key.artifact.so_sha256):
                    raise ValueError(f"{folder}: compile receipt disagrees with ELF/key")
                return obj

            def verify(obj):
                if not old["V"]:
                    raise ValueError(f"{folder}: no observed verification for requested callback")
                raw = read(folder / "validation.json")
                if raw["library_sha256"] != obj.key.artifact.so_sha256:
                    raise ValueError(f"{folder}: validation attached to wrong artifact")
                return verification(raw, stages["RESULT"]["validation_ref"])

            def measure(obj, validation):
                if not old["E"] or not (folder / "times.jsonl").is_file():
                    raise ValueError(f"{folder}: no observed physical measurement")
                result = stages["RESULT"]
                return {field: result[field] for field in ("measurement_status","noise_flagged","paired_blocks","measurement_ref")}

            result = cache.attempt(folder.name, row["parent"], attempt["proposal"], build, verify, measure)
            costs = result.ledger_delta
            sources = result.cache_source
            if result.parent != row["parent"]:
                raise ValueError(f"{folder}: incorrect parent")
            if result.build:
                row["elf"] = result.build.key.artifact.so_sha256
                row["measurement_key"] = result.build.key.digest
            row["replay_status"] = result.status
            row["measurement_status"] = result.measurement_status
            row["noisy_sources"] = list(result.noisy_sources)
        elif any(old.values()):
            raise ValueError(f"{folder}: search cost without binding")
        row.update(replayed=costs, cache_source=sources)
        totals.update(costs)
        hits.update(layer for layer, source in sources.items() if source is not None)
        events.append(row)
    if any(original[k]!=registered["metrics"][k] for k in "BVE"):
        raise ValueError(f"{run}: historical counters disagree with manifest")
    return dict(run=run.name, historical=dict(original), replayed=dict(totals),
                saved={k:original[k]-totals[k] for k in "BVE"}, hits=dict(hits), events=events,
                real_native_calls=0)


def replay(runs, manifest, stage0):
    rows = [replay_run(runs / r["id"], r, manifest) for r in manifest["runs"] if r["arm"] in ("D","E")]
    if len(rows) != 30:
        raise ValueError("Expected the full 30-run D/E matrix")
    def total(field):
        value = Counter()
        for row in rows:
            value.update(row[field])
        return dict(value)
    saved = total("saved")
    reference = read(stage0)["cache"]["totals"]
    stage0_saved = {k:reference[field] for k,field in zip("BVE",("saveB","saveV","saveE_retry"))}
    return dict(method="Fixed proposal order, original parent. Callbacks read sealed receipts, never run native work.",
                historical=total("historical"),replayed=total("replayed"),saved=saved,hits=total("hits"),
                stage0_estimate=stage0_saved, difference={k:saved[k]-stage0_saved[k] for k in "BVE"},runs=rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--archive", type=Path, default=SANDBOX/"phase1-45-20261202/phase1-45runs-evidence.tar")
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--stage0", type=Path, default=SANDBOX/"phase1-45-20261202/reports/phase2-stage0-rootcause-audit.json")
    args=ap.parse_args()
    with extracted_runs(args.archive) as (runs, manifest):
        report=replay(runs, manifest, args.stage0)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")

