"""Independent, bounded MEDIUM performance probe. Default: offline plan only.

No model transport or online controller. Existing framework/archives are inputs.
Native execution requires --execute-native and a fresh external output directory.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import itertools
import json
import math
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[2]
SANDBOX = REPO / "m3m4-sandbox"
sys.path.insert(0, str(SANDBOX))
from scripts import stage2b1_native_recovery as recovery

read, write, sha, require = recovery.read, recovery.write, recovery.sha, recovery.require
VERSION = "performance-potential-r1-v1"
SEED = 101


def stable(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def cost_delta(before, after):
    values = {k: after[k] - v for k, v in before.items()}
    require(all(v >= 0 for v in values.values()), "cost counter moved backwards")
    return values


class Budget:
    def __init__(self, initial=16, local=8):
        require(initial == 16 and local == 8, "fixed 16+8 attempt limits")
        self.limits = dict(initial=initial, local=local)
        self.used = dict(initial=0, local=0)

    def charge(self, phase):
        require(self.used[phase] < self.limits[phase], "attempt budget exhausted")
        self.used[phase] += 1


def factors(extent):
    require(type(extent) is int and extent >= 2, "finite integer loop extent >=2 required")
    divisors = set()
    for n in range(1, math.isqrt(extent) + 1):
        if extent % n == 0:
            divisors.update((n, extent // n))
    divisors.update(1 << i for i in range(1, extent.bit_length()) if (1 << i) <= extent)
    return sorted(n for n in divisors if 2 <= n <= extent)


def factor_grid(extent):
    domain = factors(extent)
    return [min(domain, key=lambda n: (abs(math.log(n) - target), n))
            for target in (math.log(2) + i / 3 * math.log(extent / 2) for i in range(4))]


def regions(state):
    groups = {}
    for receiver, block in sorted(state.tree.items()):
        for name, spec in sorted(block.items()):
            root = spec["levels"][0]
            require(root["parent"] is None, "not a native outer loop")
            key = (tuple(root["node_id"]), tuple(sorted(root["members"])))
            if key not in groups:
                groups[key] = dict(receiver=receiver, computation=name, node_id=root["node_id"],
                    members=sorted(root["members"]), bounds=[root.get("lower"), root.get("upper")])
    return list(groups.values())


def descriptor(action, parameters=()):
    return dict(receiver=action.comp, operation=action.op, levels=list(action.levels),
                parameters=list(parameters), affected=list(action.affected))


def action_for(state, desc):
    return state.candidate(desc["receiver"], desc["operation"], tuple(desc["levels"]))


def request_for(state, descriptions):
    rows = []
    for desc in descriptions:
        action = action_for(state, desc)
        action.render(desc["parameters"])
        rows.append(dict(affordance_id=action.action_id, axes=list(action.loop_ids), parameters=desc["parameters"]))
    return dict(state_id=state.state_id, state_version=state.version, actions=rows)


def candidate(state, actions, phase, ordinal):
    rendered = [action_for(state, d).render(d["parameters"]) for d in actions]
    return dict(id=f"{phase}-{ordinal:02d}", phase=phase, base_state_id=state.state_id,
                actions=actions, schedule=[*state.prefix, *rendered])


def all_outer(state):
    return [descriptor(state.candidate(r["receiver"], "Parallelize", (0,))) for r in regions(state)]


def extent_for(state, action, level):
    entries = [s["levels"][level] for s in state.tree[action.comp].values()]
    extents = {n["upper"] - n["lower"] for n in entries
               if type(n.get("upper")) is int and type(n.get("lower")) is int}
    require(len(extents) == 1 and len(entries) > 0, "ambiguous/static bounds missing")
    return extents.pop()


def gemm_candidates(state):
    actions = [a for a in state.enumerate_actions() if a.op == "Tile2D" and min(a.levels) > 0]
    require(actions, "no inner Tile2D action certified by G2")
    action = sorted(actions, key=lambda a: (-max(a.levels), a.comp, a.levels))[0]
    grids = [factor_grid(extent_for(state, action, level)) for level in action.levels]
    return [candidate(state, [descriptor(action, pair)], "initial", i)
            for i, pair in enumerate(itertools.product(*grids), 1)]


def region_candidates(state):
    from phase2_g.transition import _resolve
    domains = []
    for region in regions(state):
        choices = [None]
        for level in (0, 1):
            try:
                choices.append(descriptor(state.candidate(region["receiver"], "Parallelize", (level,))))
            except ValueError:
                pass
        domains.append(choices)
    options = []
    for combination in itertools.product(*domains):
        chosen = [a for a in combination if a is not None]
        if not 1 <= len(chosen) <= 3:
            continue
        # Pure structural check; all generated options are retained in the plan metadata.
        try:
            _resolve(state, request_for(state, chosen))
        except ValueError:
            continue
        options.append(chosen)
    outer = sorted([a for a in options if all(d["levels"] == [0] for d in a)],
                   key=lambda a: (len(a), [d["receiver"] for d in a]))
    mixed = sorted([a for a in options if any(d["levels"] != [0] for d in a)], key=stable)
    selected = (outer + mixed)[:16]
    require(len(selected) == 16, "fewer than 16 supported combinations; stop for explicit design review")
    return [candidate(state, a, "initial", i) for i, a in enumerate(selected, 1)]


def local_candidates(state):
    groups = defaultdict(list)
    for action in state.enumerate_actions():
        if action.op not in {"Unroll", "Interchange", "Tile2D"}:
            continue
        try:
            if action.op == "Unroll":
                parameters = [(n,) for n in factors(extent_for(state, action, action.levels[0])) if n <= 8]
            elif action.op == "Tile2D":
                parameters = list(itertools.product(*[
                    sorted(set(factor_grid(extent_for(state, action, level))[1:3])) for level in action.levels]))
            else:
                parameters = [()]
            for params in parameters:
                action.render(params)
                groups[(action.op, tuple(action.affected))].append(descriptor(action, params))
        except ValueError:
            continue
    # Fixed fair interleave across operation and native ownership group; no score/history input.
    queues = [sorted(values, key=stable) for _, values in sorted(groups.items())]
    pool = [item for layer in itertools.zip_longest(*queues) for item in layer if item is not None]
    return [candidate(state, [a], "local", i) for i, a in enumerate(pool[:8], 1)], pool


def historical_match(schedule, history):
    return history.get(tuple(schedule), [])


def reusable_history(matches):
    # Reuse verified search evidence too; retain its weaker evidence level.
    # The declared grid anchor is independently confirmed, not rediscovered.
    return [m for m in matches if m.get("measurements") or m.get("independent_finalizer", {}).get("status") == "PASS"]


def search_best(rows):
    valid = [r for r in rows if r.get("status") == "MEASURED" and
             type(r.get("search_speedup")) in (float, int) and math.isfinite(r["search_speedup"]) and r["search_speedup"] > 0]
    return max(valid, key=lambda r: r["search_speedup"], default=None)


def is_historical_measurement(row):
    measurement = row.get("measurement") or {}
    return measurement.get("validation_status") == "VALID" and measurement.get("measurement_status") == "CONFIRMED"


def load_history(root):
    from phase2_g.state import State
    datasets = {}
    for kernel in ("gemm", "3mm"):
        rows, states, index = [], {}, defaultdict(list)
        folders = sorted((root / "runs").glob(f"*-{kernel}-MEDIUM-*"))
        for folder in folders:
            checkpoint = folder / "controller/state.json"
            data = read(checkpoint)
            checkpoint_sha = sha(checkpoint)
            result = read(folder / "native/run/finalization/result.json")
            require(result["status"] == "PASS", "historical finalizer not PASS")
            for node, raw in data["states"].items():
                parsed = State.from_dict(raw)
                states.setdefault(tuple(parsed.prefix), parsed)
                matches = [h for h in data["history"] if h.get("child_id") == node]
                measured = [h for h in matches if is_historical_measurement(h)]
                if measured:
                    record = dict(source=folder.name+":"+node,
                        checkpoint=checkpoint.relative_to(root).as_posix(), checkpoint_sha256=checkpoint_sha,
                        state_id=parsed.state_id, canonical=parsed.receipt["canonical"],
                        measurements=[h["measurement"] for h in measured], current_native_status="UNKNOWN")
                    if list(parsed.prefix) == result["selected_schedule"]:
                        record["independent_finalizer"] = dict(status="PASS", final_confirmed_speedup=result["final_confirmed_speedup"],
                            reference=f"runs/{folder.name}/native/run/finalization/result.json",
                            sha256=sha(folder / "native/run/finalization/result.json"))
                    index[tuple(parsed.prefix)].append(record)
            s = State.from_dict(data["states"][data["incumbent"]])
            rows.append(dict(run=folder.name, arm=folder.name.rsplit("-", 1)[1],
                schedule=list(s.prefix), canonical=s.receipt["canonical"],
                speedup=result["final_confirmed_speedup"], elf_sha256=result["selected_sha256"],
                evidence=f"runs/{folder.name}/native/run/finalization/result.json",
                evidence_sha256=sha(folder / "native/run/finalization/result.json")))
        aplus = max((r for r in rows if r["arm"] == "A+"), key=lambda r:r["speedup"])
        positives = ([r for r in rows if "-s71-" in r["run"] and r["arm"] != "A+"] if kernel == "gemm"
                     else [max((r for r in rows if r["arm"] != "A+"), key=lambda r:r["speedup"])])
        root_state = states[()]
        skeleton = [action_for(root_state, d).render(d["parameters"]) for d in all_outer(root_state)]
        require(tuple(skeleton) in states, "no archived exact all-outer skeleton to inspect offline")
        datasets[kernel] = dict(root=root_state, skeleton=states[tuple(skeleton)], history=dict(index),
            controls=[dict(aplus, role="historical_aplus_best"),
                      *[dict(r, role="positive_"+r["run"]) for r in positives]],
            unique_prefixes=len(states), all_states=states)
    return datasets


def make_plan(datasets):
    from phase2_g.transition import _resolve
    kernels = {}
    for kernel, data in datasets.items():
        base = data["skeleton"] if kernel == "gemm" else data["root"]
        rows = gemm_candidates(base) if kernel == "gemm" else region_candidates(base)
        for row in rows:
            request = request_for(base, row["actions"])
            checked = _resolve(base, request)
            row["offline_g2"] = dict(status="PASS", batch_and_preconditions="PASS", request=request,
                resolved=[dict(action=a.to_dict(), parameters=list(f)) for a, f in checked])
            row["historical_matches"] = historical_match(row["schedule"], data["history"])
            row["reuse_eligible"] = bool(reusable_history(row["historical_matches"]))
            row["native_status"] = "UNKNOWN"
        historical_grid = [r for r in rows if r["historical_matches"]]
        anchor = max(historical_grid, key=lambda r:max(m["paired_speedup"]
            for h in r["historical_matches"] for m in h["measurements"]), default=None)
        controls = list(data["controls"])
        if anchor is not None and not any(anchor["schedule"] == c["schedule"]
                for c in [*controls, dict(schedule=list(data["skeleton"].prefix))]):
            controls.append(dict(role="historical_grid_anchor", schedule=anchor["schedule"],
                historical_matches=anchor["historical_matches"], justification=
                "current independent confirmation of known grid point; no rediscovery credit, no generator input"))
        kernels[kernel] = dict(regions=regions(data["root"]), root_state=data["root"].to_dict(),
            skeleton=data["skeleton"].to_dict(), historical_unique_prefixes=data["unique_prefixes"],
            controls=controls, candidates=rows, initial_slots=len(rows),
            historical_reusable_slots=sum(r["reuse_eligible"] for r in rows),
            historical_search_covered_slots=sum(bool(r["historical_matches"]) for r in rows),
            maximum_local_slots=8, local_selection="current measured initial winner, skeleton and declared historical grid anchor; ties retain first",
            generation_inputs="certified tree, legal action menu, static bounds only")
    return dict(schema=VERSION, seed=SEED, size="MEDIUM", kernels=kernels,
                http_requests=0, local_native_performance="UNKNOWN", model_used=False)


def historical_audit(root, datasets):
    """Extract existing evidence, never turn it into new native observations."""
    selected = {
        "29-gemm-MEDIUM-s71-A+G": (1, 2, 3, 5),
        "30-gemm-MEDIUM-s71-D+G": (1, 20, 24, 29),
        "03-3mm-MEDIUM-s37-D+G": (1, 3, 4, 9, 10, 18),
    }
    traces = []
    for run, rounds in selected.items():
        path = root / "runs" / run / "controller/state.json"
        checkpoint = read(path)
        for number in rounds:
            node = f"r{number}"
            record = next(h for h in checkpoint["history"] if h.get("child_id") == node)
            state = checkpoint["states"][node]
            traces.append(dict(id=run+":"+node, schedule=state["prefix"], state_id=state["state_id"],
                canonical=state["receipt"]["canonical"], source=path.relative_to(root).as_posix(),
                source_sha256=sha(path), historical_receipt=record, historical_search_speedup=record["measurement"]["paired_speedup"],
                evidence_type="historical_search_receipt; not a new independent finalization"))
    paths = ["docs/ComPilot_研究可行性分析与候选模块设计_v1.1.md",
             "docs/ComPilot_微调前预实验执行协议_v1.1.md", "m3m4-sandbox/reports/design-m3-v0.9.md"]
    b1 = SANDBOX / "reports/stage2b1-native-recovery.json"
    native = read(b1)
    require(native["status"] == "PASS" and native["mode"] == "native", "Stage 2B.1 result not native PASS")
    return dict(m2=dict(status="DESIGN_AND_PAUSED_RECORDS_FOUND; COMPLETED_PARAMETER_POOL_NOT_FOUND_IN_INSPECTED_LOCAL_ASSETS",
        inspected_scope="current repository, local Downloads ComPilot reports, research workspace results",
        sources=[dict(path=p, sha256=sha(REPO/p)) for p in paths]), traces=traces,
        stage2b1=dict(source=b1.relative_to(REPO).as_posix(), sha256=sha(b1), status=native["status"],
            controls=[dict(id=g["id"], rows=[dict(role=c["role"], speedup=c["final_confirmed_speedup"],
                elf_sha256=c["elf_sha256"]) for c in g["controls"]]) for g in native["native_results"]]),
        historical_final_controls={k:d["controls"] for k,d in datasets.items()},
        interpretation="retrospective local evidence audit; no new performance measurements; no innovation claim")


def evaluate_product(runtime, state, row, folder, products=None):
    row.update(build_calls=0, verify_calls=0, measure_calls=0, build_seconds=0., verify_seconds=0., measure_seconds=0.)
    start = time.monotonic()
    row["build_calls"] += 1
    build = runtime.build(state)
    row["build_seconds"] = time.monotonic() - start
    if not hasattr(build, "intact"):
        row.update(status="COMPILE_REJECTED", build_failure=repr(build))
        return None
    require(build.intact(), "new ELF missing or changed")
    checksum = build.key.artifact.so_sha256
    row.update(elf_sha256=checksum, elf_path=str(build.path))
    if products is not None and checksum in products:
        row.update(status="ELF_DUPLICATE", duplicate_of=products[checksum][0]["id"])
        return build
    start = time.monotonic()
    row["verify_calls"] += 1
    verified = runtime.verify(build)
    row["verify_seconds"] = time.monotonic() - start
    row["validation"] = verified
    if verified.get("validation_status") != "VALID":
        row["status"] = "NUMERICAL_FAILURE"
        raise ValueError("candidate numerical verification failed; stop all experiments")
    start = time.monotonic()
    row["measure_calls"] += 1
    measured = runtime.measure(build, verified)
    row["measure_seconds"] = time.monotonic() - start
    row["measurement"] = measured
    row["status"] = "MEASURED" if measured.get("measurement_status") == "CONFIRMED" else "UNCONFIRMED"
    row["search_speedup"] = measured.get("paired_speedup")
    if products is not None:
        products[checksum] = (row, build, state)
    return build


def apply_candidate(runtime, base, row, folder):
    try:
        request = request_for(base, row["actions"])
    except ValueError as exc:
        row.update(status="G2_REJECTED", reason=str(exc))
        return None
    result = runtime.engine.apply(base, request)
    row.update(transition_status=result.status, transition_receipt=result.receipt)
    write(folder / "transition.json", dict(request=request, receipt=result.receipt, status=result.status))
    if result.status != "CERTIFIED":
        row.update(status=result.status)
        return None
    require(list(result.state.prefix) == row["schedule"], "candidate prefix changed")
    write(folder / "state.json", result.state.to_dict())
    row.update(canonical=result.state.receipt["canonical"], state_id=result.state.state_id)
    return result.state


def confirm(runtime, state, build, row, target):
    from phase2_g.finalizer import Finalizer
    from phase2_g.native_runner import timing_lock
    final = Finalizer(folder=target, baseline=runtime.baseline[0], selected=build,
        selected_schedule=state.prefix, selected_canonical=state.receipt["canonical"], search_seed=SEED,
        search_incumbent_speedup=row["search_speedup"], baseline_latency_ms=runtime.baseline[2]["latency_ms"],
        measurement=runtime.b.measure, timing_lock=lambda: timing_lock(runtime.lock)).run()
    row.update(finalizer=final, final_confirmed_speedup=final.get("final_confirmed_speedup"),
        raw_finalization=recovery.finalization_rows(target))
    return final


def run_kernel(kernel, data, args, result):
    from phase2_g.native_runner import open_native
    from phase2_stage1a.lexical import protocol
    folder = args.out / kernel
    folder.mkdir()
    native = SimpleNamespace(out=folder, snapshot=args.snapshot, pilot=args.pilot, kernel=kernel,
        size="MEDIUM", seed=SEED, arm="A+G", resume=False, run_id=VERSION+"-"+kernel,
        budget_axis="T", budget_limit=1, context_cap=8192)
    budget, products, canonicals, states, builds = Budget(), {}, {}, {}, {}
    result.update(status="RUNNING", controls=[], attempts=[])
    start = time.monotonic()
    with open_native(native) as runtime:
        try:
            require(runtime.root_state.tree == data["root"].tree, "fresh native root differs from archived workload")
            result["baseline_setup"] = dict(validation=runtime.baseline[1], measurement=runtime.baseline[2],
                elf_sha256=runtime.baseline[0].key.artifact.so_sha256)
            skeleton_row = candidate(runtime.root_state, all_outer(runtime.root_state), "control", 0)
            skeleton_folder = folder / "skeleton"
            skeleton_folder.mkdir()
            skeleton = apply_candidate(runtime, runtime.root_state, skeleton_row, skeleton_folder)
            require(skeleton is not None, "all-region outer parallel skeleton rejected")
            # A noisy environment invalidates all following comparisons; do not search before this check.
            noise_build = runtime.build(skeleton)
            require(hasattr(noise_build, "intact") and noise_build.intact(), "noise control build failed")
            result["noise"] = recovery.noise_gate(runtime, noise_build, folder, SEED)
            result["noise_control_build"] = dict(elf_sha256=noise_build.key.artifact.so_sha256, build_calls=1)
            control_defs = [dict(role="baseline", schedule=[]), dict(role="skeleton", schedule=list(skeleton.prefix)), *data["controls"]]
            for definition in control_defs:
                row = dict(id=definition["role"], definition=definition, schedule=definition["schedule"], status="RUNNING",
                    build_calls=0, verify_calls=0, measure_calls=0)
                result["controls"].append(row)
                before = runtime.engine.cost_snapshot()
                try:
                    existing = next((r for r in result["controls"][:-1] if r["schedule"] == row["schedule"]
                                     and r.get("finalizer", {}).get("status") == "PASS"), None)
                    if existing:
                        row.update(status="CONTROL_REUSE", reused_control=existing["id"],
                            canonical=existing["canonical"], elf_sha256=existing["elf_sha256"],
                            final_confirmed_speedup=existing["final_confirmed_speedup"],
                            current_confirmation_reference=existing["id"])
                        continue
                    if row["id"] == "baseline":
                        state, build = runtime.root_state, runtime.baseline[0]
                        row.update(status="MEASURED", search_speedup=1., elf_sha256=build.key.artifact.so_sha256)
                    else:
                        state = skeleton if row["id"] == "skeleton" else runtime.certify_complete(protocol.parse_reply("+".join(row["schedule"])))
                        build = evaluate_product(runtime, state, row, folder)
                        require(build is not None and row["status"] == "MEASURED", "control B/V/E unavailable")
                    row["canonical"] = state.receipt["canonical"]
                    write(folder / (row["id"]+"-state.json"), state.to_dict())
                    final = confirm(runtime, state, build, row, folder / "confirmations" / row["id"])
                    require(final["status"] == "PASS", "control Finalizer failed; stop")
                    canonicals.setdefault(row["canonical"], row["id"])
                    products.setdefault(row["elf_sha256"], (row, build, state))
                    states[row["id"]], builds[row["id"]] = state, build
                finally:
                    row["certification_costs"] = cost_delta(before, runtime.engine.cost_snapshot())
                    write(folder / (row["id"]+"-result.json"), row)
            result["setup_certification_costs"] = runtime.engine.cost_snapshot()
            initial_base = skeleton if kernel == "gemm" else runtime.root_state
            initial = gemm_candidates(initial_base) if kernel == "gemm" else region_candidates(initial_base)
            phase_inputs = [("initial", initial_base, initial)]
            for phase, base, candidates in phase_inputs:
                write(folder / (phase+"-locked-candidates.json"), candidates)
                for proposal in candidates:
                    budget.charge(phase)
                    row = dict(proposal, status="ATTEMPTED", build_calls=0, verify_calls=0, measure_calls=0)
                    row["discovery_origin"] = discovery_origin(row, result.get("initial_winner"))
                    result["attempts"].append(row)
                    dest = folder / row["id"]
                    dest.mkdir()
                    before, t0 = runtime.engine.cost_snapshot(), time.monotonic()
                    try:
                        old = historical_match(row["schedule"], data["history"])
                        row["historical_matches"] = old
                        if reusable_history(old):
                            row.update(status="HISTORICAL_REUSE", historical_matches=old, current_native_performance="UNKNOWN")
                            continue
                        state = apply_candidate(runtime, base, row, dest)
                        if state is None:
                            continue
                        if row["canonical"] in canonicals:
                            row.update(status="CANONICAL_DUPLICATE", duplicate_of=canonicals[row["canonical"]])
                            continue
                        build = evaluate_product(runtime, state, row, dest, products)
                        if build is not None:
                            states[row["id"]], builds[row["id"]] = state, build
                        canonicals[row["canonical"]] = row["id"]
                    finally:
                        row.update(wall_seconds=time.monotonic()-t0,
                            certification_costs=cost_delta(before, runtime.engine.cost_snapshot()))
                        write(dest / "result.json", row)
                        print(kernel, row["id"], row["status"], row.get("search_speedup", "UNKNOWN"), flush=True)
                if phase == "initial":
                    # Historical champion controls are excluded from search selection.
                    selectable = [r for r in result["controls"] if r["id"] in {"skeleton", "historical_grid_anchor"}] + result["attempts"]
                    winner = search_best(selectable)
                    require(winner is not None, "no measured initial winner")
                    result["initial_winner"] = winner["id"]
                    local, pool = local_candidates(states[winner["id"]])
                    write(folder / "local-full-pool.json", pool)
                    phase_inputs.append(("local", states[winner["id"]], local))
            selectable = [r for r in result["controls"] if r["id"] in {"skeleton", "historical_grid_anchor"}] + result["attempts"]
            winner = search_best(selectable)
            result["overall_winner"] = winner["id"]
            result["discovery_origin"] = discovery_origin(winner, result["initial_winner"])
            # Lock both choices before independent confirmation. Never replace a failed winner.
            result["locked_winners"] = list(dict.fromkeys([result["initial_winner"], result["overall_winner"]]))
            write(folder / "locked-winners.json", result["locked_winners"])
            for selected in result["locked_winners"]:
                row = next(r for r in selectable if r["id"] == selected)
                if "finalizer" not in row:
                    final = confirm(runtime, states[selected], builds[selected], row, folder / "confirmations" / selected)
                    check_finalizer(final, result, selected)
            result["status"] = "COMPLETE"
        finally:
            result.update(budget_used=budget.used, total_certification_costs=runtime.engine.cost_snapshot(),
                process_wall_seconds=time.monotonic()-start,
                attempt_statuses=dict(Counter(r["status"] for r in result["attempts"])))
            write(folder / "kernel-result.json", result)


class FinalizerFailed(ValueError):
    pass


def check_finalizer(final, result, selected):
    if final.get("status") != "PASS":
        result.update(status="FINALIZER_FAILED", failed_finalizer=selected)
        raise FinalizerFailed("Finalizer failed: " + selected)


def discovery_origin(row, parent=None):
    if row.get("phase") == "local":
        return "HISTORY_ANCHORED_LOCAL_IMPROVEMENT" if parent in {"historical_grid_anchor", "skeleton"} else "INDEPENDENT_SEARCH_LOCAL_IMPROVEMENT"
    return "INDEPENDENT_SEARCH" if row.get("phase") == "initial" else "HISTORICAL_CONTROL"


def render(report):
    lines = ["# 独立低成本性能潜力探索 R1", "", f"状态：{report['status']}；新原生执行：{report['native_executed']}；HTTP/LLM：0。", "",
        "本轮以真实性能为目标，不宣称创新；冻结正式框架和原始归档作为只读输入。", "",
        "| 算子 | 初始槽 | 历史复用槽 | 本轮独立终验 |", "|---|---:|---:|---|"]
    for name, plan in report.get("plan", {}).get("kernels", {}).items():
        native = report.get("kernels", {}).get(name, {})
        winner = next((r for r in native.get("attempts", [])+native.get("controls", []) if r["id"] == native.get("overall_winner")), {})
        lines.append(f"| {name} | {plan['initial_slots']} | {plan['historical_reusable_slots']} | {winner.get('final_confirmed_speedup', 'UNKNOWN')} |")
    if not report["native_executed"]:
        lines += ["", "原生性能、G3、编译、数值验对与新 Finalizer 均为 UNKNOWN。离线候选生成成功不代表真实性能验证成功。"]
    audit = report.get("historical_audit", {})
    if audit:
        lines += ["", "## 现有证据能回答什么", "",
            "本地 M2 检查仅找到方案、预算与暂停记录，未找到已完成的原始参数搜索池；这是对所检查目录的结论，不代表其他归档不存在。", "",
            "| 历史回合 | 调度前缀 | 历史搜索加速比 |", "|---|---|---:|"]
        for row in audit["traces"]:
            lines.append(f"| {row['id']} | `{' + '.join(row['schedule'])}` | {row['historical_search_speedup']:.6f}× |")
        lines += ["", "上述均为旧的搜索期配对回执，不能冒充本轮测量或独立终验。原始 checkpoint 路径、SHA-256、状态 ID 与完整回执在 JSON 的 historical_audit 中。", "",
            "GEMM：D+G/seed71 r20 在外层并行上仅加一次 Tile2D 即达 3.320906×；随后初始化 Unroll 的 r24 为 3.324549×，当前记录不支持把主要收益归于 Unroll。另一路单次 Tile 为 1.467522×、连续两次 Tile 为 3.434915×，说明结构与参数交互不能从一次好点外推。", "",
            "3mm：D+G/seed37 的两区域并行为 1.984061×，补齐三个区域为 3.641866×，再加局部 Unroll 为 4.018150×（终验 4.002512×）。全区域并行的重要性已有充分证据，局部变异有正向案例，但同轨迹另外的 Tile/Reverse 并未提高性能。", "",
            "历史 A+ 最好独立终验：GEMM 1.324392×，3mm 3.640683×。Stage 2B.1 已确认 3mm 全区域 L0 并行约 3.6×，恢复候选与 A+ 的 ELF 相同；不重复证明恢复，不称为新性能发现。", "",
            "## 本轮有限候选与缺失证据", "",
            "GEMM 的静态边界为 240×220；由统一因子规则得到 [2,10,48,240] × [2,10,44,220]，共 16 点。第 6 点自然覆盖旧 r20 的 (10,10)，没有将冠军参数传入生成器。其余 15 点原生合法性与性能仍 UNKNOWN，不能把覆盖一个旧好点称为成功率 1/16，也不能称为盲测复现。", "",
            "3mm 自动发现 3 个原生区域，选出 7 个非空 L0 子集和 9 个包含 L1 的组合。16 个槽中 7 个有精确前缀的历史有效测量，直接引用而不补跑；其中两种 L1 组合已有明显慢化证据。其余 9 个组合仍待原生验证。32 个初始候选均通过离线冻结 G2/前置条件/批次检查，G3 不由此推断。", "",
            "各算子最多 8 个局部变异，须在取得本轮初始阶段实测后生成，不提前用历史冠军代替实测赢家。为区分参数收益，GEMM 的已知网格好点单列同机终验对照；其复验成本明确登记，不占用额外新候选、不获新发现记分。", "",
            "值得下一步验证的是：边界驱动参数实例化能否在多个网格点稳定超过 A+；区域覆盖之后的小范围变异是否有重复可得的增益。是否接入在线框架应等这些实测，当前只支持继续小预算探索。"]
    for name, native in report.get("kernels", {}).items():
        lines += ["", f"## {name}", "", "发现来源：`"+native.get("discovery_origin", "UNKNOWN")+"`；HISTORY_ANCHORED_LOCAL_IMPROVEMENT 表示历史骨架/已知好点上的局部改进，不计独立发现。", "", "| 类别/ID | 状态 | 搜索倍数 | 独立终验倍数 |", "|---|---|---:|---:|"]
        for row in native.get("controls", []) + native.get("attempts", []):
            lines.append(f"| {row['id']} | {row['status']} | {row.get('search_speedup','UNKNOWN')} | {row.get('final_confirmed_speedup','UNKNOWN')} |")
        lines += ["", "全部尝试分布：`"+json.dumps(native.get("attempt_statuses", {}), ensure_ascii=False)+"`。",
                  "认证物理成本：`"+json.dumps(native.get("total_certification_costs", {}))+"`。"]
    lines += ["", "历史结果仅用于证据复用和预定阳性对照，不输入参数生成。历史复用不进入本轮计时排名；初始/局部候选、认证失败、重复及编译失败均占预算槽。",
        "本轮原始配对样本、完整状态/原生回执、ELF、逐项成本及冻结输入前后指纹见同目录 JSON 与 evidence-inventory.json。",
        "单轮小预算只给出指定范围内的命中情况；不能据此声称跨任务鲁棒性。相对 A+ 的微小点估计差异不等于显著提升。"]
    lines += ["", "借鉴范围：[Reasoning Compiler](https://arxiv.org/html/2506.01374v1) 的提议/应用分工、[Ansor](https://arxiv.org/abs/2006.06762) 的分层空间、[LOOPer](https://arxiv.org/abs/2403.11522) 对多循环巢的覆盖。本轮没有复现它们的 LLM、Cost Model 或树搜索，也不声称新的原创模块。"]
    if report.get("error"):
        lines += ["", "停止原因："+report["error"]]
    return "\n".join(lines)+"\n"


def main(argv=None):
    process_start = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute-native", action="store_true")
    parser.add_argument("--root", type=Path, default=REPO.parent / "CP2A-eed7d67")
    parser.add_argument("--archive", type=Path, default=REPO.parent / "ComPilot-Stage2A-eed7d67-20261202/compilot-stage2a-eed7d67-20261202.tar.gz")
    parser.add_argument("--snapshot", type=Path, default=REPO)
    parser.add_argument("--pilot", type=Path, default=SANDBOX / "pilot-c9i-multiseed")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.minimum_free_gib = 3.
    for name in ("root", "archive", "snapshot", "pilot"):
        setattr(args, name, getattr(args, name).resolve())
    args.out = recovery.check_workspace(args.out, [REPO, args.root, args.archive, args.snapshot, args.pilot])
    require(args.out.parent.is_dir(), "output parent must already exist; create it before running the isolated script")
    require(not args.execute_native or sys.platform == "linux", "native run requires Linux CPU")
    protected = read(SANDBOX / "reports/stage2a-g2-119-replay.json")["integrity"]["protected_input_sha256"]
    for name, checksum in protected.items():
        require(recovery.frozen_sha_matches((REPO / name).read_bytes(), checksum), "frozen source changed: "+name)
    tracked = subprocess.check_output(["git", "-C", str(REPO), "ls-files", "-z"]).decode().split("\0")
    hashes = {name: sha(REPO / name) for name in tracked if name and (REPO / name).is_file()}
    recovery.bootstrap(args.snapshot)
    from scripts.replay_g2_119_offline import archive_check
    before = archive_check(args.root, args.archive)
    data = load_history(args.root)
    plan = make_plan(data)
    audit = historical_audit(args.root, data)
    sys.addaudithook(recovery.ExecutionFence(args.out, [], execute_native=args.execute_native))
    args.out.mkdir(parents=True)
    report = dict(schema=VERSION, status="RUNNING", native_executed=False, http_requests=0,
        script_sha256=sha(Path(__file__)), plan=plan, historical_audit=audit, archive_before=before, kernels={},
        execution_policy="offline by default; native branch requires --execute-native", platform=sys.platform)
    write(args.out / "locked-plan.json", plan)
    failed = False
    try:
        if args.execute_native:
            report["native_executed"] = True
            report["environment"] = recovery.native_preflight(args, args.root)
            for kernel in ("gemm", "3mm"):
                result = {}
                report["kernels"][kernel] = result
                run_kernel(kernel, dict(data[kernel], controls=plan["kernels"][kernel]["controls"]), args, result)
            report["status"] = "COMPLETE"
        else:
            report["status"] = "DRY_RUN_PASS"
    except Exception as error:
        failed = True
        report.update(status="FINALIZER_FAILED" if isinstance(error, FinalizerFailed) else "FAIL", error=type(error).__name__+": "+str(error))
    finally:
        try:
            require(before == archive_check(args.root, args.archive), "original archive changed")
            require(hashes == {name: sha(REPO / name) for name in hashes}, "tracked code/report changed")
            if report.get("environment"):
                from phase2_g.stage1d_environment import frozen_input_identity
                require(frozen_input_identity(args) == report["environment"]["inputs"], "native inputs changed")
            report["original_inputs_unchanged"] = True
        except Exception as error:
            failed = True
            report.update(status="FAIL", integrity_error=str(error), original_inputs_unchanged=False)
        report["process_wall_seconds"] = time.monotonic() - process_start
        write(args.out / "performance-potential-r1.json", report)
        (args.out / "performance-potential-r1.md").write_text(render(report), encoding="utf8")
        write(args.out / "evidence-inventory.json", recovery.inventory(args.out))
    print(report["status"], "HTTP=0", "inputs_unchanged="+str(report.get("original_inputs_unchanged")), flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
