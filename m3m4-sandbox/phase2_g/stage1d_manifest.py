"""Frozen Stage2A design only; deliberately contains no experiment launcher."""
from hashlib import sha256
import json
from pathlib import Path

ARMS = ("A+", "A+G", "D+G")
WORKLOADS = ("gemm", "3mm")
SEEDS = (11, 23, 37, 53, 71)
ORDER_SALT = "compilot-stage2a-paired-order-v1"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


def make_manifest():
    # Hash ordering is deterministic across Python versions. A randomized block is
    # one workload/seed pair, with all three arms adjacent and independently ordered.
    pairs = sorted(((w, s) for w in WORKLOADS for s in SEEDS),
                   key=lambda cell: digest([ORDER_SALT, "block", *cell]))
    runs = []
    for block, (kernel, seed) in enumerate(pairs, 1):
        arms = sorted(ARMS, key=lambda arm: digest([ORDER_SALT, kernel, seed, arm]))
        for arm in arms:
            runs.append(dict(order=len(runs) + 1, paired_block=block, kernel=kernel,
                             size="MEDIUM", seed=seed, arm=arm, budget_axis="T", budget_limit=30,
                             initial_analysis_requests=0, optimization_http_post_cap=30))
    payload = dict(version="stage2a-v1", order_algorithm="sha256-sorted-paired-blocks-v1",
                   order_salt=ORDER_SALT, runs=runs, total_http_post_cap=900,
                   initial_analysis_requests=0, halt_on_any_gate_failure=True,
                   halt_on_hardware_anomaly=True, required_gate_file="stage1d-gate.json",
                   gate_policy="all ten gates PASS, real mode, identical code/environment provenance",
                   resume_policy="preserve order, per-run POST journal and remaining budget",
                   automatic_start=False)
    return dict(payload, sha256=digest(payload))


def load_manifest(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if raw != make_manifest():
        raise ValueError("frozen Stage2A manifest or digest changed")
    return raw


def freeze_manifest(path):
    path = Path(path)
    if path.exists():
        return load_manifest(path)
    value = make_manifest()
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    return value
