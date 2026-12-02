"""Executable fixed-native checks and six bounded real-service smoke runs.

No module-level compiler imports or work. Tests may inject runtime/execute
adapters; the CLI always uses open_native and execute with the real transport.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
import json
import math
import importlib.util
from pathlib import Path
import re
import sys
from types import SimpleNamespace

from .stage1d_acceptance import Unavailable, checked, observe, _write
from .stage1d_manifest import ARMS, WORKLOADS, digest


def options(args, kernel, arm, folder, budget=30):
    values = dict(vars(args))
    values.update(kernel=kernel, arm=arm, size="MEDIUM", seed=11, out=Path(folder),
                  run_id=str(Path(folder).resolve()), budget_axis="T", budget_limit=budget,
                  resume=False, context_cap=args.max_model_len)
    return SimpleNamespace(**values)


def smoke_plan(args):
    return [options(args, workload, arm, args.out / "smoke" / f"{workload}-{arm}", 6)
            for workload in WORKLOADS for arm in ARMS]


def _native_open(args):
    bootstrap_protocol(args.snapshot)
    from .native_runner import open_native
    return open_native(args)


def bootstrap_protocol(snapshot):
    """Select the exact frozen planner before legacy Stage1A imports its module name."""
    from .stage1d_environment import sha
    path = (snapshot / "P0.5/planner/protocol.py").resolve(strict=True)
    if sha(path) != "8fa5aeb0bd7c292b998cd287cbd94ae5c64fdc6bec82d66ae256f5ef1f04fa58":
        raise ValueError("frozen planner protocol fingerprint differs")
    if "protocol" in sys.modules:
        if Path(sys.modules["protocol"].__file__).resolve() != path:
            raise ValueError("another frozen planner protocol origin is already loaded")
        return
    spec = importlib.util.spec_from_file_location("protocol", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["protocol"] = module
    spec.loader.exec_module(module)


def submission(state, actions):
    return dict(state_id=state.state_id, state_version=state.version,
                actions=[dict(affordance_id=action.action_id, axes=list(action.loop_ids), parameters=list(factors))
                         for action, factors in actions])


def parallel_actions(state, kernel):
    receivers = ("comp00", "comp02", "comp04") if kernel == "3mm" else ("comp00",)
    return [(state.candidate(comp, "Parallelize", (0,)), ()) for comp in receivers]


def _must(condition, reason):
    if not condition:
        raise ValueError(reason)


def _wire(controller, operations):
    request = controller.request()
    state = controller.states[request["parent_id"]]
    aliases = {native: alias for alias, native in state.wire_roles(request["state_version"]).items()}
    deltas = []
    for comp, op, levels, factors in operations:
        action = state.candidate(comp, op, levels)
        handles = [aliases[state.role_handle(comp, lineage[1], level)]
                   for level, lineage in zip(levels, action.lineage, strict=True)]
        deltas.append(f"{comp}.{op}({','.join([*handles, *map(str, factors)])})")
    return dict(control="APPLY_DELTA", base_state_id=request["state_id"],
                state_version=request["state_version"], deltas=deltas)


def _state_snapshot(controller):
    return dict(active=controller.active, incumbent=controller.incumbent,
                states={key: state.to_dict() for key, state in controller.states.items()},
                state_serials=deepcopy(controller.state_serials), serial_states=deepcopy(controller.serial_states),
                next_state_serial=controller.next_state_serial, certificates=deepcopy(controller.certificates))


def _fixed_gemm(args, runtime):
    from .controller import GroundedController
    from .transition import physical_cost_snapshot, physical_cost_delta
    certification_before = physical_cost_snapshot(runtime.engine)
    controller = GroundedController("A+G", runtime.root_node, runtime.root_state, runtime.scope,
                                    runtime.config, args.out / "controller", baseline=runtime.baseline)
    counts = dict(B=0, V=0, E=0)
    def counted(name, callback):
        def invoke(*items):
            counts[name] += 1
            return callback(*items)
        return invoke
    callbacks = dict(engine=runtime.engine, build=counted("B", runtime.build),
                     verify=counted("V", runtime.verify), measure=counted("E", runtime.measure),
                     bind_node=getattr(runtime, "bind_node", None), http=0)
    if hasattr(runtime, "guard_cache"):
        controller.cache = runtime.guard_cache(controller.cache)
    # This fixed sequence is the known valid gemm inner-subtree transformation.
    tile = [("comp01", "Tile2D", (1, 2), (32, 16))]
    first = controller.step(_wire(controller, tile), **callbacks)
    _must(first.get("validation", {}).get("validation_status") == "VALID", "fixed gemm Tile2D not VALID")
    interchange = controller.step(_wire(controller, [("comp01", "Interchange", (2, 1), ())]), **callbacks)
    _must(interchange.get("validation", {}).get("validation_status") == "VALID", "fixed gemm Interchange not VALID")
    controller.step(dict(control="RESET_ROOT"), **callbacks)
    before = _state_snapshot(controller)
    bad = _wire(controller, [("comp00", "Parallelize", (0,), ()), ("comp01", "Parallelize", (0,), ())])
    conflict = controller.step(bad, **callbacks)
    _must(conflict["status"] in ("BATCH_NOT_INDEPENDENT", "SCOPE_CONFLICT") and
          conflict["ledger_delta"]["atomic_native_check"] == 0 and _state_snapshot(controller) == before,
          "shared L0 conflict changed the certified state or reached native execution")
    checkpoint_before = dict(state=_state_snapshot(controller), tree=asdict(controller.tree),
                             ledger=deepcopy(controller.ledger), request=controller.request())
    restored = GroundedController.resume(controller.directory)
    checkpoint_after = dict(state=_state_snapshot(restored), tree=asdict(restored.tree),
                            ledger=deepcopy(restored.ledger), request=restored.request())
    _must(checkpoint_after == checkpoint_before, "checkpoint resume lost state, role allocator, ledger or request")
    if hasattr(runtime, "audit_evidence"):
        runtime.audit_evidence(restored)
        restored.cache = runtime.guard_cache(restored.cache)
    repeat = restored.step(_wire(restored, tile), **callbacks)
    physical = ("B", "V", "E", "g3_binder_calls", "native_legality_calls", "native_prefix_replay_steps", "state_cert_seconds")
    _must(all(repeat["cache_source"].get(layer) for layer in ("L1", "L2", "L3"))
          and all(repeat["ledger_delta"][key] == 0 for key in physical), "three cache layers did not avoid physical work")
    _must(all(restored.ledger[name] == count for name, count in counts.items())
          and restored.ledger["http_post"] == 0, "physical B/V/E or zero-HTTP ledger differs from actual callbacks")
    certification = physical_cost_delta(certification_before, physical_cost_snapshot(runtime.engine))
    _must(all(math.isclose(restored.ledger[key], value, rel_tol=1e-12, abs_tol=1e-9)
              for key, value in certification.items()), "physical native certification counters differ from the ledger")
    return dict(scope=dict(before=digest(before), after=digest(_state_snapshot(controller)), receipt=conflict),
                fixed_actions=[first, interchange], cache=dict(repeat=repeat, calls=counts, ledger=restored.ledger,
                                                               physical_certification=certification),
                checkpoint=dict(before_sha256=digest(checkpoint_before), after_sha256=digest(checkpoint_after),
                                continued_round=repeat["round_id"], directory=str(controller.directory)))


def _fixed_3mm(args, runtime):
    from .transition import Engine, physical_cost_snapshot, physical_cost_delta
    root = runtime.root_state
    actions = parallel_actions(root, "3mm")
    request = submission(root, actions)
    before = root.to_dict()
    successful = runtime.engine.apply(root, request)
    _must(successful.status == "CERTIFIED" and successful.actions_attempted == 3
          and root.to_dict() == before, "3mm independent three-Parallelize batch not certified atomically")
    count = 0
    costs_before = physical_cost_snapshot(getattr(runtime, "binder", None))
    def fault_on_second(state, dsl):
        nonlocal count
        count += 1
        if count == 2:
            return dict(status="INJECTED_FAILURE", reason="Stage1D deterministic second-step fault")
        return runtime.engine.certify(state, dsl)
    failed = Engine(fault_on_second).apply(root, request)
    fault_costs = physical_cost_delta(costs_before, physical_cost_snapshot(getattr(runtime, "binder", None)))
    _must(count == 2 and failed.actions_attempted == 2 and failed.state.to_dict() == before
          and failed.receipt["rolled_back"] and failed.status != "CERTIFIED", "second-step failure did not roll back whole batch")
    build = runtime.build(successful.state)
    _must(hasattr(build, "intact") and build.intact(), "independent batch failed physical build")
    verification = runtime.verify(build)
    _must(verification.get("validation_status") == "VALID", "independent batch failed numerical verification")
    measurement = runtime.measure(build, verification)
    _must(measurement.get("measurement_status") in ("CONFIRMED", "UNCONFIRMED")
          and len(measurement.get("paired_blocks", [])) >= 3, "independent batch missing actual paired measurement")
    return dict(batch=successful.receipt, rollback=failed.receipt, before_sha256=digest(before),
                after_sha256=digest(failed.state.to_dict()), injected_failure_step=2,
                fault_injection=dict(step=2, real_first_step=True, synthetic_rejection_calls=1,
                                     actual_binder_cost=fault_costs,
                                     note="Engine g3_binder_calls includes the injected callback; actual_binder_cost excludes it."),
                validation=verification, measurement=measurement)


def deterministic_checks(args, *, open_runtime=None):
    open_runtime = open_runtime or _native_open
    evidence = {}
    def run(kernel, callback):
        case = options(args, kernel, "A+G", args.out / "fixed" / kernel)
        with open_runtime(case) as runtime:
            value = callback(case, runtime)
        _write(case.out / "fixed-evidence.json", value)
        evidence[kernel] = value
        return value
    gemm = observe(lambda: run("gemm", _fixed_gemm))
    triple = observe(lambda: run("3mm", _fixed_3mm)) if gemm["status"] == "PASS" else checked(
        dict(reason="fixed gemm prerequisite not PASS"), "UNKNOWN")
    if gemm["status"] != "PASS":
        return {"scope_conflict_preserves_state": gemm, "independent_batch": triple,
                "cache_ledger": deepcopy(gemm), "checkpoint_resume": deepcopy(gemm)}
    return dict(scope_conflict_preserves_state=checked(evidence["gemm"]["scope"]),
                independent_batch=triple,
                cache_ledger=checked(dict(evidence["gemm"]["cache"], fixed_actions=evidence["gemm"]["fixed_actions"])),
                checkpoint_resume=checked(evidence["gemm"]["checkpoint"]))


def noise_check(args, *, open_runtime=None):
    from .stage1d_environment import repeat_of_medians, sha
    open_runtime = open_runtime or _native_open
    evidence, intervals = {}, []
    for kernel in WORKLOADS:
        case = options(args, kernel, "A+G", args.out / "noise" / kernel)
        with open_runtime(case) as runtime:
            from .native_runner import timing_lock
            transformed = runtime.engine.apply(runtime.root_state,
                submission(runtime.root_state, parallel_actions(runtime.root_state, kernel)))
            _must(transformed.status == "CERTIFIED", "noise probe parallel schedule did not certify")
            build = runtime.build(transformed.state)
            _must(hasattr(build, "intact") and build.intact(), "noise probe build is unavailable")
            for threads in (1, 4):
                rows, blocks = [], []
                with timing_lock(runtime.lock):
                    verified = runtime.b.measure.verify(build.path, True, 47011, configured=threads)
                    _must(verified.get("status") == "VALID" and verified.get("library_sha256") == build.key.artifact.so_sha256,
                          "noise probe independent verification not VALID")
                    for block in range(5):
                        samples = []
                        for index in range(15):
                            row = runtime.b.measure.read("noise", (build.path, build.key.artifact.so_sha256, True, threads),
                                                         "warmup" if index < 5 else "measured", block, index)
                            rows.append(row)
                            intervals.append((row["kernel_start_unix"], row["kernel_end_unix"]))
                            if index >= 5:
                                samples.append(row["ms"])
                        blocks.append(samples)
                raw_path = case.out / f"noise-{threads}T.json"
                _write(raw_path, dict(rows=rows, verification=verified))
                evidence[f"{kernel}/{threads}T"] = dict(repeat_of_medians(blocks),
                    raw_file=str(raw_path), raw_sha256=sha(raw_path))
    ordered = sorted(intervals)
    _must(all(end > start > 0 for start, end in ordered) and
          all(a[1] <= b[0] for a, b in zip(ordered, ordered[1:])), "noise probe timing intervals overlap")
    return dict(groups=evidence, physical_timer_calls=len(intervals), interval_overlap_count=0)


def validate_model_run(run):
    posts = run.get("ledger", {}).get("http_post")
    _must(type(posts) is int and 1 <= posts <= 6, "smoke POST budget must be 1..6")
    receipts = [receipt for row in run["history"] for receipt in row.get("transport_receipts", [])]
    _must(len(receipts) == posts, "smoke transport receipt count differs from physical POST ledger")
    successful = [receipt for receipt in receipts if receipt.get("status") == "OK"]
    _must(bool(successful), "no successful real model protocol response")
    for receipt in successful:
        request, response = receipt.get("raw_request"), receipt.get("raw_response")
        _must(isinstance(request, dict) and isinstance(response, dict), "missing raw model POST exchange")
        _must(all(type(response.get("usage", {}).get(key)) is int for key in ("prompt_tokens", "completion_tokens")),
              "model POST lacks accountable usage")
        if run["arm"] != "A+":
            wire = json.loads(request["messages"][1]["content"].split("\n\n", 1)[1])
            roles = [role["id"] for group in wire["SCOPE_GROUPS"] for role in group["roles"]]
            _must(roles and all(re.fullmatch(r"@S\d+\.[A-Za-z0-9_.-]+(?:~[2-9][0-9]*)?", role) for role in roles),
                  "real service request did not use the short role protocol")
            _must(not re.search(r"[a-f0-9]{64}", json.dumps(wire)), "internal state digest leaked into wire protocol")
    return dict(arm=run["arm"], kernel=run["kernel"], posts=posts, successful_posts=len(successful))


def _legal_receipt(value):
    if isinstance(value, dict):
        if value.get("operation") == "legality" and value.get("legality") is True and value.get("isl_ast"):
            return True
        return any(_legal_receipt(item) for item in value.values())
    return isinstance(value, list) and any(_legal_receipt(item) for item in value)


def validate_native_run(run):
    ledger = run["ledger"]
    _must(ledger.get("certified_transition", 0) > 0 and ledger.get("native_legality_calls", 0) > 0
          and any(_legal_receipt(row.get("transition")) for row in run["history"]),
          "every smoke arm/workload must execute accepted actual native certification")
    return dict(arm=run["arm"], kernel=run["kernel"], native_legality_calls=ledger["native_legality_calls"])


def validate_bve_run(run):
    _must(all(run["ledger"].get(name, 0) > 0 for name in "BVE"), "every smoke arm/workload needs physical BVE")
    rows = [row for row in run["history"] if (row.get("validation") or {}).get("validation_status") == "VALID"
            and (row.get("measurement") or {}).get("measurement_status") in ("CONFIRMED", "UNCONFIRMED")]
    _must(rows and all(len(row["measurement"].get("paired_blocks", [])) >= 3 for row in rows),
          "smoke BVE lacks VALID independent verification and measured pairs")
    return dict(arm=run["arm"], kernel=run["kernel"], physical={k: run["ledger"][k] for k in "BVE"})


def validate_final_run(run):
    from .stage1d_environment import sha
    final = run.get("final_result") or {}
    _must(final.get("status") == "PASS" and final.get("finalization_status") == "CONFIRMED"
          and type(final.get("final_confirmed_speedup")) in (int, float)
          and math.isfinite(final["final_confirmed_speedup"]) and final["final_confirmed_speedup"] > 0
          and all(isinstance(final.get(name + "_confirmation"), dict) for name in ("baseline", "selected")),
          "every smoke arm/workload requires complete independent Finalizer PASS")
    _must(type(final.get("search_seed")) is int and final.get("independent_validation_seed") == final["search_seed"] + 47000,
          "Finalizer confirmation lacks its independent validation seed")
    for name in ("baseline", "selected"):
        _must(sha(final[name + "_path"]) == final[name + "_sha256"], "Finalizer selected ELF changed")
        proof = final[name + "_confirmation"]
        _must(proof.get("validation_status") == "VALID" and proof.get("measurement_status") == "CONFIRMED"
              and proof.get("noise_flagged") is False and len(proof.get("paired_blocks", [])) >= 5,
              "Finalizer confirmation lacks independently verified timing pairs")
        for reference, identity in (("validation_ref", "validation_sha256"),
                                    ("measurement_ref", "paired_raw_sha256"),
                                    ("measurement_record_ref", "measurement_record_sha256")):
            _must(sha(proof[reference]) == proof[identity], "Finalizer confirmation file digest differs")
        verification = json.loads(Path(proof["validation_ref"]).read_bytes())
        _must(verification.get("status") == "VALID" and verification.get("seed") == final["independent_validation_seed"]
              and verification.get("library_sha256") == final[name + "_sha256"], "Finalizer independent verification differs")
    return final


def smoke_checks(args, *, open_runtime=None, execute_run=None, tokenizer=None):
    from .messages import load_tokenizer
    if execute_run is None:
        bootstrap_protocol(args.snapshot)
        from .runner import execute
        execute_run = execute
    open_runtime = open_runtime or _native_open
    runs = []
    error = None
    try:
        tokenizer = tokenizer or load_tokenizer(args.tokenizer)
        for case in smoke_plan(args):
            with open_runtime(case) as runtime:
                # No send callback: WindowedPost performs the live protocol POST.
                controller = execute_run(case, runtime, tokenizer)
                run = dict(kernel=case.kernel, arm=case.arm, history=controller.history,
                           ledger=controller.ledger, final_result=getattr(controller, "final_result", None),
                           run_directory=str(case.out), initial_analysis_requests=0)
                runs.append(run)
                for validate in (validate_model_run, validate_native_run, validate_bve_run, validate_final_run):
                    validate(run)
    except Exception as exc:
        error = dict(error_type=type(exc).__name__, error=str(exc))
    _write(args.out / "smoke-runs.json", dict(runs=runs, error=error, maximum_total_posts=36))
    def all_runs(validate):
        validated = [validate(run) for run in runs]
        if len(runs) != 6:
            raise Unavailable("six smoke runs not completed: " + str(error))
        return dict(runs=validated, maximum_posts_per_run=6, initial_analysis_requests=0)
    return {gate: observe(lambda validate=validate: all_runs(validate)) for gate, validate in (
        ("real_model_post", validate_model_run), ("native_certification_all_arms", validate_native_run),
        ("real_bve_all_arms", validate_bve_run), ("finalizer", validate_final_run))}
