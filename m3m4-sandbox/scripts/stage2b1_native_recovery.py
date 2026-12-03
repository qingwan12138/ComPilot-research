"""Two fixed 3mm-MEDIUM recovery cases; default is entirely offline dry-run.

Read-only refers to frozen inputs/framework/archive. Explicit --execute-native
may compile, verify and time ONLY fixed controls in a fresh external workspace.
No controller search, model transport, LARGE, resume, retry or auto cloud login.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import csv
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[2]
SANDBOX = REPO / "m3m4-sandbox"
REPLAY = SANDBOX / "reports/stage2a-g2-119-replay.json"
REPLAY_SHA = "62ba4d71819aa25ed71ef5ca605112180e560bd75044fb50f0c933058673c416"
BASELINE = "31703537797ec12fbac4688db11498a6155791d7"
NAME = "stage2b1-native-recovery"
CONTROL_ROLES = ("baseline", "parent", "original_winner", "matched_aplus_winner", "recovered")
CASES = (
    dict(id="12-3mm-MEDIUM-s11-A+G:r17", seed=11, parent="r16", serial=6,
         state_id="state-4b03caecbbbb2cd9a2e464a2d7773f2cf3d86ab6ee51754b4c6948d2f2ddd8a7"),
    dict(id="18-3mm-MEDIUM-s23-D+G:r5", seed=23, parent="r3", serial=2,
         state_id="state-abe36802f83510641707e48c868f866bdef6a48448e79354f685cb0c4849ac2e"),
)


def require(test, reason):
    if not test:
        raise ValueError(reason)


def read(path):
    return json.loads(Path(path).read_bytes())


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
        separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def frozen_sha_matches(raw, expected):
    # Frozen Git blobs may themselves contain CRLF; do not normalize those blobs.
    return expected in {hashlib.sha256(raw).hexdigest(),
                        hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()}


def write(path, value):
    path = Path(path)
    if not path.parent.is_dir():
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8")


def bootstrap(snapshot):
    """Bind only the pinned Python planner before importing any Phase 2 modules."""
    sys.path.insert(0, str(SANDBOX))
    os.environ["PHASE2_FROZEN_ROOT"] = str(snapshot)
    path = snapshot / "P0.5/planner/protocol.py"
    require(sha(path) == "8fa5aeb0bd7c292b998cd287cbd94ae5c64fdc6bec82d66ae256f5ef1f04fa58", "planner fingerprint mismatch")
    if "protocol" in sys.modules:
        require(Path(sys.modules["protocol"].__file__).resolve() == path.resolve(), "another protocol module is loaded")
    else:
        spec = importlib.util.spec_from_file_location("protocol", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules["protocol"] = module
        spec.loader.exec_module(module)


def archived_elf(root, run, checksum):
    require(bool(re.fullmatch("[0-9a-f]{64}", checksum)), "invalid archived ELF digest")
    relative = f"runs/{run}/native/run/native-artifacts/{checksum}"
    path = root / relative
    require(path.is_file() and sha(path) == checksum, "archived ELF missing or changed: " + relative)
    with path.open("rb") as stream:
        require(stream.read(4) == b"\x7fELF", "archived artifact is not ELF")
    return relative


def winner_control(root, run, role):
    folder = root / "runs" / run
    summary = read(folder / "run-summary.json")
    selection = read(folder / "native/run/finalization/selection.json")
    result = read(folder / "native/run/finalization/result.json")
    require(result["status"] == "PASS" and summary["finalization"] == result, "archived Finalizer not PASS/consistent")
    require(all(result[k] == v for k, v in selection.items()), "archived selection differs from final result")
    checkpoint = read(folder / "controller/state.json")
    state = checkpoint["states"][checkpoint["incumbent"]]
    require(summary["incumbent"] == checkpoint["incumbent"] and state["prefix"] == selection["selected_schedule"], "winner selection mismatch")
    from phase2_g.state import State
    parsed = State.from_dict(state)
    require(parsed.receipt["canonical"] == selection["selected_canonical"], "winner canonical mismatch")
    return dict(role=role, source_run=run, node=checkpoint["incumbent"], schedule=state["prefix"],
        historical_state=state, historical_elf_sha256=selection["selected_sha256"],
        historical_elf_ref=archived_elf(root, run, selection["selected_sha256"]),
        historical_finalizer_ref=f"runs/{run}/native/run/finalization/result.json",
        historical_finalizer_sha256=sha(folder / "native/run/finalization/result.json"),
        historical_final_confirmed_speedup=result["final_confirmed_speedup"],
        native_status="UNKNOWN", final_confirmed_speedup="UNKNOWN")


def prepare_plan(root, replay):
    """Recover the exact sealed pre-round snapshot; never infer a parent from final active."""
    from phase2_g.state import State
    from phase2_g.transition import native_submission, _resolve_external
    root = Path(root)
    result = dict(schema="stage2b1-native-recovery-v1", frozen_audit_baseline=BASELINE,
        mode="dry-run", status="DRY_RUN_PASS", native_executed=False, http_requests=0,
        native_results="UNKNOWN", cases=[], protocol=dict(kernel="3mm", size="MEDIUM",
            seeds=[11, 23], control_order=list(CONTROL_ROLES), timing_cpus=[4, 2, 6, 0],
            driver_cpus=[1, 3, 5, 7], independent_validation_seed_offset=47000,
            finalizer="unchanged phase2_g.finalizer.Finalizer", same_binary_controls="retain all five roles",
            pairing="sequential fixed roles; each uses frozen balanced baseline/candidate paired blocks",
            preliminary_measurement="frozen search-tier 3 blocks, solely to populate Finalizer input; no selection",
            confirmation_tiers=dict(short=[11, 24, 40], middle=[7, 11], slow=[5, 7]),
            native_retry=False, automatic_resume=False, llm=False, large=False))
    for fixed in CASES:
        row = next(r for r in replay["proposals"] if r["id"] == fixed["id"])
        run, round_id = fixed["id"].split(":")
        number = int(round_id[1:])
        require(row["run"] == run and row["round"] == number and row["seed"] == fixed["seed"], "proposal identity mismatch")
        require(row["batch_preconditions"]["status"] == "PASS" and row["three_stage"]["schedule_shape"] == "exactly_three_l0_parallelize", "not an approved pure three-stage proposal")
        expected = dict(base_state_id=f"S{fixed['serial']}", state_version=fixed["serial"],
                        deltas=[f"comp04.Parallelize(@S{fixed['serial']}.comp04.i_1)"])
        require(row["mapped_submission"] == expected, "mapped submission differs from approved delta")
        source = root / row["source"]["path"]
        require(sha(source) == row["source"]["sha256"], "source checkpoint changed")
        ctl = read(source)
        event = ctl["history"][number-1]
        snapshot = None
        with (root / row["source"]["journal"]).open(encoding="utf8") as stream:
            for line_no, line in enumerate(stream, 1):
                envelope = json.loads(line)
                require(digest(envelope["snapshot"]) == envelope["sha256"], "snapshot seal mismatch")
                if line_no == row["source"]["before_line"]:
                    snapshot = envelope["snapshot"]
                    break
        require(snapshot is not None and snapshot["history"] == ctl["history"][:number-1], "wrong pre-round history")
        require(event["parent_id"] == fixed["parent"] and event["parent_state_id"] == fixed["state_id"], "wrong exact parent")
        parent = State.from_dict(snapshot["states"][fixed["parent"]])
        initial = State.from_dict(snapshot["states"][snapshot["root"]])
        require(parent.state_id == fixed["state_id"] and parent.to_dict() == ctl["states"][fixed["parent"]], "historical parent identity differs")
        require(snapshot["state_serials"][parent.state_id] == fixed["serial"] and
                snapshot["serial_states"][str(fixed["serial"])] == parent.state_id, "historical allocator mismatch")
        require(all(event["request"][k] == v for k, v in parent.prompt_contract(fixed["serial"]).items()), "historical prompt contract mismatch")
        require(event["response"] == row["original_response"] and event["request"] == row["original_request"], "original exchange differs")
        for field in ("raw_request", "raw_response"):
            require(digest(event["transport_receipts"][0][field]) == row[field + "_sha256"], "raw exchange hash mismatch")
        actions = _resolve_external(parent, native_submission(parent, fixed["serial"], expected))
        full = [*parent.prefix, *(a.render(f) for a, f in actions)]
        require(full == row["full_schedule"] and len(full) == 3 and
                all(re.fullmatch(r"comp[0-9]+\.Parallelize\(L0\)", a) for a in full), "full candidate not exactly three L0 actions")
        matching = sorted((root / "runs").glob(f"*-3mm-MEDIUM-s{fixed['seed']}-A+"))
        require(len(matching) == 1, "matched A+ run is missing/ambiguous")
        original = winner_control(root, run, "original_winner")
        aplus = winner_control(root, matching[0].name, "matched_aplus_winner")
        require(read(matching[0] / "run-config.json")["config"]["seed"] == fixed["seed"], "A+ seed mismatch")
        native_info = read(root / "runs" / run / "native/run/stage1d-native.json")
        baseline_hash = native_info["baseline_sha256"]
        parent_events = [e for e in snapshot["history"] if e.get("child_id") == fixed["parent"]]
        require(len(parent_events) == 1 and parent_events[0]["child_state_id"] == parent.state_id,
                "parent creation receipt is missing/ambiguous")
        parent_validation = parent_events[0]["validation"]
        require(parent_validation["validation_status"] == "VALID" and
                parent_validation["so_sha256"] == parent_validation["library_sha256"], "parent ELF receipt mismatch")
        controls = [
            dict(role="baseline", source_run=run, node="root", schedule=[], historical_state=initial.to_dict(),
                 historical_elf_sha256=baseline_hash, historical_elf_ref=archived_elf(root, run, baseline_hash)),
            dict(role="parent", source_run=run, node=fixed["parent"], schedule=list(parent.prefix), historical_state=parent.to_dict(),
                 historical_elf_sha256=parent_validation["so_sha256"]),
            original, aplus,
            dict(role="recovered", source_run=run, node=round_id, schedule=full, historical_elf_sha256=None),
        ]
        for index, item in enumerate(controls):
            item.update(native_status="UNKNOWN", final_confirmed_speedup="UNKNOWN",
                        same_schedule_as=[c["role"] for c in controls[:index] if c["schedule"] == item["schedule"]])
            if item.get("historical_elf_sha256") and "historical_elf_ref" not in item:
                item["historical_elf_ref"] = archived_elf(root, run, item["historical_elf_sha256"])
        result["cases"].append(dict(id=fixed["id"], run=run, round=number, seed=fixed["seed"], kernel="3mm", size="MEDIUM",
            parent_node=fixed["parent"], wire_serial=fixed["serial"], historical_parent=parent.to_dict(), historical_root=initial.to_dict(),
            mapped_submission=expected, restoration=dict(source=row["source"], snapshot_sha256=envelope["sha256"],
                history_length=number-1, raw_request_sha256=row["raw_request_sha256"], raw_response_sha256=row["raw_response_sha256"]),
            archived_native_environment=native_info, controls=controls, native_status="NOT_RUN"))
    return result


def check_workspace(work, protected):
    work = Path(work).resolve()
    for name in protected:
        source = Path(name).resolve()
        require(not (work.is_relative_to(source) or source.is_relative_to(work)), "workspace overlaps frozen inputs: " + str(source))
    require(not work.exists(), "workspace already exists; no automatic rerun/resume")
    return work


def check_reports(directory, protected):
    directory = Path(directory).resolve()
    allowed = (SANDBOX / "reports").resolve()
    for name in protected:
        source = Path(name).resolve()
        require(not (directory.is_relative_to(source) or source.is_relative_to(directory)),
                "report directory overlaps frozen inputs")
    require(not directory.is_relative_to(REPO) or directory == allowed,
            "in-repository reports must use the designated reports directory")
    require(directory.is_dir(), "report directory must already exist")
    return [directory / (NAME + suffix) for suffix in (".json", ".md")]


class ExecutionFence:
    """Parent-process read-only fence; native children are pinned frozen adapters.

    Children are given frozen read-only sources and run-local outputs by
    open_native. Complete input hashes are checked again after execution.
    This is not presented as an OS sandbox for arbitrary untrusted children.
    """
    def __init__(self, work, reports, *, execute_native=False):
        self.work = Path(work).resolve()
        self.files = {Path(p).resolve() for p in reports}
        self.native = execute_native
        self.host_lock = Path("/var/tmp/compilot-stage1d-timing.lock").resolve()

    def writable(self, path, *, dir_fd=None, follow=True):
        if isinstance(path, int):
            if not self.native or sys.platform != "linux":
                raise PermissionError("unresolved writable descriptor")
            path = os.readlink(f"/proc/self/fd/{path}")
        path = Path(os.fsdecode(path))
        if not path.is_absolute() and dir_fd not in (None, -1):
            if sys.platform != "linux":
                raise PermissionError("unsupported relative directory descriptor")
            path = Path(os.readlink(f"/proc/self/fd/{dir_fd}")) / path
        # Unlink/rename the entry, not its symlink target (frozen Backend uses /bin/true).
        resolved = path.resolve() if follow else path.parent.resolve() / path.name
        if not (resolved.is_relative_to(self.work) or resolved in self.files or
                self.native and resolved == self.host_lock):
            raise PermissionError("write outside isolated recovery outputs: " + str(resolved))

    def __call__(self, event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto"}:
            raise PermissionError("network/model transport is forbidden in Stage 2B.1")
        if event == "subprocess.Popen":
            if not self.native:
                raise PermissionError("dry-run cannot launch native subprocesses")
            executable = Path(os.fsdecode(args[0])).name.lower()
            if executable in {"ssh", "scp", "curl", "wget", "git", "powershell", "pwsh"}:
                raise PermissionError("remote/network command is forbidden")
        if not self.native and (event.startswith("ctypes.") or event in {"os.system", "os.exec", "os.spawn", "os.fork"}):
            raise PermissionError("dry-run cannot invoke native code")
        if event == "open":
            path, mode, flags = args
            if (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
                    isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)):
                self.writable(path)
        if event in {"os.remove", "os.rmdir"}:
            self.writable(args[0], dir_fd=args[1], follow=False)
        if event == "os.mkdir":
            self.writable(args[0], dir_fd=args[2], follow=False)
        if event in {"os.truncate", "os.chmod", "os.chown", "os.utime"}:
            self.writable(args[0])
        if event in {"os.rename", "os.link"}:
            self.writable(args[0], dir_fd=args[2], follow=False)
            self.writable(args[1], dir_fd=args[3], follow=False)
        if event == "os.symlink":
            self.writable(args[1], dir_fd=args[2], follow=False)


def check_bridge(case, fresh):
    from phase2_g.state import State
    old = State.from_dict(case["historical_parent"])
    serial = case["wire_serial"]
    require(fresh.prefix == old.prefix and fresh.tree == old.tree, "native parent tree/prefix differs from exact historical parent")
    require(fresh.receipt["canonical"] == old.receipt["canonical"], "native parent canonical differs")
    require(fresh.prompt_contract(serial) == old.prompt_contract(serial), "native parent issued wire roles differ")
    return dict(historical_state_id=old.state_id, current_state_id=fresh.state_id,
        historical_program=old.program, current_program=fresh.program, historical_version=old.version,
        current_version=fresh.version, same_tree=True, same_prefix=True, same_issued_wire_roles=True,
        explanation="Exact archived state preserved; native re-certification has a separate current-machine execution identity.")


def certify_recovered(case, runtime, folder):
    from phase2_stage1a.lexical import protocol
    from phase2_g.transition import native_submission
    from phase2_g.state import State
    old_root = State.from_dict(case["historical_root"])
    require(runtime.root_state.tree == old_root.tree, "current root tree differs from archived workload")
    parent = runtime.certify_complete(protocol.parse_reply("+".join(case["historical_parent"]["prefix"])))
    write(folder / "g3-parent.json", parent.to_dict())
    bridge = check_bridge(case, parent)
    write(folder / "parent-identity-bridge.json", bridge)
    before = runtime.engine.cost_snapshot()
    transition = runtime.engine.apply(parent, native_submission(parent, case["wire_serial"], case["mapped_submission"]))
    write(folder / "g3-recovered.json", dict(receipt=transition.receipt, state=transition.state.to_dict(),
                                          cost_before=before, cost_after=runtime.engine.cost_snapshot()))
    require(transition.status == "CERTIFIED", "G3 recovery rejected: " + transition.status)
    require(list(transition.state.prefix) == case["controls"][-1]["schedule"], "G3 recovered a different schedule")
    return parent, transition.state, bridge


def target_probe_3mm(args):
    """Same frozen observer procedure as Stage 1D, limited to the 3mm baseline."""
    import yaml
    from phase2_g.stage1d_environment import TARGET
    folder = args.out / "target-3mm"
    folder.mkdir()
    config = yaml.safe_load((args.snapshot / "configs/config.yaml").read_text())
    with (args.snapshot / "working_set_report.csv").open() as stream:
        rows = [r for r in csv.DictReader(stream) if (r["kernel"], r["size"]) == ("3mm", "MEDIUM")]
    require(len(rows) == 1, "unique 3mm MEDIUM generator missing")
    source = args.snapshot / rows[0]["generator"]
    require(sha(source) == rows[0]["generator_sha256"], "generator changed")
    for header in source.parent.glob("*.h"):
        shutil.copyfile(header, folder / header.name)
    includes, libs = config["dependencies"]["includes"], config["dependencies"]["libs"]
    common = ["-std=c++17", *["-I"+p for p in includes], *["-L"+p for p in libs]]
    compiler = config["env_vars"]["CXX"]
    env = dict(os.environ, LD_LIBRARY_PATH=":".join(libs))
    commands = [[compiler, *common, "-shared", "-fPIC", str(args.snapshot / "observed/halide_trace.cc"),
                 "-ldl", "-lHalide", "-o", "observer.so"],
                [compiler, *common, "-O3", "-fno-rtti", str(source), "-ltiramisu", "-lHalide", "-lisl", "-o", "generator"]]
    log = []
    def execute(command, environment):
        proc = subprocess.run(command, cwd=folder, env=environment, capture_output=True, text=True, timeout=300)
        log.append(dict(argv=command, returncode=proc.returncode, stdout=proc.stdout, stderr=proc.stderr))
        write(folder / "commands.json", log)
        require(proc.returncode == 0, "3mm target probe command failed")
    for command in commands:
        execute(command, env)
    execute([str(folder / "generator")], env)
    objects = {p.name: sha(p) for p in folder.glob("*.o")}
    execute([str(folder / "generator")], dict(env, LD_PRELOAD=str(folder / "observer.so")))
    targets = {p.name: p.read_text().strip() for p in folder.glob("*.o.target")}
    require(objects and objects == {p.name: sha(p) for p in folder.glob("*.o")}, "observed 3mm target probe changed objects")
    require(set(targets) == {name+".target" for name in objects} and set(targets.values()) == {TARGET}, "actual compiled Target differs")
    return dict(targets=targets, objects=objects, generator_sha256=sha(source), observer_sha256=sha(args.snapshot / "observed/halide_trace.cc"))


def native_preflight(args, archive_root):
    import yaml
    from phase2_g import stage1d_environment as env
    from phase2_g.native_runner import PINNED_NATIVE_SOURCES, provisioned_case
    require(sys.platform == "linux", "native execution requires Linux")
    for name, expected in PINNED_NATIVE_SOURCES.items():
        require(sha(args.snapshot / name) == expected, "frozen native source mismatch: " + name)
    gate = read(archive_root / "accepted-stage1d-gate.json")["gates"]["environment_fingerprint"]["evidence"]
    evidence = dict(status="RUNNING", model_service="NOT_USED", http_requests=0)
    def record(**values):
        evidence.update(values)
        write(args.out / "environment.json", evidence)
    actual = env.hardware()
    record(actual_hardware=actual)
    host = env.check_hardware(actual, yaml.safe_load((args.snapshot / "target_profile.yaml").read_text())["target_profile"])
    profile = yaml.safe_load((args.pilot / "native-work/execution_profile.yaml").read_text())["execution_profile"]
    require(profile == gate["execution_profile"] == dict(primary_cpu=4, cpu_affinity=[4, 2, 6, 0]), "timing affinity differs")
    libraries = env.library_identity(args)
    # Frozen restoration retains absolute paths. Distinct build/install copies
    # may share a basename; keep every resolved path and its individual digest.
    require(libraries == gate["libraries"], "native library fingerprints differ from Stage 2A")
    require(sha(args.snapshot / "observed/halide_trace.cc") == gate["actual_target"]["observer_source_sha256"], "target observer changed")
    case = provisioned_case(args.snapshot, args.pilot, "3mm", "MEDIUM")
    inputs = env.frozen_input_identity(args)
    require(shutil.disk_usage(args.out).free >= args.minimum_free_gib * 2**30, "insufficient disk space")
    toolchain = env.toolchain_identity(args.snapshot)
    record(hardware=host, profile=profile, libraries=libraries, toolchain=toolchain,
           provisioned_case=case, inputs=inputs,
           historical_compiler_executable_sha256="UNKNOWN: not retained in accepted Stage 1D gate",
           historical_native_checks="pinned source, generator, verifier, native adapter, pin.so and linked library SHA-256")
    record(flock=env.flock_check(args.out, pilot_lock=args.pilot / "timing.lock"))
    record(actual_target=target_probe_3mm(args), status="PASS")
    return evidence


def noise_gate(runtime, build, folder, seed):
    from phase2_g.native_runner import timing_lock
    from phase2_g.stage1d_environment import repeat_of_medians
    results = {}
    for threads in (1, 4):
        rows, blocks, verified = [], [], None
        dest = folder / f"noise-{threads}T.json"
        try:
            with timing_lock(runtime.lock):
                verified = runtime.b.measure.verify(build.path, True, seed+47000, configured=threads)
                require(verified.get("status") == "VALID" and verified.get("library_sha256") == build.key.artifact.so_sha256,
                        "noise probe verification not VALID")
                for block in range(5):
                    samples = []
                    for index in range(15):
                        row = runtime.b.measure.read("noise", (build.path, build.key.artifact.so_sha256, True, threads),
                                                     "warmup" if index < 5 else "measured", block, index)
                        rows.append(row)
                        if index >= 5:
                            samples.append(row["ms"])
                    blocks.append(samples)
            result = repeat_of_medians(blocks)
            results[str(threads)] = dict(result, raw_rows=rows, validation=verified)
        finally:
            write(dest, dict(raw_rows=rows, blocks=blocks, validation=verified))
    intervals = sorted((r["kernel_start_unix"], r["kernel_end_unix"]) for v in results.values() for r in v["raw_rows"])
    require(all(b > a > 0 for a, b in intervals) and all(a[1] <= b[0] for a, b in zip(intervals, intervals[1:])), "noise intervals overlap")
    return results


def finalization_rows(folder):
    """Keep every warmup/measured row, including partial failed confirmations."""
    return {p.relative_to(folder).as_posix(): [json.loads(line) for line in p.read_text().splitlines()]
            for p in sorted(folder.rglob("times.jsonl"))}


@contextmanager
def recorded_runtime(factory, args, result):
    with factory(args) as runtime:
        try:
            yield runtime
        finally:
            result["certification_costs"] = runtime.engine.cost_snapshot()


def run_group(case, args, result):
    from phase2_g.native_runner import open_native, timing_lock
    from phase2_g.finalizer import Finalizer
    from phase2_stage1a.lexical import protocol
    folder = args.out / f"s{case['seed']}"
    folder.mkdir()
    # NativeRuntime requires a positive Config budget; no Controller/transport is
    # constructed here, so this unused sentinel does not authorize any HTTP call.
    native_args = SimpleNamespace(out=folder, snapshot=args.snapshot, pilot=args.pilot, kernel="3mm", size="MEDIUM",
        seed=case["seed"], arm=case["run"].rsplit("-", 1)[1], resume=False, run_id=f"stage2b1-s{case['seed']}",
        budget_axis="T", budget_limit=1, context_cap=8192)
    write(folder / "historical-parent.json", case["historical_parent"])
    with recorded_runtime(open_native, native_args, result) as runtime:
        provenance = read(runtime.b.run / "stage1d-native.json")
        old = case["archived_native_environment"]
        for key in ("compiler_libraries", "generator_sha256", "backend_sha256", "pin_sha256", "adapter_sha256", "verify_entry_sha256"):
            require(provenance[key] == old[key], "current native environment differs: " + key)
        result["native_environment"] = provenance
        result["baseline_setup"] = dict(validation=runtime.baseline[1], measurement=runtime.baseline[2],
                                         root_state=runtime.root_state.to_dict())
        parent, recovered, bridge = certify_recovered(case, runtime, folder)
        result["identity_bridge"] = bridge
        result["g3"] = dict(parent=read(folder / "g3-parent.json"), recovered=read(folder / "g3-recovered.json"))
        states = {"baseline": runtime.root_state, "parent": parent, "recovered": recovered}
        # Duplicate controls deliberately remain separate confirmation entries.
        for item in case["controls"][2:4]:
            state = runtime.certify_complete(protocol.parse_reply("+".join(item["schedule"])))
            require(list(state.prefix) == item["schedule"] and state.receipt["canonical"] == item["historical_state"]["receipt"]["canonical"], "control certification changed schedule")
            states[item["role"]] = state
            write(folder / ("g3-"+item["role"]+".json"), state.to_dict())
            result["g3"][item["role"]] = state.to_dict()
        products = {}
        result["controls"] = []
        for item in case["controls"]:
            role = item["role"]
            build = runtime.baseline[0] if role == "baseline" else runtime.build(states[role])
            require(hasattr(build, "intact") and build.intact(), "compile/artifact verification failed: " + role)
            with build.path.open("rb") as stream:
                require(stream.read(4) == b"\x7fELF", "not ELF: " + role)
            validation = runtime.baseline[1] if role == "baseline" else runtime.verify(build)
            row = dict(role=role, schedule=item["schedule"], same_schedule_as=item["same_schedule_as"],
                historical_elf_sha256=item["historical_elf_sha256"], elf_sha256=build.key.artifact.so_sha256,
                same_elf_as_history=(build.key.artifact.so_sha256 == item["historical_elf_sha256"]
                                     if item["historical_elf_sha256"] else "UNKNOWN"),
                elf_path=build.path.relative_to(args.out).as_posix(), validation=validation, final_confirmed_speedup="UNKNOWN")
            result["controls"].append(row)
            write(folder / (role+"-build-validation.json"), row)
            require(validation.get("validation_status") == "VALID", "numerical verification not VALID: " + role)
            products[role] = build, validation
        result["noise"] = noise_gate(runtime, products["recovered"][0], folder, case["seed"])
        # Freeze the same anchor for all five controls in this seed cohort.
        anchor = runtime.baseline[2]["latency_ms"]
        for row in result["controls"]:
            role = row["role"]
            build, validation = products[role]
            pre = runtime.baseline[2] if role == "baseline" else runtime.measure(build, validation)
            speed = 1.0 if role == "baseline" else pre.get("paired_speedup")
            row["preconfirmation_measurement"] = pre
            require(type(speed) in (int, float) and math.isfinite(speed) and speed > 0, "preconfirmation timing unavailable")
            target = folder / "confirmations" / role
            final = Finalizer(folder=target, baseline=runtime.baseline[0], selected=build,
                selected_schedule=row["schedule"], selected_canonical=states[role].receipt["canonical"],
                search_seed=case["seed"], search_incumbent_speedup=speed, baseline_latency_ms=anchor,
                measurement=runtime.b.measure, timing_lock=lambda: timing_lock(runtime.lock)).run()
            row.update(finalizer=final, raw_timing=finalization_rows(target),
                       final_confirmed_speedup=final.get("final_confirmed_speedup") or "UNKNOWN")
            write(folder / (role+"-result.json"), row)
            require(final["status"] == "PASS", "Finalizer did not PASS; no selective rerun: " + role)
        result["status"] = "PASS"


def inventory(folder):
    return {str(p.relative_to(folder)).replace("\\", "/"): dict(bytes=p.stat().st_size, sha256=sha(p))
            for p in sorted(folder.rglob("*")) if p.is_file() and p.name != "evidence-inventory.json"}


def render(report):
    plan = report["plan"]
    lines = ["# Stage 2B.1 原生恢复验证", "", f"状态：**{report['status']}**；模式：`{report['mode']}`。",
        "本报告只覆盖两个预先指定的 3mm-MEDIUM 提案。dry-run 不代表 G3、编译、数值验对或测速已通过。", "",
        "| seed | 提案 | 历史父状态 | 精确映射增量 |", "|---:|---|---|---|"]
    for c in plan["cases"]:
        lines.append(f"| {c['seed']} | {c['id']} | S{c['wire_serial']} / {c['parent_node']} | `{c['mapped_submission']['deltas'][0]}` |")
    lines += ["", "| seed | 对照 | 完整调度 | 历史重复席位 | 本次终验加速比 |", "|---:|---|---|---|---|"]
    for c in plan["cases"]:
        native = next((r for r in report.get("native_results", []) if r["id"] == c["id"]), {})
        for item in c["controls"]:
            measured = next((r for r in native.get("controls", []) if r["role"] == item["role"]), {})
            lines.append(f"| {c['seed']} | {item['role']} | `{' + '.join(item['schedule']) or '(unscheduled)'}` | "
                         f"{','.join(item['same_schedule_as']) or '—'} | {measured.get('final_confirmed_speedup', 'UNKNOWN')} |")
    lines += ["", "历史父状态与原 run 冠军均为同一调度，保留两个独立确认席位；相同 ELF 不伪装成独立调度创新。"
        "A+ 对照来自相同 seed 的封存 Finalizer selection/result 与完整 ELF SHA-256。", "",
        "历史完整状态 ID、循环树、前缀和 wire 短 ID 原样恢复。目标机器执行合同包含机器身份，"
        "因此先用冻结绑定器重新认证父前缀，强制要求树、前缀、canonical 和当轮 wire 角色表完全一致，"
        "再调用冻结 native_submission + Engine.apply 执行同一增量。历史 ID 与当前机器新认证 ID 分列，不伪造身份延续。", "",
        "所有对照在同一 Linux 进程、同一 boot 和固定顺序内串行运行，逐项使用冻结 Finalizer 的"
        "baseline/candidate 交错配对块；不是另写五路混合计时器。固定绑核为 [4,2,6,0]、主核 4，编排核 [1,3,5,7]。"
        "Finalizer 独立验对 seed 为原 seed+47000，确认档位保持 11/24/40、7/11、5/7。"
        "Finalizer 的 search_incumbent_speedup 输入来自当前固定对照的三块预确认测速，不是新搜索，不参与调度选择。", "",
        "原生执行前检查冻结文件、8 vCPU/4 物理核/SMT×2、CPU/缓存、动态库指纹、实际 3mm Target、flock 和磁盘。"
        "仅对已恢复的 3mm 候选执行冻结 Repeat-of-Medians 1T/4T 噪声门控。任何失败停止，保留部分证据，不自动重试或放宽阈值。", "",
        "历史归档没有单独保存编译器可执行文件的 SHA-256，故该项历史对比标为 UNKNOWN；"
        "当前编译器指纹如实保存，并严格核验归档中已有的原生源码、动态库、生成器、验对入口及绑核库指纹。", "",
        "JSON 含历史精确状态、全部 G3 回执、数值验证、ELF SHA-256、Finalizer 原始逐 block（含 warmup）计时，"
        "以及每个对照相对同批 baseline 的终验比值。工作目录还保留二进制、编译日志、完整物理证据清单与失败现场。"
        "新工作目录必须与仓库、原始归档、快照及 pilot 分离且不存在；仅允许写两个新报告及该工作目录。", "",
        "## 本地 dry-run", "", "```powershell",
        "python -B m3m4-sandbox/scripts/stage2b1_native_recovery.py --dry-run --out ../stage2b1-dry-run --replace-reports",
        "```", "", "## Linux CPU 执行（仅提供命令，本轮没有连接或执行）", "", "```bash",
        "cd /root/ComPilot-research",
        "source feasibility-v1.1/observed/p0env.sh",
        "taskset -c 1,3,5,7 m3m4-sandbox/pilot-c9i-multiseed/env312/bin/python -B \\",
        "  m3m4-sandbox/scripts/stage2b1_native_recovery.py --execute-native \\",
        "  --root /root/CP2A-eed7d67 \\",
        "  --archive /root/compilot-stage2a-eed7d67-20261202.tar.gz \\",
        "  --snapshot /root/ComPilot-research/feasibility-v1.1 \\",
        "  --pilot /root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed \\",
        "  --out /root/stage2b1-native-recovery-new --replace-reports",
        "```", "", "归档路径可按部署位置显式调整，指纹必须一致。先通过一键恢复工具准备冻结 CPU 环境；"
        "本脚本不安装依赖、不联网、不连接 4090、不调用 LLM、不运行 LARGE。"
        "同名工作目录拒绝复用；--replace-reports 仅允许替换本任务的两个报告，不允许重试原生目录。"]
    if report.get("error"):
        lines += ["", "失败原因：`" + report["error"].replace("`", "'") + "`。"]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--execute-native", action="store_true")
    parser.add_argument("--root", type=Path, default=REPO.parent / "CP2A-eed7d67")
    parser.add_argument("--archive", type=Path, default=REPO.parent / "ComPilot-Stage2A-eed7d67-20261202/compilot-stage2a-eed7d67-20261202.tar.gz")
    parser.add_argument("--snapshot", type=Path, default=REPO / "feasibility-v1.1" if (REPO / "feasibility-v1.1").is_dir() else REPO)
    parser.add_argument("--pilot", type=Path, default=SANDBOX / "pilot-c9i-multiseed")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--report-dir", type=Path, default=SANDBOX / "reports")
    parser.add_argument("--replace-reports", action="store_true")
    parser.add_argument("--minimum-free-gib", type=float, default=3.0)
    args = parser.parse_args(argv)
    for key in ("root", "archive", "snapshot", "pilot", "report_dir"):
        setattr(args, key, getattr(args, key).resolve())
    require(math.isfinite(args.minimum_free_gib) and args.minimum_free_gib >= 3, "disk threshold cannot be relaxed below frozen 3 GiB")
    if args.execute_native:
        require(sys.platform == "linux", "native execution requires Linux; no local native fallback")
    args.out = check_workspace(args.out, [REPO, args.root, args.archive, args.snapshot, args.pilot])
    reports = check_reports(args.report_dir, [args.root, args.archive,
        *[p for p in (args.snapshot, args.pilot) if p != REPO]])
    require(args.replace_reports or not any(p.exists() for p in reports), "report exists; use explicit --replace-reports")
    require(sha(REPLAY) == REPLAY_SHA, "Stage 2B.0 report fingerprint differs")
    replay = read(REPLAY)
    for name, expected in replay["integrity"]["protected_input_sha256"].items():
        raw = (REPO / name).read_bytes()
        require(frozen_sha_matches(raw, expected), "frozen input changed: " + name)
    require(sha(SANDBOX / "scripts/replay_g2_119_offline.py") == replay["script_sha256"], "offline replay script changed")
    tracked = subprocess.run(["git", "--no-optional-locks", "-C", str(REPO), "ls-files", "-z"],
                             check=True, capture_output=True).stdout.decode().split("\0")
    hashes = {name: sha(REPO / name) for name in tracked if name and (REPO / name).is_file()}
    # Report files, if committed later, are authorized outputs, not frozen inputs.
    for path in reports:
        if path.is_relative_to(REPO):
            hashes.pop(path.relative_to(REPO).as_posix(), None)
    fence = ExecutionFence(args.out, reports, execute_native=args.execute_native)
    sys.addaudithook(fence)
    args.out.mkdir(parents=True)
    bootstrap(args.snapshot)
    from scripts.replay_g2_119_offline import archive_check
    print("Verifying sealed archive and preparing exactly two recovery cases", flush=True)
    before = archive_check(args.root, args.archive)
    plan = prepare_plan(args.root, replay)
    report = dict(schema=1, mode="native" if args.execute_native else "dry-run", status="NOT_RUN",
        script_sha256=sha(Path(__file__)), replay_sha256=REPLAY_SHA, plan=plan, native_results=[],
        native_executed=False, http_requests=0, archive_before=before)
    write(args.out / "plan.json", plan)
    start = time.monotonic()
    failure = None
    try:
        if args.execute_native:
            report["native_executed"] = True
            report["environment"] = native_preflight(args, args.root)
            write(args.out / "environment.json", report["environment"])
            for case in plan["cases"]:
                print("Native recovery cohort: " + case["id"], flush=True)
                result = dict(id=case["id"], status="RUNNING")
                report["native_results"].append(result)
                try:
                    run_group(case, args, result)
                except Exception as error:
                    result.update(status="FAIL", error=str(error))
                    raise
                finally:
                    cohort = args.out / f"s{case['seed']}"
                    receipts = [*cohort.glob("g3-*.json"), *cohort.glob("native/run/binding-rejection-*/vg.json")]
                    result["g3_receipt_files"] = {
                        p.relative_to(args.out).as_posix(): read(p) for p in sorted(receipts)}
                    write(args.out / f"s{case['seed']}-result.json", result)
                from phase2_g.stage1d_environment import hardware
                current = hardware()
                expected = report["environment"]["hardware"]["actual"]
                require(current == expected, "hardware/boot identity changed during recovery")
            report["status"] = "PASS"
        else:
            report["status"] = "DRY_RUN_PASS"
    except Exception as error:
        failure = error
        report.update(status="FAIL", error=type(error).__name__ + ": " + str(error))
        if (args.out / "environment.json").is_file():
            report["environment"] = read(args.out / "environment.json")
    finally:
        try:
            after = archive_check(args.root, args.archive)
            require(before == after, "original archive changed")
            require(hashes == {name: sha(REPO / name) for name in hashes}, "frozen/tracked repository content changed")
            if args.execute_native and report.get("environment", {}).get("inputs"):
                from phase2_g.stage1d_environment import frozen_input_identity
                require(frozen_input_identity(args) == report["environment"]["inputs"], "native frozen dependencies changed")
            report.update(archive_after=after, original_inputs_unchanged=True)
        except Exception as error:
            failure = error
            report.update(status="FAIL", original_inputs_unchanged=False, integrity_error=str(error))
        if args.execute_native:
            report["process_wall_seconds"] = time.monotonic() - start
            if (args.out / "environment.json").is_file():
                report["environment"] = read(args.out / "environment.json")
        records = inventory(args.out)
        write(args.out / "evidence-inventory.json", records)
        report["evidence_inventory"] = records
        write(reports[0], report)
        reports[1].write_text(render(report), encoding="utf8")
    print(report["status"] + ": only two 3mm MEDIUM cases; HTTP=0; frozen inputs unchanged=" + str(report.get("original_inputs_unchanged")), flush=True)
    if failure:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
