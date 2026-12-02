"""Frozen Stage2A design only; deliberately contains no experiment launcher."""
from hashlib import sha256
from copy import deepcopy
import json
from pathlib import Path
from .messages import REQUEST_PROTOCOL

ARMS = ("A+", "A+G", "D+G")
WORKLOADS = ("gemm", "3mm")
SEEDS = (11, 23, 37, 53, 71)
ORDER_SALT = "compilot-stage2a-paired-order-v1"
HARDWARE_CONTRACT = dict(
    instance_type="ecs.c9i.2xlarge", approved_instance_id="i-bp1bcmvhtl3o3o39rrao",
    cpu_model="Xeon 6982P-C", arch="x86_64", online_vcpus=8, physical_cores=4,
    threads_per_core=2, nominal_memory_gib=16, cache_line_bytes=64,
    l1d_bytes=48 * 1024, l1i_bytes=64 * 1024, l2_bytes=2 * 1024 ** 2,
    l3_bytes=504 * 1024 ** 2, primary_cpu=4, timing_cpus=[4, 2, 6, 0],
    control_cpus=[1, 3, 5, 7])
HARDWARE_CONTRACT_CHANGE = dict(
    authorized_date="2026-12-02", based_on_commit="e906b09c70fbf53e6ea2f8722970f00d5bb05e94",
    previous_manifest_sha256="a212254251d8a072a9b243ac5e2b4850ea23f86a4401272e9f6b18f4324513de",
    previous_online_vcpus=16, current_online_vcpus=8,
    previous_physical_cores=8, current_physical_cores=4,
    timing_and_control_cpus_changed=False,
    reason="User selected replacement c9i.2xlarge at 8.136.215.49 after the prior host failed noise; all run order, budgets and noise limits retained.")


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
    payload = dict(version="stage2a-v6-g-feedback", order_algorithm="sha256-sorted-paired-blocks-v1",
                   request_protocol=deepcopy(REQUEST_PROTOCOL),
                   expected_hardware=deepcopy(HARDWARE_CONTRACT),
                   hardware_contract_change=deepcopy(HARDWARE_CONTRACT_CHANGE),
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
