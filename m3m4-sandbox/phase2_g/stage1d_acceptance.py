"""Fail-closed Stage1D orchestration with executable native/default adapters."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import sys

from .stage1d_manifest import digest, load_manifest

HARD_GATES = (
    "environment_fingerprint", "real_model_post", "native_certification_all_arms",
    "real_bve_all_arms", "scope_conflict_preserves_state", "independent_batch",
    "cache_ledger", "checkpoint_resume", "linux_flock", "finalizer",
)
STAGE_GATES = {
    0: ("environment_fingerprint", "linux_flock"),
    1: ("scope_conflict_preserves_state", "independent_batch", "cache_ledger", "checkpoint_resume"),
    2: ("real_model_post", "native_certification_all_arms", "real_bve_all_arms", "finalizer"),
}


class Unavailable(RuntimeError):
    """Required physical dependency or observation is absent, never a passing check."""


class AcceptanceBusy(RuntimeError):
    """Another acceptance process owns the output; it must not be overwritten."""


@contextmanager
def exclusive_acceptance(directory):
    if sys.platform != "linux":
        raise Unavailable("real acceptance requires the provisioned Linux worker")
    import fcntl
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "acceptance.lock").open("a+b") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise AcceptanceBusy("another acceptance process holds this output lock") from error
        yield


def checked(evidence, status="PASS"):
    if status not in ("PASS", "FAIL", "UNKNOWN") or not isinstance(evidence, dict) or not evidence:
        raise ValueError("require a nonempty evidence object and explicit status")
    return dict(status=status, evidence=evidence, evidence_sha256=digest(evidence))


def observe(callback):
    try:
        return checked(callback())
    except (Unavailable, FileNotFoundError, ImportError) as error:
        return checked(dict(error=str(error), error_type=type(error).__name__), "UNKNOWN")
    except Exception as error:
        return checked(dict(error=str(error), error_type=type(error).__name__), "FAIL")


def valid_gate(gate):
    try:
        return (set(gate) == {"status", "evidence", "evidence_sha256"}
                and gate["status"] in ("PASS", "FAIL", "UNKNOWN")
                and isinstance(gate["evidence"], dict) and bool(gate["evidence"])
                and gate["evidence_sha256"] == digest(gate["evidence"]))
    except (TypeError, KeyError, ValueError):
        return False


def exit_code(result):
    gates = result.get("gates", {}) if isinstance(result, dict) else None
    return 0 if (isinstance(gates, dict) and set(gates) == set(HARD_GATES) and all(
        valid_gate(gates[key]) and gates[key]["status"] == "PASS" for key in HARD_GATES)) else 1


def _write(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def _segments(directory, provenance):
    merged = {}
    for stage, expected in STAGE_GATES.items():
        path = directory / f"stage1d-{stage}.json"
        if not path.exists():
            continue
        row = json.loads(path.read_text(encoding="utf-8"))
        payload = {key: value for key, value in row.items() if key != "sha256"}
        if row.get("sha256") != digest(payload):
            raise ValueError(f"segment digest differs: {path}")
        if row.get("provenance") != provenance:
            raise ValueError(f"segment code/environment provenance differs: {path}")
        if row.get("artifacts") != _artifact_inventory(directory, stage):
            raise ValueError(f"physical stage evidence artifact missing, added or changed: {path}")
        gates = row.get("gates", {})
        if (row.get("stage") != stage or set(gates) != set(expected)
                or not all(valid_gate(gate) for gate in gates.values())):
            raise ValueError(f"missing or malformed stage evidence: {path}")
        merged.update(gates)
    return merged


def _artifact_inventory(directory, stage):
    names = {0: ("environment-target", "environment-fingerprint.json", "noise"),
             1: ("fixed",), 2: ("smoke", "smoke-runs.json")}[stage]
    files = []
    for name in names:
        path = directory / name
        files.extend(path.rglob("*") if path.is_dir() else [path])
    inventory = {}
    for path in sorted(files):
        if path.is_file():
            if not path.resolve().is_relative_to(directory.resolve()):
                raise ValueError("stage artifact escapes its output directory")
            with path.open("rb") as stream:
                inventory[str(path.relative_to(directory))] = hashlib.file_digest(stream, "sha256").hexdigest()
    return inventory


def accept(directory, stage, adapter):
    """Run only the requested stage, or all in order. Never launches Stage2A.

    The adapter is an internal injection seam for offline tests. The CLI exposes
    only RealAdapter, and mock provenance can never authorize real experiments.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    provenance = adapter.identity()
    if (set(provenance) != {"code_sha256", "environment_sha256", "contract_sha256", "mode"}
            or provenance["mode"] not in ("real", "mock")):
        raise ValueError("invalid acceptance provenance")
    gates = _segments(directory, provenance)
    requested = (0, 1, 2) if stage == "all" else (() if stage == "merge" else (int(stage),))
    for number in requested:
        prerequisites = [key for earlier in range(number) for key in STAGE_GATES[earlier]]
        if any(gates.get(key, {}).get("status") != "PASS" for key in prerequisites):
            break
        if (directory / f"stage1d-{number}.json").exists():
            # Native retries must use a fresh output: no hidden budget resets.
            if not all(gates[key]["status"] == "PASS" for key in STAGE_GATES[number]):
                break
            continue
        current = adapter.run_stage(number)
        if set(current) != set(STAGE_GATES[number]) or not all(valid_gate(g) for g in current.values()):
            raise ValueError("adapter returned missing or malformed evidence")
        if adapter.identity() != provenance:
            raise ValueError("code/environment provenance changed during a stage")
        payload = dict(schema=1, stage=number, provenance=provenance, gates=current,
                       artifacts=_artifact_inventory(directory, number))
        _write(directory / f"stage1d-{number}.json", dict(payload, sha256=digest(payload)))
        gates.update(current)
        if any(g["status"] != "PASS" for g in current.values()):
            break
    for key in HARD_GATES:
        gates.setdefault(key, checked(dict(reason="stage not executed or prerequisite not PASS"), "UNKNOWN"))
    result = dict(schema=1, provenance=provenance, gates=gates, stage2a_started=False,
                  stage2a_manifest="stage2a_manifest.frozen.json")
    result["status"] = "PASS" if exit_code(result) == 0 else "FAIL"
    result["eligible_for_stage2a"] = result["status"] == "PASS" and provenance["mode"] == "real"
    _write(directory / "stage1d-gate.json", result)
    return result


class RealAdapter:
    def __init__(self, args):
        self.args = args

    def identity(self):
        from .stage1d_environment import identity
        return identity(self.args)

    def run_stage(self, stage):
        if stage == 0:
            from .stage1d_environment import environment_check, flock_check
            def native_lock():
                from .stage1d_native_checks import bootstrap_protocol
                bootstrap_protocol(self.args.snapshot)
                return flock_check(self.args.out, pilot_lock=self.args.pilot / "timing.lock")
            return dict(environment_fingerprint=observe(lambda: environment_check(self.args)),
                        linux_flock=observe(native_lock))
        from .stage1d_native_checks import deterministic_checks, smoke_checks
        return deterministic_checks(self.args) if stage == 1 else smoke_checks(self.args)


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stage", choices=("0", "1", "2", "all", "merge"), required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--snapshot", type=Path, required=True)
    p.add_argument("--pilot", type=Path, required=True)
    p.add_argument("--tokenizer", type=Path, required=True)
    p.add_argument("--base-url", default="http://127.0.0.1:17604/v1")
    p.add_argument("--model", default="p0-qwen")
    p.add_argument("--revision", default="c03e6d358207e414f1eca0bb1891e29f1db0e242")
    p.add_argument("--max-model-len", type=int, default=8192)
    p.add_argument("--reserved-output-tokens", type=int, default=512)
    p.add_argument("--temperature", type=float, default=1.)
    p.add_argument("--top-p", type=float, default=1.)
    p.add_argument("--timeout", type=float, default=120.)
    p.add_argument("--minimum-free-gib", type=float, default=20.)
    p.add_argument("--gpu-receipt", type=Path, help="current inference-host weight fingerprint receipt")
    p.add_argument("--receipt-nonce", default="", help="unique nonce shared with the current GPU collector")
    return p


def _failed_result(directory, error):
    result = dict(schema=1, status="FAIL", stage2a_started=False, eligible_for_stage2a=False,
                  error=str(error), gates={key: checked(dict(reason=str(error)), "UNKNOWN") for key in HARD_GATES})
    directory.mkdir(parents=True, exist_ok=True)
    _write(directory / "stage1d-gate.json", result)
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    repo = Path(__file__).resolve().parents[1]
    args.out = args.out.resolve()
    protected = [args.snapshot.resolve(), args.pilot.resolve(), args.tokenizer.resolve(),
                 *[repo / name for name in ("phase2_g", "phase2_stage1a", "m3_search", "m4_static",
                                            "tests", "scripts", "docs", "reports", "phase1-45-20261202")]]
    if args.out == repo or any(args.out.is_relative_to(path) for path in protected):
        raise ValueError("acceptance output overlaps frozen/source inputs")
    load_manifest(repo / "stage2a_manifest.frozen.json")
    try:
        with exclusive_acceptance(args.out):
            try:
                result = accept(args.out, args.stage, RealAdapter(args))
            except Exception as error:
                result = _failed_result(args.out, error)
    except AcceptanceBusy as error:
        print(json.dumps(dict(status="FAIL", error=str(error), stage2a_started=False)))
        return 1
    except Exception as error:
        result = _failed_result(args.out, error)
    print(json.dumps(dict(status=result["status"], gate_file=str(args.out / "stage1d-gate.json"),
                          eligible_for_stage2a=result["eligible_for_stage2a"], stage2a_started=False)))
    return exit_code(result)


if __name__ == "__main__":
    sys.exit(main())
