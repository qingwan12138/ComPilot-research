"""Offline recovery/selection/isolation tests; no native compiler, timing or LLM."""
from copy import deepcopy
from contextlib import contextmanager, nullcontext
import hashlib
import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts import stage2b1_native_recovery as recovery


@pytest.fixture(scope="module")
def plan():
    root = Path(__file__).resolve().parents[2].parent / "CP2A-eed7d67"
    if not root.is_dir():
        pytest.skip("sealed Stage 2A archive is not installed locally")
    return recovery.prepare_plan(root, recovery.read(recovery.REPLAY))


def test_exact_parent_identity_and_wire_roles(plan):
    assert [(c["seed"], c["parent_node"], c["wire_serial"]) for c in plan["cases"]] == [(11, "r16", 6), (23, "r3", 2)]
    assert [c["historical_parent"]["state_id"] for c in plan["cases"]] == [
        "state-4b03caecbbbb2cd9a2e464a2d7773f2cf3d86ab6ee51754b4c6948d2f2ddd8a7",
        "state-abe36802f83510641707e48c868f866bdef6a48448e79354f685cb0c4849ac2e"]
    assert [c["historical_parent"]["version"] for c in plan["cases"]] == [2, 1]
    for case in plan["cases"]:
        assert case["mapped_submission"]["deltas"] == [f"comp04.Parallelize(@S{case['wire_serial']}.comp04.i_1)"]
        assert len(case["controls"][-1]["schedule"]) == 3
        assert case["restoration"]["history_length"] == case["round"] - 1


def test_all_five_controls_preserved_including_duplicate_winners(plan):
    for case in plan["cases"]:
        assert [c["role"] for c in case["controls"]] == list(recovery.CONTROL_ROLES)
        base, parent, winner, aplus, restored = case["controls"]
        assert base["schedule"] == []
        assert parent["schedule"] == winner["schedule"]
        assert winner["same_schedule_as"] == ["parent"]
        assert aplus["source_run"].endswith(f"s{case['seed']}-A+")
        assert aplus["schedule"] == [f"comp{i:02}.Parallelize(L0)" for i in (0, 2, 4)]
        assert restored["native_status"] == restored["final_confirmed_speedup"] == "UNKNOWN"
        assert restored["historical_elf_sha256"] is None


def test_tampered_mapping_rejected_before_runtime():
    root = recovery.REPO.parent / "CP2A-eed7d67"
    if not root.is_dir():
        pytest.skip("sealed archive unavailable")
    data = recovery.read(recovery.REPLAY)
    row = next(r for r in data["proposals"] if r["id"] == recovery.CASES[0]["id"])
    row["mapped_submission"]["deltas"] = ["comp04.Parallelize(@S0.comp04.i_1)"]
    with pytest.raises(ValueError, match="mapped"):
        recovery.prepare_plan(root, data)


@pytest.mark.parametrize("which", ["archive", "repo", "snapshot", "pilot"])
def test_work_directory_cannot_overlap_inputs(tmp_path, which):
    paths = {key: tmp_path / key for key in ("archive", "repo", "snapshot", "pilot")}
    with pytest.raises(ValueError, match="overlap"):
        recovery.check_workspace(paths[which] / "new-output", list(paths.values()))
    with pytest.raises(ValueError, match="overlap"):
        recovery.check_workspace(tmp_path, list(paths.values()))


def test_existing_workspace_rejected(tmp_path):
    with pytest.raises(ValueError, match="already exists"):
        recovery.check_workspace(tmp_path, [])


@pytest.mark.parametrize("native", [False, True])
def test_fence_denies_archive_writes_and_network(tmp_path, native):
    work, sealed = tmp_path / "work", tmp_path / "sealed"
    fence = recovery.ExecutionFence(work, [], execute_native=native)
    fence("open", (str(work / "receipts.json"), "w", 0))
    with pytest.raises(PermissionError):
        fence("open", (str(sealed / "state.json"), "w", 0))
    with pytest.raises(PermissionError):
        fence("os.rename", (str(work / "a"), str(sealed / "b"), -1, -1))
    with pytest.raises(PermissionError):
        fence("socket.connect", (object(), ("127.0.0.1", 17604)))
    if not native:
        with pytest.raises(PermissionError):
            fence("subprocess.Popen", ("clang", ["clang", "input.cc"], None, None))


def test_fresh_contract_bridge_preserves_exact_historical_tree(plan):
    from phase2_g.state import State
    case = plan["cases"][0]
    old = State.from_dict(case["historical_parent"])
    new = State.issued("current-machine-contract", 1, old.tree, old.receipt,
                       prefix=old.prefix, base_state_id="current-root")
    bridge = recovery.check_bridge(case, new)
    assert bridge["historical_state_id"] == old.state_id
    assert bridge["current_state_id"] == new.state_id != old.state_id
    assert bridge["same_tree"] and bridge["same_issued_wire_roles"]
    changed = deepcopy(case)
    changed["historical_parent"]["prefix"] = []
    with pytest.raises(ValueError):
        recovery.check_bridge(changed, new)


def test_g3_failure_stops_before_build(plan, tmp_path):
    from phase2_g.state import State
    case = plan["cases"][0]
    parent = State.from_dict(case["historical_parent"])
    runtime = SimpleNamespace(
        root_state=State.from_dict(case["historical_root"]),
        certify_complete=Mock(return_value=parent),
        engine=Mock(), binder=Mock(), build=Mock())
    runtime.binder.cost_snapshot.return_value = {}
    runtime.engine.cost_snapshot.return_value = {}
    runtime.engine.apply.return_value = SimpleNamespace(status="CERTIFICATION_REJECTED",
        receipt={"transition_status": "CERTIFICATION_REJECTED", "rolled_back": True}, state=parent)
    with pytest.raises(ValueError, match="G3"):
        recovery.certify_recovered(case, runtime, tmp_path)
    runtime.build.assert_not_called()
    assert (tmp_path / "g3-recovered.json").is_file()


def test_dry_plan_never_claims_native_success(plan):
    assert plan["mode"] == "dry-run" and plan["native_executed"] is False
    assert plan["http_requests"] == 0
    assert len(plan["cases"]) == 2
    assert all(c["kernel"] == "3mm" and c["size"] == "MEDIUM" for c in plan["cases"])
    assert all(r["native_status"] == "UNKNOWN" for c in plan["cases"] for r in c["controls"])


def test_frozen_blobs_allow_only_git_line_ending_conversion():
    lf, crlf = b"original\n", b"original\r\n"
    assert recovery.frozen_sha_matches(crlf, hashlib.sha256(lf).hexdigest())
    assert recovery.frozen_sha_matches(crlf, hashlib.sha256(crlf).hexdigest())
    assert not recovery.frozen_sha_matches(b"changed\n", hashlib.sha256(lf).hexdigest())


def test_report_directory_cannot_write_frozen_snapshot(tmp_path):
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    with pytest.raises(ValueError, match="overlap"):
        recovery.check_reports(snapshot, [snapshot])


@pytest.mark.parametrize("change", ["unchanged", "hash", "missing", "added", "renamed"])
def test_library_preflight_retains_full_historical_path_identity(plan, tmp_path, monkeypatch, change):
    from phase2_g import stage1d_environment as env, native_runner
    original = recovery.read(recovery.REPO.parent / "CP2A-eed7d67/accepted-stage1d-gate.json")
    gate = original["gates"]["environment_fingerprint"]["evidence"]
    libraries = deepcopy(gate["libraries"])
    duplicates = [n for n in libraries if Path(n).name == "libtiramisu_auto_scheduler.so"]
    assert len(duplicates) == 2 and len({libraries[n] for n in duplicates}) == 2
    if change == "hash":
        libraries[duplicates[0]] = "0" * 64
    elif change == "missing":
        del libraries[duplicates[0]]
    elif change == "added":
        libraries["/unexpected/libextra.so"] = "1" * 64
    elif change == "renamed":
        libraries["/unexpected/libtiramisu_auto_scheduler.so"] = libraries.pop(duplicates[0])
    args = SimpleNamespace(snapshot=tmp_path / "snapshot", pilot=tmp_path / "pilot",
                           out=tmp_path / "output", minimum_free_gib=3)
    args.out.mkdir()
    archive = tmp_path / "archive"
    recovery.write(archive / "accepted-stage1d-gate.json", original)
    recovery.write(args.snapshot / "target_profile.yaml", {"target_profile": {}})
    recovery.write(args.pilot / "native-work/execution_profile.yaml", {"execution_profile": gate["execution_profile"]})
    monkeypatch.setattr(recovery.sys, "platform", "linux")
    monkeypatch.setattr(native_runner, "PINNED_NATIVE_SOURCES", {})
    monkeypatch.setattr(recovery, "sha", lambda p: gate["actual_target"]["observer_source_sha256"])
    monkeypatch.setattr(env, "hardware", lambda: {})
    monkeypatch.setattr(env, "check_hardware", lambda *a: {})
    monkeypatch.setattr(env, "library_identity", lambda a: libraries)
    monkeypatch.setattr(env, "frozen_input_identity", lambda a: {})
    monkeypatch.setattr(env, "toolchain_identity", lambda a: {})
    monkeypatch.setattr(native_runner, "provisioned_case", lambda *a: {})
    monkeypatch.setattr(env, "flock_check", lambda *a, **k: {})
    probe = Mock(return_value={"status": "PASS"})
    monkeypatch.setattr(recovery, "target_probe_3mm", probe)
    if change == "unchanged":
        result = recovery.native_preflight(args, archive)
        assert result["status"] == "PASS" and result["libraries"] == gate["libraries"]
        probe.assert_called_once()
    else:
        with pytest.raises(ValueError, match="native library fingerprints differ"):
            recovery.native_preflight(args, archive)
        probe.assert_not_called()


def test_native_cleanup_checks_directory_fd_and_symlink_entry(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    fence = recovery.ExecutionFence(work, [], execute_native=True)
    monkeypatch.setattr(recovery.sys, "platform", "linux")
    monkeypatch.setattr(os, "readlink", lambda p: str(work))
    fence("os.remove", ("wrapper", 42))
    with pytest.raises(PermissionError):
        fence("os.remove", ("../sealed", 42))
    # Model resolve() following the frozen Backend's wrapper -> /bin/true.
    original_resolve = Path.resolve
    monkeypatch.setattr(Path, "resolve", lambda p, **kw:
        tmp_path / "outside" if p.name == "wrapper" else original_resolve(p, **kw))
    fence("os.remove", (str(work / "wrapper"), -1))
    with pytest.raises(PermissionError):
        fence("open", (str(work / "wrapper"), "w", 0))


@pytest.mark.parametrize("case_index", [0, 1])
@pytest.mark.parametrize("fail_finalizer", [False, True])
def test_fixed_cohort_uses_real_frozen_finalizer_with_mock_physics(plan, tmp_path, monkeypatch, case_index, fail_finalizer):
    """Exercise orchestration + real Finalizer, replacing only native physics and hardware."""
    from phase2_g import native_runner
    from phase2_g.state import State
    path = Path(__file__).with_name("test_stage1d_finalizer.py")
    spec = importlib.util.spec_from_file_location("recovery_finalizer_fixture", path)
    fixture_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture_module)
    fixture = fixture_module.FinalizerTests()
    fixture.setUp()
    case = plan["cases"][case_index]
    recovered_state = State.issued("current-contract", 2, State.from_dict(case["historical_parent"]).tree,
        dict(operation="legality", legality=True, isl_ast="MOCK_ONLY", schedule="MOCK_ONLY", canonical="MOCK_ONLY"),
        prefix=case["controls"][-1]["schedule"], base_state_id="parent")
    runtime = SimpleNamespace(lock=tmp_path / "timing.lock", engine=Mock())
    runtime.engine.cost_snapshot.return_value = dict(g3_binder_calls=1)
    runtime.engine.apply.return_value = SimpleNamespace(status="CERTIFIED", state=recovered_state, receipt={"status": "CERTIFIED"})
    runtime.root_state = State.from_dict(case["historical_root"])

    def certify(proposal):
        item = next(i for i in case["controls"] if i.get("historical_state") and
                    i["schedule"] == [a.render() for a in proposal.actions])
        old = State.from_dict(item["historical_state"])
        return State.issued("current-contract", 1, old.tree, old.receipt, prefix=old.prefix, base_state_id="root")

    runtime.certify_complete = Mock(side_effect=certify)
    runtime.build = Mock(side_effect=lambda state: fixture.product(recovery.digest(list(state.prefix)), True))
    runtime.verify = Mock(return_value={"validation_status": "VALID"})
    runtime.measure = Mock(return_value={"paired_speedup": 1.5, "latency_ms": 4.0, "blocks": 3})

    @contextmanager
    def open_mock(args):
        # NativeRuntime constructs this frozen configuration even without a controller.
        from m3_search.controller import Config
        Config(run_id=args.run_id, seed=args.seed, budget_axis=args.budget_axis,
               budget_limit=args.budget_limit, context_cap=args.context_cap)
        folder = args.out / "native/run"
        folder.mkdir(parents=True)
        fixture.root = folder / "artifacts"
        fixture.root.mkdir()
        baseline = fixture.product("baseline", False)
        runtime.baseline = (baseline, {"validation_status": "VALID"}, {"latency_ms": 4.0})
        runtime.b = SimpleNamespace(run=folder, measure=fixture.measure)
        recovery.write(folder / "stage1d-native.json", case["archived_native_environment"])
        if fail_finalizer:
            fixture.measure.verify.side_effect = lambda *a, **kw: {"status": "INVALID"}
        yield runtime

    monkeypatch.setattr(native_runner, "open_native", open_mock)
    monkeypatch.setattr(native_runner, "timing_lock", lambda path: nullcontext())
    noise = Mock(return_value={"status": "PASS", "physical_calls_mocked": True})
    monkeypatch.setattr(recovery, "noise_gate", noise)
    result = {"id": case["id"]}
    args = SimpleNamespace(out=tmp_path, snapshot=tmp_path / "readonly", pilot=tmp_path / "pilot")
    try:
        if fail_finalizer:
            with pytest.raises(ValueError, match="Finalizer did not PASS"):
                recovery.run_group(case, args, result)
            assert result["controls"][0]["finalizer"]["status"] == "FAIL"
            fixture.measure.paired.assert_not_called()
            assert all("finalizer" not in r for r in result["controls"][1:])
        else:
            recovery.run_group(case, args, result)
            assert result["status"] == "PASS"
            assert len(result["controls"]) == 5
            assert fixture.measure.verify.call_count == fixture.measure.paired.call_count == 10
            for row in result["controls"]:
                assert row["finalizer"]["independent_validation_seed"] == case["seed"]+47000
                assert row["finalizer"]["status"] == "PASS"
                assert set(row["raw_timing"]) == {"baseline/times.jsonl", "selected/times.jsonl"}
            assert result["controls"][0]["final_confirmed_speedup"] == 1.0
            runtime.measure.assert_called()
        noise.assert_called_once()
        runtime.engine.apply.assert_called_once()
    finally:
        fixture.doCleanups()
