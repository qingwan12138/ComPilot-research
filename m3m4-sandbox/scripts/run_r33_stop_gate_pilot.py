"""Run the seed-501 StopGate triplets using the sealed same-host comparison adapter."""
import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS.parent))
from r33.stop_gate import StopGate

ADAPTER_SHA = "9f59b65949ba975b3f035946294b751c04270bc1ae05237779f2f238c667b37d"
R2 = "ComPilot-R2"
C = "R3.2-ArmC"
GATE = "R3.3-StopGate"
SEED = 501
ORDERS = ((R2, C, GATE), (C, GATE, R2), (GATE, R2, C), (R2, GATE, C))
LABEL = {R2: "R2A", C: "R32C", GATE: "R33G"}


def triplets(operators):
    return [
        dict(index=3 * pair + offset + 1, pair=pair + 1, operator=op, seed=SEED,
             size="MEDIUM", arm=arm, max_http_requests=15, max_candidate_attempts=30,
             run_id=f"{3 * pair + offset + 1:02d}-{op}-MEDIUM-s{SEED}-{LABEL[arm]}")
        for pair, (op, order) in enumerate(zip(operators, ORDERS, strict=True))
        for offset, arm in enumerate(order)
    ]


def load_adapter(path, out):
    if hashlib.sha256(path.read_bytes()).hexdigest() != ADAPTER_SHA:
        raise ValueError("same-host adapter differs from its successfully executed version")
    spec = importlib.util.spec_from_file_location("prior_same_host_adapter", path)
    base = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    base.SESSION, base.CHECK, base.REPORT, base.DEPLOY = out, out / "check", out / "results", out / "deployment"
    return base


def environment_check(base, config, info):
    from phase2_g import stage1d_environment as env
    from phase2_g.runner import _exclusive_native_run

    base.CHECK.mkdir()
    args, model = base.model_args(base.CHECK)
    base.write_new(base.CHECK / "matrix.json", info)
    with _exclusive_native_run(base.CHECK):
        admission = base.admit(args)
        flock = env.flock_check(base.CHECK, pilot_lock=base.PILOT / "timing.lock")
        environment = env.environment_check(args)
        base.require(environment["actual_target"]["targets"] == base.read_json(args.reference_environment)["actual_target"]["targets"],
                     "frozen emitted Target differs from native reference")
        base.require(environment["model"]["weight_sha256"] == model["fingerprints"], "frozen GPU weights differ")
        checked = {}
        for op in base.OPERATORS:
            observations = {}
            for arm in (R2, C):
                run = next(r for r in info["matrix"] if r["operator"] == op and r["arm"] == arm)
                folder = base.CHECK / run["run_id"]
                with base.runtime_for(run, folder, model) as runtime:
                    observations[arm] = base.baseline_identity(runtime, folder)
            base.compare_baselines(observations[R2], observations[C])
            checked[op] = observations
            print("CHECK", op, observations[R2]["elf_sha256"], flush=True)
    base.write_new(base.CHECK / "check.json", dict(status="PASS", admission=admission, flock=flock,
        environment=environment, baseline_checks=checked, model_posts=0, **info))


def install_r3_routing(base):
    frozen_run_r3 = base.run_r3
    frozen_make_session = base.pilot.make_session

    def routed_run(config, run, folder, runtime, post, timing):
        spec = next(r for r in config["runs"] if r["operator"] == run["operator"]
                    and r["seed"] == run["seed"] and r["arm"] == "C")
        routed = dict(run, index=spec["index"])
        gates = []

        def make_session(*args, **kwargs):
            session = frozen_make_session(*args, **kwargs)
            gates.append(StopGate(session))
            return session

        if run["arm"] == GATE:
            with patch.object(base.pilot, "make_session", make_session):
                result, final_path = frozen_run_r3(config, routed, folder, runtime, post, timing)
            base.require(len(gates) == 1, "expected one StopGate instance")
        else:
            result, final_path = frozen_run_r3(config, routed, folder, runtime, post, timing)
        result.update(stop_gate_rejections=gates[0].rejections if gates else 0,
                      stop_gate_probes=gates[0].probe_count if gates else 0)
        return result, final_path

    base.run_r3 = routed_run


def execute(base, config, info):
    from phase2_g import stage1d_environment as env
    from phase2_g.runner import _exclusive_native_run
    from r3.session import Journal
    from r3.tokenizer import load

    accepted = base.read_json(base.CHECK / "check.json")
    args, model = base.model_args(base.REPORT)
    base.require(accepted["status"] == "PASS" and all(accepted.get(k) == v for k, v in info.items()),
                 "missing --check PASS for this pilot")
    base.require(accepted["admission"] == base.admit(args)
                 and env.model_identity(args) == accepted["environment"]["model"], "hardware or live model changed")
    tokenizer, token_info = load(base.TOKENIZER)
    base.require(tokenizer is not None, "frozen CPU tokenizer validation failed")
    install_r3_routing(base)
    base.REPORT.mkdir()
    journal = Journal(base.REPORT / "experiment.jsonl")
    current, completed = [], []
    http = candidates = verified_triplets = 0
    with _exclusive_native_run(base.REPORT):
        started = time.monotonic()
        journal(dict(status="EXPERIMENT_STARTED", boot_id=base.BOOT, tokenizer=token_info,
                     check_sha256=base.sha256(base.CHECK / "check.json"), **info))
        try:
            for run in info["matrix"]:
                journal(dict(status="RUN_STARTED", run=run))
                try:
                    base.require(base.boot_id() == base.BOOT, "CPU boot ID changed during pilot")
                    peer = current[0]["result"]["baseline"] if current else None
                    result = base.perform(config, run, accepted["baseline_checks"], peer, tokenizer, model)
                    if run["arm"] == R2:
                        result.update(stop_gate_rejections=0, stop_gate_probes=0)
                    http += result["http"]
                    candidates += result["candidates"]
                    base.require(http <= 180 and candidates <= 360, "pilot aggregate budget exceeded")
                    row = dict(run=run, result=result)
                    current.append(row)
                    if len(current) == 3:
                        digests = {base.sha256(Path(r["result"]["baseline"]["path"])) for r in current}
                        claimed = {r["result"]["baseline"]["elf_sha256"] for r in current}
                        base.require(len(digests) == 1 and digests == claimed, "triplet does not share byte-identical ELF")
                        journal(dict(status="TRIAD_ELF_VERIFIED", pair=run["pair"], operator=run["operator"], seed=SEED,
                                     elf_sha256=next(iter(digests)), runs=[r["run"]["run_id"] for r in current]))
                        current.clear()
                        verified_triplets += 1
                    tag = "RUN_COMPLETE" if result["status"] == "PASS" else "RUN_UNCONFIRMED"
                    journal(dict(status=tag, **row))
                    completed.append(row)
                    print(tag, run["run_id"], result["analysis_speedup"], result["stop_gate_rejections"], flush=True)
                except BaseException as exc:
                    journal(dict(status="BATCH_ABORTED", run=run, completed=len(completed), error=repr(exc)))
                    raise
            base.require(len(completed) == 12 and verified_triplets == 4 and not current, "incomplete triplet matrix")
            gate = dict(status="PASS", completed_runs=len(completed), triplets=verified_triplets, http=http,
                        candidates=candidates, unconfirmed=sum(r["result"]["status"]=="UNCONFIRMED" for r in completed))
            journal(dict(status="BATCH_COMPLETE", gate=gate))
        except BaseException as exc:
            gate = dict(status="FAIL", completed_runs=len(completed), triplets=verified_triplets,
                        http=http, candidates=candidates, error=repr(exc))
            raise
        finally:
            gate["experiment_wall_seconds"] = time.monotonic() - started
            base.write_new(base.REPORT / "gate.json", gate)
            journal(dict(status="EXPERIMENT_FINISHED", gate=gate))
    base.frozen_head()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--execute", action="store_true")
    parser.add_argument("--base-adapter", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--implementation-commit", required=True)
    args = parser.parse_args()
    base = load_adapter(args.base_adapter.resolve(strict=True), args.out.resolve())
    base.frozen_head()
    base.require(os.sched_getaffinity(0) == {1, 3, 5, 7}, "launch on frozen control cpuset")
    from scripts.stage2b1_native_recovery import bootstrap
    bootstrap(base.SNAPSHOT)
    config = base.pilot.parse_config([])
    _, model = base.model_args(base.REPORT)
    info = base.provenance(config, model)
    info.update(implementation_commit=args.implementation_commit, matrix=triplets(base.OPERATORS),
                stop_gate=dict(http_below=8, candidates_below=10, max_rejections=2,
                               max_probes_per_stop=3, every_probe_is_charged=True))
    info["source_sha256"] = {
        "run_r33_stop_gate_pilot.py": base.sha256(Path(__file__)),
        "stop_gate.py": base.sha256(SCRIPTS.parent / "r33/stop_gate.py"),
        "base_adapter": ADAPTER_SHA,
    }
    if args.check:
        environment_check(base, config, info)
    else:
        execute(base, config, info)


if __name__ == "__main__":
    main()
