"""Independent experiment safety and candidate-generation regression tests."""
import copy
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/performance_potential_r1.py"
spec = importlib.util.spec_from_file_location("potential", SCRIPT)
potential = importlib.util.module_from_spec(spec)
spec.loader.exec_module(potential)


def test_tile_domain_uses_bounds_and_is_deterministic():
    assert potential.factor_grid(240) == potential.factor_grid(240)
    for extent in (3, 17, 220, 240, 511):
        values = potential.factor_grid(extent)
        assert len(values) == 4
        assert all(2 <= n <= extent for n in values)
        assert all(extent % n == 0 or n & (n - 1) == 0 for n in values)
    assert potential.factor_grid(220) != potential.factor_grid(240)
    with pytest.raises(ValueError):
        potential.factor_grid(1)


def fake_state(names=("a", "b", "c")):
    tree = {}
    for i, name in enumerate(names):
        for j in range(2):
            tree[f"comp{2*i+j:02d}"] = {name+str(j): {"levels": [dict(
                node_id=[name, 0], members=[name+"0", name+"1"], lower=0, upper=100,
                parent=None, level=0, role="axis")]}}
    return SimpleNamespace(tree=tree)


def test_regions_are_native_ownership_not_kernel_names():
    assert len(potential.regions(fake_state())) == 3
    renamed = potential.regions(fake_state(("p", "q", "r")))
    assert [x["receiver"] for x in renamed] == ["comp00", "comp02", "comp04"]
    assert all("AB" not in str(x) for x in renamed)
    # Alias receivers must not create six regions.
    assert all(len(x["members"]) == 2 for x in renamed)


def test_history_reuse_does_not_become_current_measurement():
    h = {("x",): [{"source": "old:r1", "speedup": 100}]}
    assert potential.historical_match(["x"], h) == h[("x",)]
    assert potential.historical_match(["y"], h) == []
    rows = [dict(status="HISTORICAL_REUSE", search_speedup=100),
            dict(status="MEASURED", search_speedup=2, id="new")]
    assert potential.search_best(rows)["id"] == "new"


def test_budget_charges_rejections_and_duplicates():
    budget = potential.Budget(initial=16, local=8)
    for _ in range(16):
        budget.charge("initial")
    with pytest.raises(ValueError):
        budget.charge("initial")
    for _ in range(8):
        budget.charge("local")
    with pytest.raises(ValueError):
        budget.charge("local")
    assert budget.used == {"initial": 16, "local": 8}


def test_cost_delta_retains_failed_physical_work():
    before = dict(native_legality_calls=2, state_cert_seconds=1.2)
    after = dict(native_legality_calls=7, state_cert_seconds=3.2)
    assert potential.cost_delta(before, after) == dict(native_legality_calls=5, state_cert_seconds=2.0)
    with pytest.raises(ValueError):
        potential.cost_delta(after, before)


def test_bad_or_missing_timing_is_not_ranked():
    assert potential.search_best([dict(status="COMPILE_REJECTED"),
        dict(status="UNCONFIRMED", search_speedup=999)]) is None


def test_null_archived_measurement_is_not_reusable():
    assert not potential.is_historical_measurement({"measurement": None})
    assert not potential.is_historical_measurement({})
    assert potential.is_historical_measurement({"measurement": {
        "validation_status": "VALID", "measurement_status": "CONFIRMED"}})


def test_no_model_or_controller_entry_points():
    text = SCRIPT.read_text(encoding="utf8")
    assert "import requests" not in text
    assert "Controller(" not in text
    assert "open_native" in text


def test_generation_signature_cannot_accept_champion_parameters():
    import inspect
    assert tuple(inspect.signature(potential.gemm_candidates).parameters) == ("state",)
    assert tuple(inspect.signature(potential.region_candidates).parameters) == ("state",)


def test_compile_failure_is_recorded_and_consumes_slot(tmp_path):
    class Engine:
        def cost_snapshot(self):
            return {"g3_binder_calls": 0, "native_legality_calls": 3,
                    "native_prefix_replay_steps": 1, "state_cert_seconds": .5}
    state = SimpleNamespace(prefix=("x",), receipt={"canonical": "canonical"},
        to_dict=lambda: {"state": "test"})
    runtime = SimpleNamespace(engine=Engine(), build=lambda state: SimpleNamespace(status="COMPILE_REJECTED"))
    row = {"id": "c01", "schedule": ["x"]}
    potential.evaluate_product(runtime, state, row, tmp_path)
    assert row["status"] == "COMPILE_REJECTED"
    assert row["build_calls"] == 1 and row["verify_calls"] == row["measure_calls"] == 0
    assert row["build_seconds"] >= 0


def test_report_does_not_claim_dry_run_native_success():
    report = dict(status="DRY_RUN_PASS", native_executed=False, kernels={}, http_requests=0)
    text = potential.render(report)
    assert "UNKNOWN" in text


def test_search_only_history_reused_without_claiming_final_confirmation():
    search = {"measurements": [{"paired_speedup": 10}]}
    final = {"independent_finalizer": {"status": "PASS"}}
    assert potential.reusable_history([search, final]) == [search, final]
    assert "independent_finalizer" not in search


@pytest.fixture(scope="module")
def archived_data():
    root = potential.REPO.parent / "CP2A-eed7d67"
    if not root.exists():
        pytest.skip("sealed local archive unavailable")
    return potential.load_history(root)


def test_real_archived_generation_and_frozen_g2(archived_data):
    plan = potential.make_plan(archived_data)
    assert {k: len(d["regions"]) for k, d in plan["kernels"].items()} == {"gemm": 1, "3mm": 3}
    for kernel, values in plan["kernels"].items():
        assert len(values["candidates"]) == 16
        assert all(r["offline_g2"]["status"] == "PASS" for r in values["candidates"])
        assert all(r["native_status"] == "UNKNOWN" for r in values["candidates"])
    assert plan["kernels"]["gemm"]["historical_search_covered_slots"] == 1
    assert plan["kernels"]["3mm"]["historical_reusable_slots"] == 7
    assert any(c["role"] == "historical_grid_anchor" for c in plan["kernels"]["gemm"]["controls"])


def test_mutations_respect_bound_and_budget(archived_data):
    from phase2_g.transition import _resolve
    for data in archived_data.values():
        state = data["skeleton"]
        candidates, pool = potential.local_candidates(state)
        assert 0 < len(candidates) <= 8 and len(pool) >= len(candidates)
        for row in candidates:
            assert len(row["actions"]) == 1
            assert row["schedule"][:-1] == list(state.prefix)
            assert _resolve(state, potential.request_for(state, row["actions"]))


def test_changed_historical_scores_cannot_change_proposals(archived_data):
    state = archived_data["gemm"]["skeleton"]
    expected = potential.gemm_candidates(state)
    copied = copy.deepcopy(archived_data["gemm"]["controls"])
    for row in copied:
        row["speedup"] = 1000000
        row["schedule"] = ["unknown"]
    assert potential.gemm_candidates(state) == expected


def test_output_fence_and_network_remain_closed(tmp_path):
    fence = potential.recovery.ExecutionFence(tmp_path / "out", [], execute_native=False)
    fence("open", (str(tmp_path / "out/a.json"), "w", 0))
    with pytest.raises(PermissionError):
        fence("open", (str(tmp_path / "archive/a.json"), "w", 0))
    with pytest.raises(PermissionError):
        fence("socket.connect", (None, ("127.0.0.1", 17604)))
    with pytest.raises(PermissionError):
        fence("subprocess.Popen", ("clang", [], None, None))


def test_new_winner_failed_finalizer_never_complete():
    result = {"status": "RUNNING"}
    with pytest.raises(potential.FinalizerFailed):
        potential.check_finalizer({"status": "FAIL", "receipt": "retained"}, result, "local-01")
        result["status"] = "COMPLETE"
    assert result == {"status": "FINALIZER_FAILED", "failed_finalizer": "local-01"}


def test_discovery_origin_history_anchor_separate():
    assert potential.discovery_origin({"phase": "local"}, "historical_grid_anchor") == "HISTORY_ANCHORED_LOCAL_IMPROVEMENT"
    assert potential.discovery_origin({"phase": "local"}, "initial-02") == "INDEPENDENT_SEARCH_LOCAL_IMPROVEMENT"
    assert potential.discovery_origin({"phase": "initial"}) == "INDEPENDENT_SEARCH"
