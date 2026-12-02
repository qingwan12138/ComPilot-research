"""Offline acceptance orchestration: no model service or native compiler is opened."""
import importlib
import json
from pathlib import Path

import pytest


def api():
    name = "phase2_g.stage1d_acceptance"
    assert importlib.util.find_spec(name), "Stage1D executable gate module is missing"
    return importlib.import_module(name)


def manifest_api():
    name = "phase2_g.stage1d_manifest"
    assert importlib.util.find_spec(name), "Stage2A frozen manifest module is missing"
    return importlib.import_module(name)


class Adapter:
    """A local adapter exercises staging, merging and gating without external work."""
    def __init__(self):
        self.calls = []
        self.provenance = {"code_sha256": "a" * 64, "environment_sha256": "b" * 64,
                           "contract_sha256": "c" * 64, "mode": "mock"}

    def identity(self):
        return self.provenance.copy()

    def run_stage(self, stage):
        self.calls.append(stage)
        return {key: api().checked({"observation": key, "physical_samples": [1, 2, 3]})
                for key in api().STAGE_GATES[stage]}


def test_full_orchestration_has_exact_ten_gates_and_no_launch(tmp_path):
    mod, adapter = api(), Adapter()
    result = mod.accept(tmp_path, "all", adapter)
    assert adapter.calls == [0, 1, 2]
    assert set(result["gates"]) == set(mod.HARD_GATES)
    assert len(result["gates"]) == 10
    assert result["status"] == "PASS" and mod.exit_code(result) == 0
    assert result["stage2a_started"] is False
    assert result["eligible_for_stage2a"] is False, "Mocks can never authorize real Stage2A"
    assert json.loads((tmp_path / "stage1d-gate.json").read_text()) == result


@pytest.mark.parametrize("index", range(10))
@pytest.mark.parametrize("bad", ["FAIL", "UNKNOWN", "MISSING", "MALFORMED"])
def test_every_required_gate_is_fail_closed(tmp_path, index, bad):
    mod = api()
    result = mod.accept(tmp_path, "all", Adapter())
    key = mod.HARD_GATES[index]
    if bad == "MISSING":
        del result["gates"][key]
    elif bad == "MALFORMED":
        result["gates"][key] = {"status": "PASS"}
    else:
        result["gates"][key]["status"] = bad
    assert mod.exit_code(result) != 0


def test_failed_stage_stops_later_work_and_keeps_unknown(tmp_path):
    mod, adapter = api(), Adapter()
    original = adapter.run_stage
    def failed(stage):
        rows = original(stage)
        rows["environment_fingerprint"] = mod.checked({"cpu": "wrong"}, "FAIL")
        return rows
    adapter.run_stage = failed
    result = mod.accept(tmp_path, "all", adapter)
    assert adapter.calls == [0]
    assert result["gates"]["real_model_post"]["status"] == "UNKNOWN"
    assert mod.exit_code(result) != 0


def test_segmented_stages_merge_only_matching_provenance(tmp_path):
    mod, adapter = api(), Adapter()
    for stage in (0, 1, 2):
        result = mod.accept(tmp_path, str(stage), adapter)
    assert result["status"] == "PASS"
    adapter.provenance["code_sha256"] = "d" * 64
    with pytest.raises(ValueError, match="provenance"):
        mod.accept(tmp_path, "merge", adapter)


def test_stage_two_needs_previous_success_and_tampering_is_detected(tmp_path):
    mod, adapter = api(), Adapter()
    result = mod.accept(tmp_path, "2", adapter)
    assert mod.exit_code(result) != 0 and not adapter.calls
    mod.accept(tmp_path, "0", adapter)
    segment = tmp_path / "stage1d-0.json"
    raw = json.loads(segment.read_text())
    raw["gates"]["linux_flock"]["evidence"]["fabricated"] = True
    segment.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="digest|evidence"):
        mod.accept(tmp_path, "1", adapter)


def test_mock_and_real_segments_cannot_mix(tmp_path):
    mod, adapter = api(), Adapter()
    mod.accept(tmp_path, "0", adapter)
    adapter.provenance["mode"] = "real"
    with pytest.raises(ValueError, match="provenance"):
        mod.accept(tmp_path, "1", adapter)


def test_segment_merge_rechecks_physical_evidence_files(tmp_path):
    mod, adapter = api(), Adapter()
    original = adapter.run_stage
    def with_file(stage):
        folder = tmp_path / {0: "noise", 1: "fixed", 2: "smoke"}[stage]
        folder.mkdir(exist_ok=True)
        (folder / "evidence.json").write_text('{"measured":3}')
        return original(stage)
    adapter.run_stage = with_file
    mod.accept(tmp_path, "all", adapter)
    (tmp_path / "noise/evidence.json").write_text('{"measured":30}')
    with pytest.raises(ValueError, match="artifact|evidence"):
        mod.accept(tmp_path, "merge", adapter)


@pytest.mark.parametrize("bad", [None, [], True, "PASS"])
def test_malformed_gate_container_returns_nonzero(bad):
    assert api().exit_code({"gates": bad}) != 0


def test_busy_cli_does_not_overwrite_active_run_gate(tmp_path, monkeypatch):
    mod = api()
    assert hasattr(mod, "exclusive_acceptance"), "CLI acceptance process lock is missing"
    directory = tmp_path / "out"
    directory.mkdir()
    gate = directory / "stage1d-gate.json"
    gate.write_text("active-run-evidence")
    def busy(_):
        raise mod.AcceptanceBusy("another acceptance process holds the lock")
    monkeypatch.setattr(mod, "exclusive_acceptance", busy)
    code = mod.main(["--stage", "all", "--out", str(directory), "--snapshot", str(tmp_path / "snapshot"),
                     "--pilot", str(tmp_path / "pilot"), "--tokenizer", str(tmp_path / "tokenizer")])
    assert code != 0 and gate.read_text() == "active-run-evidence"


def test_cli_failure_receipt_is_written_before_releasing_lock(tmp_path, monkeypatch):
    from contextlib import contextmanager
    mod = api()
    held = []
    @contextmanager
    def locked(_):
        held.append(True)
        try:
            yield
        finally:
            held.pop()
    monkeypatch.setattr(mod, "exclusive_acceptance", locked)
    def unavailable(_):
        raise mod.Unavailable("missing physical native inputs")
    monkeypatch.setattr(mod.RealAdapter, "identity", unavailable)
    original = mod._write
    def write(path, value):
        assert held, "failure gate was written outside the acceptance process lock"
        original(path, value)
    monkeypatch.setattr(mod, "_write", write)
    assert mod.main(["--stage", "all", "--out", str(tmp_path / "out"), "--snapshot", str(tmp_path / "snapshot"),
                     "--pilot", str(tmp_path / "pilot"), "--tokenizer", str(tmp_path / "tokenizer")]) != 0


def test_manifest_has_exact_paired_cells_budgets_and_stable_order(tmp_path):
    mod = manifest_api()
    value = mod.make_manifest()
    assert value == mod.make_manifest()
    assert value["version"] == "stage2a-v1"
    assert value["initial_analysis_requests"] == 0
    assert value["total_http_post_cap"] == 900
    assert len(value["runs"]) == 30
    expected = {(w, s, a) for w in ("gemm", "3mm") for s in (11, 23, 37, 53, 71)
                for a in ("A+", "A+G", "D+G")}
    assert {(r["kernel"], r["seed"], r["arm"]) for r in value["runs"]} == expected
    for offset in range(0, 30, 3):
        block = value["runs"][offset:offset + 3]
        assert len({(r["kernel"], r["seed"]) for r in block}) == 1
        assert all(r["size"] == "MEDIUM" and r["budget_axis"] == "T" and
                   r["budget_limit"] == 30 and r["initial_analysis_requests"] == 0 for r in block)
    assert value["halt_on_any_gate_failure"] and value["halt_on_hardware_anomaly"]
    dest = tmp_path / "manifest.json"
    mod.freeze_manifest(dest)
    assert mod.load_manifest(dest) == value
    dest.write_text("{}")
    with pytest.raises(ValueError, match="frozen|digest"):
        mod.freeze_manifest(dest)


def test_committed_manifest_matches_frozen_algorithm():
    mod = manifest_api()
    path = Path(__file__).resolve().parents[1] / "stage2a_manifest.frozen.json"
    assert mod.load_manifest(path) == mod.make_manifest()


def test_native_and_environment_default_adapters_are_not_pass_booleans():
    mod = api()
    assert callable(mod.RealAdapter.run_stage)
    assert callable(mod.RealAdapter.identity)


def environment_api():
    name = "phase2_g.stage1d_environment"
    assert importlib.util.find_spec(name), "Real Linux environment probes are missing"
    return importlib.import_module(name)


def test_cpu_contract_distinguishes_actual_hardware_from_old_profile():
    mod = environment_api()
    hardware = dict(cpu_models=["Intel(R) Xeon(R) 6982P-C"], arch="x86_64",
                    driver_affinity=[1, 3, 5, 7], caches=[dict(level=1, size="48K", shared="0,1")],
                    online_cpus=list(range(8)), machine_id="host", flags=["avx", "sse4_1"],
                    physical_cores={str(i): [0, i // 2] for i in range(8)},
                    l3_bytes=504 * 1024 * 1024)
    result = mod.check_hardware(hardware, {"cpu_model": "Intel(R) Xeon(R) Gold 6430"})
    assert result["frozen_profile_differences"]["cpu_model"]["actual"] == hardware["cpu_models"]
    hardware["cpu_models"] = ["Intel(R) Xeon(R) Gold 6430"]
    with pytest.raises(ValueError, match="6982P"):
        mod.check_hardware(hardware, {})


@pytest.mark.parametrize("samples", [[1, 100, 1], [], [0, 1, 1], [float("nan"), 1, 1]])
def test_noise_probe_rejects_unusable_or_noisy_samples(samples):
    mod = environment_api()
    with pytest.raises(ValueError, match="noise|samples"):
        mod.noise_summary(samples, .05)


def test_noise_probe_accepts_stable_independent_samples():
    mod = environment_api()
    result = mod.noise_summary([1.0, 1.01, .99, 1.0, 1.0], .05)
    assert result["cv"] < .05 and len(result["samples_seconds"]) == 5


def test_repeat_of_medians_uses_fifty_raw_samples_and_strict_limits():
    mod = environment_api()
    blocks = [[1.0] * 10 for _ in range(5)]
    result = mod.repeat_of_medians(blocks)
    assert result["raw_count"] == 50 and result["block_medians"] == [1.] * 5
    blocks[0][0:5] = [.9] * 5
    blocks[0][5:10] = [1.1] * 5
    blocks[1] = blocks[0].copy()
    # Block medians are all 1, but the raw IQR is wide.
    blocks[2] = blocks[0].copy()
    with pytest.raises(ValueError, match="IQR"):
        mod.repeat_of_medians(blocks)
    with pytest.raises(ValueError, match="50|5.*10"):
        mod.repeat_of_medians([[1.] * 5] * 5)


def test_model_receipt_requires_current_nonce_and_actual_gpu_hashes(tmp_path):
    mod = environment_api()
    with pytest.raises(api().Unavailable, match="GPU|receipt"):
        mod.check_gpu_receipt(None, {}, "current", {})
    receipt = tmp_path / "gpu.json"
    receipt.write_text(json.dumps({"status": "PASS", "nonce": "current"}))
    with pytest.raises(ValueError, match="receipt|fingerprint"):
        mod.check_gpu_receipt(receipt, {}, "current", {})


def test_flock_check_never_passes_on_non_linux(tmp_path, monkeypatch):
    mod = environment_api()
    monkeypatch.setattr(mod.sys, "platform", "win32")
    with pytest.raises(api().Unavailable):
        mod.flock_check(tmp_path)


def test_linux_flock_independent_process_contention_and_release(tmp_path):
    import sys
    if sys.platform != "linux":
        pytest.skip("physical independent-process flock requires Linux")
    proof = environment_api().flock_check(tmp_path)
    assert proof["contending_returncode"] == 73 and proof["released_returncode"] == 0
    assert proof["holder_pid"] != proof["contender_pid"]


def native_api():
    name = "phase2_g.stage1d_native_checks"
    assert importlib.util.find_spec(name), "Executable native acceptance checks are missing"
    return importlib.import_module(name)


def test_smoke_matrix_is_exact_and_each_limit_is_six(tmp_path):
    from types import SimpleNamespace
    mod = native_api()
    args = SimpleNamespace(out=tmp_path, max_model_len=8192)
    runs = mod.smoke_plan(args)
    assert len(runs) == 6
    assert {(a.kernel, a.arm) for a in runs} == {(w, a) for w in ("gemm", "3mm")
                                               for a in ("A+", "A+G", "D+G")}
    assert all(a.budget_axis == "T" and a.budget_limit == 6 and a.seed == 11
               and a.size == "MEDIUM" and not a.resume for a in runs)
    assert len({a.out for a in runs}) == 6


def test_smoke_requires_native_and_bve_evidence_in_every_run():
    mod = native_api()
    with pytest.raises(ValueError, match="native|BVE"):
        mod.validate_native_run(dict(arm="A+", kernel="gemm", history=[], ledger={}))


def test_smoke_rejects_service_post_overrun_and_missing_raw_exchange():
    mod = native_api()
    for row in (dict(arm="A+G", kernel="gemm", ledger={"http_post": 7}, history=[]),
                dict(arm="A+G", kernel="gemm", ledger={"http_post": 1}, history=[{}])):
        with pytest.raises(ValueError, match="POST|transport|protocol"):
            mod.validate_model_run(row)
