"""Read-only host/model fingerprints and explicitly invoked Stage1D native probes."""
from __future__ import annotations

import csv
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
from statistics import median, pstdev, quantiles
import subprocess
import sys
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

import yaml

from .stage1d_acceptance import Unavailable, _write
from .stage1d_manifest import digest, HARDWARE_CONTRACT, HARDWARE_CONTRACT_CHANGE

TARGET = "x86-64-linux-avx-large_buffers-sse41"
TOKENIZER_FILES = ("tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt")
MODEL_REVISION = "c03e6d358207e414f1eca0bb1891e29f1db0e242"
FROZEN_SOURCES = (
    "P0.5/evaluator/backend.py", "P0.5/evaluator/measure.py", "P0.5/planner/protocol.py",
    "P0.6-final/vg/binding.py", "P0.6-final/vg/coordinates.py", "P0.6-final/vg/native_tree.py",
    "P0.6-final/vg/split_proof.py", "P0.6-final/vg/ownership.py", "P0.6-final/vg/coordinate_witness.cpp.in",
    "reference/src/compilot_utils.py", "observed/halide_trace.cc", "P0.5/verify/verify.py",
    "P0.5/verify/oracle.py", "P0.5/verify/inputs.py", "P0.5/verify/specs.json", "P0.5/verify/bin/time_kernel",
    "working_set_report.csv", "target_profile.yaml", "configs/config.yaml",
    "configs/model_profile.yaml", "compiler_flags_report.md",
)


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def linux():
    if sys.platform != "linux":
        raise Unavailable("physical Stage1D environment probes require Linux")


def hardware():
    linux()
    cpuinfo = Path("/proc/cpuinfo").read_text()
    cpus = sorted(int(path.name[3:]) for path in Path("/sys/devices/system/cpu").glob("cpu[0-9]*"))
    caches, cores = [], {}
    for cpu in cpus:
        root = Path(f"/sys/devices/system/cpu/cpu{cpu}")
        cores[str(cpu)] = [int((root / "topology" / key).read_text())
                           for key in ("physical_package_id", "core_id")]
        for index in sorted((root / "cache").glob("index*")):
            caches.append(dict(cpu=cpu, level=int((index / "level").read_text()),
                               type=(index / "type").read_text().strip(),
                               size=(index / "size").read_text().strip(),
                               line_bytes=int((index / "coherency_line_size").read_text()),
                               shared=(index / "shared_cpu_list").read_text().strip()))
    sizes = [int(row["size"].removesuffix("K")) * 1024 for row in caches if row["level"] == 3]
    if not sizes:
        raise Unavailable("missing actual sysfs L3 cache topology")
    return dict(cpu_models=sorted(set(re.findall(r"^model name\s*:\s*(.+)$", cpuinfo, re.M))),
                arch=platform.machine(), driver_affinity=sorted(os.sched_getaffinity(0)),
                online_cpus=cpus, physical_cores=cores, caches=caches, l3_bytes=max(sizes),
                machine_id=Path("/etc/machine-id").read_text().strip(),
                boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                flags=sorted(set(re.search(r"^flags\s*:\s*(.+)$", cpuinfo, re.M)[1].split())))


def check_hardware(actual, frozen):
    expected = HARDWARE_CONTRACT
    if not actual["cpu_models"] or any("6982P-C" not in model for model in actual["cpu_models"]):
        raise ValueError("actual CPU is not the expected Xeon 6982P-C: " + repr(actual["cpu_models"]))
    if (actual["arch"] != expected["arch"] or actual["driver_affinity"] != expected["control_cpus"]
            or actual["online_cpus"] != list(range(expected["online_vcpus"]))
            or actual["l3_bytes"] != expected["l3_bytes"]):
        raise ValueError(f"actual architecture, {expected['online_vcpus']}-vCPU affinity or visible 504 MiB L3 differs")
    if set(actual["physical_cores"]) != {str(cpu) for cpu in actual["online_cpus"]}:
        raise ValueError("physical-core map does not cover exactly the online CPUs")
    siblings = Counter(tuple(core) for core in actual["physical_cores"].values())
    if len(siblings) != expected["physical_cores"] or set(siblings.values()) != {expected["threads_per_core"]}:
        raise ValueError(f"expected {expected['physical_cores']} physical cores with exactly two SMT threads each")
    cache_sizes = {(1, "Data"): expected["l1d_bytes"], (1, "Instruction"): expected["l1i_bytes"],
                   (2, "Unified"): expected["l2_bytes"], (3, "Unified"): expected["l3_bytes"]}
    if {row["cpu"] for row in actual["caches"]} != set(actual["online_cpus"]):
        raise ValueError("cache topology does not cover exactly the online CPUs")
    for cpu in actual["online_cpus"]:
        rows = [row for row in actual["caches"] if row["cpu"] == cpu]
        observed = {(row["level"], row["type"]): int(row["size"].removesuffix("K")) * 1024 for row in rows}
        if (len(rows) != len(cache_sizes) or observed != cache_sizes
                or any(row["line_bytes"] != expected["cache_line_bytes"] for row in rows)):
            raise ValueError("actual L1D/L1I/L2/L3 cache size or cache line differs")
    execution = {tuple(actual["physical_cores"][str(cpu)]) for cpu in expected["timing_cpus"]}
    controls = {tuple(actual["physical_cores"][str(cpu)]) for cpu in expected["control_cpus"]}
    if len(execution) != 4 or controls != execution:
        raise ValueError("expected four timing physical cores and their control SMT siblings")
    if not {"avx", "sse4_1"} <= set(actual["flags"]):
        raise ValueError("actual CPU cannot execute the frozen AVX/SSE4.1 target")
    differences = {}
    for field, observed in (("cpu_model", actual["cpu_models"]), ("l3_bytes", actual["l3_bytes"])):
        prior = frozen.get(field)
        if prior != observed:
            differences[field] = dict(frozen=prior, actual=observed)
    return dict(actual=actual, frozen_profile_differences=differences,
                hardware_contract_change=deepcopy(HARDWARE_CONTRACT_CHANGE),
                timing_cpus=expected["timing_cpus"][:], primary_cpu=expected["primary_cpu"],
                control_cpus=expected["control_cpus"][:],
                control_cores_are_timing_smt_siblings=True, effective_simd_bytes=32,
                note="Visible L3 is not a claim of exclusive cache ownership.")


def service_metadata(args):
    url = urlsplit(args.base_url)
    if (url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost", "::1")
            or url.port != 17604 or url.username or url.password or url.query or url.fragment
            or url.path.rstrip("/") != "/v1"):
        raise ValueError("CPU model endpoint must be the loopback :17604/v1 tunnel")
    with build_opener(ProxyHandler({})).open(args.base_url.rstrip("/") + "/models", timeout=args.timeout) as stream:
        models = json.load(stream)["data"]
    matches = [row for row in models if row.get("id") == args.model]
    if (len(matches) != 1 or args.model != "p0-qwen" or args.revision != MODEL_REVISION
            or matches[0].get("max_model_len") != args.max_model_len
            or Path(matches[0].get("root", "")).name != args.revision):
        raise ValueError("live /models differs from the frozen name, revision or context window")
    # Creation timestamps and unrelated provider metadata are not environment identities.
    return {key: matches[0][key] for key in ("id", "root", "max_model_len")}


def check_gpu_receipt(path, profile, nonce, service):
    if path is None or not Path(path).is_file():
        raise Unavailable("current GPU weight fingerprint receipt is missing; CPU tokenizer is insufficient")
    receipt = json.loads(Path(path).read_text(encoding="utf-8"))
    payload = {k: v for k, v in receipt.items() if k != "sha256"}
    if receipt.get("sha256") != digest(payload) or receipt.get("schema") != "gpu-model-fingerprint-v1":
        raise ValueError("malformed GPU model fingerprint receipt")
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(receipt["collected_at"])).total_seconds()
    if (not nonce or receipt.get("nonce") != nonce or not 0 <= age <= 86400
            or receipt.get("weights") != profile["weight_sha256"]
            or receipt.get("revision") != profile["revision"]
            or receipt.get("service") != service or "4090" not in receipt.get("gpu", "")
            or not receipt.get("machine_id") or not receipt.get("collector_sha256")):
        raise ValueError("GPU receipt nonce, freshness, live service or actual weights differ")
    return receipt


def collect_gpu_receipt(args):
    """Invoked manually on the inference host; reads weights and GET /models only."""
    linux()
    profile = yaml.safe_load(args.profile.read_text())
    service = service_metadata(args)
    if Path(service["root"]).resolve() != args.weights.resolve():
        raise ValueError("served model root differs from GPU directory being fingerprinted")
    weights = {name: sha(args.weights / name) for name in profile["weight_sha256"]}
    if weights != profile["weight_sha256"]:
        raise ValueError("GPU weights/tokenizer differ from frozen model profile")
    gpu = subprocess.check_output(["nvidia-smi", "--query-gpu=name,uuid", "--format=csv,noheader"], text=True).strip()
    if "4090" not in gpu:
        raise ValueError("expected actual RTX 4090 inference GPU")
    value = dict(schema="gpu-model-fingerprint-v1", nonce=args.receipt_nonce,
                 collected_at=datetime.now(timezone.utc).isoformat(), revision=args.revision,
                 weights=weights, gpu=gpu, service=service, collector_sha256=sha(__file__),
                 machine_id=Path("/etc/machine-id").read_text().strip())
    return dict(value, sha256=digest(value))


def model_identity(args):
    profile = yaml.safe_load((args.snapshot / "configs/model_profile.yaml").read_text())
    tokenizer = {name: sha(args.tokenizer / name) for name in TOKENIZER_FILES}
    if tokenizer != {name: profile["weight_sha256"][name] for name in TOKENIZER_FILES}:
        raise ValueError("CPU tokenizer differs from frozen model revision")
    service = service_metadata(args)
    gpu = check_gpu_receipt(args.gpu_receipt, profile, args.receipt_nonce, service)
    return dict(tokenizer=tokenizer, service=service, gpu_receipt_sha256=gpu["sha256"],
                weight_sha256=gpu["weights"], gpu_machine_id=gpu["machine_id"])


def library_identity(args):
    config = yaml.safe_load((args.snapshot / "configs/config.yaml").read_text())
    libs = {}
    for directory in config["dependencies"]["libs"]:
        for path in sorted(Path(directory).glob("*.so*")):
            if path.is_file():
                libs[str(path.resolve())] = sha(path)
    if not any("halide" in path.lower() for path in libs) or not any("tiramisu" in path.lower() for path in libs):
        raise Unavailable("provisioned Halide/Tiramisu shared libraries missing")
    return libs


def toolchain_identity(snapshot):
    config = yaml.safe_load((snapshot / "configs/config.yaml").read_text())
    compilers = {}
    for name in ("CC", "CXX"):
        command = config["env_vars"][name]
        located = command if Path(command).is_absolute() else shutil.which(command)
        if not located or not Path(located).is_file():
            raise Unavailable(f"configured {name} compiler executable is unavailable")
        path = Path(located).resolve(strict=True)
        compilers[name] = dict(command=command, realpath=str(path), sha256=sha(path))
    return compilers


def frozen_input_identity(args):
    inputs = {name: sha(args.snapshot / name) for name in FROZEN_SOURCES}
    for name in ("native-work/execution_profile.yaml", "stage1/pin.so", "nativepilot.py", "env312/bin/python"):
        inputs["pilot/" + name] = sha(args.pilot / name)
    return inputs


def identity(args):
    repo = Path(__file__).resolve().parents[1]
    files = [path for name in ("phase2_g", "phase2_stage1a", "m3_search", "m4_static")
             for path in sorted((repo / name).glob("*.py"))]
    files += [repo / "stage2a_manifest.frozen.json", repo / "phase2_g/B-double-prime.txt",
              repo / "scripts/accept_phase2_stage1d.py"]
    contract = dict(snapshot=str(args.snapshot.resolve()), pilot=str(args.pilot.resolve()),
                    tokenizer=str(args.tokenizer.resolve()), base_url=args.base_url, model=args.model,
                    revision=args.revision, max_model_len=args.max_model_len,
                    reserved_output_tokens=args.reserved_output_tokens, temperature=args.temperature,
                    top_p=args.top_p, receipt_nonce=args.receipt_nonce,
                    minimum_free_gib=args.minimum_free_gib, noise_policy="5x5warmup10sample-dev.02-iqr.015")
    inputs = frozen_input_identity(args)
    return dict(code_sha256=digest({str(path.relative_to(repo)): sha(path) for path in files}),
                environment_sha256=digest(dict(hardware=hardware(), model=model_identity(args),
                                               libraries=library_identity(args), toolchain=toolchain_identity(args.snapshot),
                                               inputs=inputs)),
                contract_sha256=digest(contract), mode="real")


def flock_check(directory, *, pilot_lock=None):
    linux()
    path = Path(directory) / "flock-probe.lock"
    script = ("import fcntl,os,sys\nprint(os.getpid(),flush=True)\n"
              "with open(sys.argv[1],'rb') as f:\n"
              " try: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)\n"
              " except BlockingIOError: sys.exit(73)\n")
    def probe(name):
        return subprocess.run([sys.executable, "-c", script, str(name)], capture_output=True, text=True, timeout=20)
    if pilot_lock is None:
        import fcntl
        paths = [str(path)]
        with path.open("a+b") as holder:
            fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
            contested = [probe(path)]
            fcntl.flock(holder, fcntl.LOCK_UN)
    else:
        from .native_runner import timing_lock
        paths = ["/var/tmp/compilot-stage1d-timing.lock", str(pilot_lock)]
        with timing_lock(pilot_lock):
            contested = [probe(name) for name in paths]
    released = [probe(name) for name in paths]
    records = []
    for name, blocked, free in zip(paths, contested, released, strict=True):
        if blocked.returncode != 73 or free.returncode != 0:
            raise ValueError("independent-process flock contention/release failed: " + name)
        records.append(dict(holder_pid=os.getpid(), contender_pid=int(blocked.stdout),
                            contending_returncode=blocked.returncode, released_returncode=free.returncode,
                            release_pid=int(free.stdout), path=name))
    return dict(records[0], locks=records,
                implementation="native_runner.timing_lock" if pilot_lock is not None else "fcntl.flock")


def noise_summary(samples, maximum_cv):
    """Diagnostic utility only; acceptance uses the frozen repeat-of-medians below."""
    if len(samples) < 3 or any(not math.isfinite(x) or x <= 0 for x in samples):
        raise ValueError("noise samples are missing, nonpositive or nonfinite")
    cv = pstdev(samples) / median(samples)
    if cv >= maximum_cv:
        raise ValueError("diagnostic noise exceeds its bound")
    return dict(samples_seconds=samples, cv=cv)


def repeat_of_medians(blocks):
    if len(blocks) != 5 or any(len(block) != 10 for block in blocks):
        raise ValueError("Repeat-of-Medians requires 5 x 10 = 50 raw samples")
    raw = [sample for block in blocks for sample in block]
    if any(type(x) not in (int, float) or not math.isfinite(x) or x <= 0 for x in raw):
        raise ValueError("invalid noise samples")
    centers = [median(block) for block in blocks]
    overall = median(centers)
    deviation = max(abs(value - overall) for value in centers) / overall
    q1, _, q3 = quantiles(raw, n=4, method="inclusive")
    iqr = (q3 - q1) / median(raw)
    if deviation >= .02:
        raise ValueError(f"block median noise deviation {deviation} is not strictly <2%")
    if iqr >= .015:
        raise ValueError(f"50-point IQR noise ratio {iqr} is not strictly <1.5%")
    return dict(block_medians=centers, median=overall, maximum_relative_deviation=deviation,
                raw_count=50, raw_iqr_ratio=iqr, raw_samples=blocks, warmups_per_block=5,
                iqr_method="linear inclusive percentile", policy="Repeat-of-Medians-v1.1")


def target_probe(args):
    """Capture actual Module::compile target from a newly built frozen generator."""
    directory = args.out / "environment-target"
    directory.mkdir()
    config = yaml.safe_load((args.snapshot / "configs/config.yaml").read_text())
    includes, libs = config["dependencies"]["includes"], config["dependencies"]["libs"]
    with (args.snapshot / "working_set_report.csv").open() as stream:
        rows = [r for r in csv.DictReader(stream) if (r["kernel"], r["size"]) == ("gemm", "MEDIUM")]
    if len(rows) != 1:
        raise Unavailable("unique frozen gemm generator missing")
    source = args.snapshot / rows[0]["generator"]
    if sha(source) != rows[0]["generator_sha256"]:
        raise ValueError("frozen generator changed")
    for header in source.parent.glob("*.h"):
        shutil.copyfile(header, directory / header.name)
    compiler = config["env_vars"]["CXX"]
    common = ["-std=c++17", *["-I" + p for p in includes], *["-L" + p for p in libs]]
    env = dict(os.environ, LD_LIBRARY_PATH=":".join(libs))
    commands = [
        [compiler, *common, "-shared", "-fPIC", str(args.snapshot / "observed/halide_trace.cc"),
         "-ldl", "-lHalide", "-o", "observer.so"],
        [compiler, *common, "-O3", "-fno-rtti", str(source), "-ltiramisu", "-lHalide", "-lisl", "-o", "generator"],
    ]
    for command in commands:
        subprocess.run(command, cwd=directory, env=env, check=True, capture_output=True, timeout=300)
    executable = directory / "generator"
    linked = subprocess.check_output(["ldd", str(executable)], env=env, text=True)
    libraries = {name: dict(path=path, sha256=sha(path)) for name, path in
                 re.findall(r"^\s*(\S+) => (/\S+)", linked, re.M)}
    if not any("halide" in n.lower() for n in libraries) or not any("tiramisu" in n.lower() for n in libraries):
        raise ValueError("target generator lacks actual Halide/Tiramisu linkage")
    subprocess.run([str(executable)], cwd=directory, env=env, check=True, capture_output=True, timeout=300)
    objects = {path.name: sha(path) for path in directory.glob("*.o")}
    subprocess.run([str(executable)], cwd=directory, env=dict(env, LD_PRELOAD=str(directory / "observer.so")),
                   check=True, capture_output=True, timeout=300)
    targets = {path.name: path.read_text().strip() for path in directory.glob("*.o.target")}
    if not objects or objects != {path.name: sha(path) for path in directory.glob("*.o")}:
        raise ValueError("observed/unobserved target probe objects differ")
    if set(targets) != {name + ".target" for name in objects} or set(targets.values()) != {TARGET}:
        raise ValueError("actual Tiramisu/Halide compiled target differs: " + repr(targets))
    return dict(targets=targets, effective_simd_bytes=32, objects=objects, linked_libraries=libraries,
                generator_sha256=sha(source), observer_source_sha256=sha(args.snapshot / "observed/halide_trace.cc"))


def environment_check(args):
    linux()
    frozen = yaml.safe_load((args.snapshot / "target_profile.yaml").read_text())["target_profile"]
    host = check_hardware(hardware(), frozen)
    profile = yaml.safe_load((args.pilot / "native-work/execution_profile.yaml").read_text())["execution_profile"]
    if profile != dict(primary_cpu=4, cpu_affinity=[4, 2, 6, 0]):
        raise ValueError("frozen pinned execution profile differs")
    free = shutil.disk_usage(args.out).free
    if free < args.minimum_free_gib * 1024 ** 3:
        raise ValueError("insufficient free disk for native evidence")
    from .stage1d_native_checks import noise_check
    result = dict(hardware=host, model=model_identity(args), libraries=library_identity(args),
                  execution_profile=profile, free_bytes=free, minimum_free_gib=args.minimum_free_gib,
                  actual_target=target_probe(args), noise=noise_check(args))
    _write(args.out / "environment-fingerprint.json", result)
    return result
