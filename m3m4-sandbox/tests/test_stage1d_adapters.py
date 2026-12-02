"""Exercise real acceptance adapters with local physical boundary fixtures."""
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import tarfile
from types import SimpleNamespace

import pytest

from phase2_g import stage1d_native_checks as native
from phase2_g import stage1d_environment as environment
from phase2_g.stage1d_acceptance import Unavailable
from phase2_g.stage1d_manifest import digest


def test_fixed_gemm_uses_real_controller_cache_and_checkpoint_without_http(tmp_path):
    from test_stage1a_cache import CacheTests
    from test_stage1bc_transition import base, prefix
    from m3_search.controller import Config
    from m3_search.keys import ArtifactCacheKey
    from m3_search.state import SearchNode
    from phase2_g.transition import Engine
    from phase2_stage1a.cache import Build
    archive = Path(__file__).resolve().parents[1] / "phase1-45-20261202/phase1-45runs-evidence.tar"
    with tarfile.open(archive) as outer:
        with outer.extractfile("bundles/gemm-MEDIUM-s53-A.tgz") as stream, tarfile.open(fileobj=stream) as bundle:
            raw = json.load(bundle.extractfile("gemm-MEDIUM-s53-A/p027/planner.json"))
    record = dict(steps=raw["bindings"], calls=raw["prefix_calls"])
    fixture = CacheTests()
    fixture.setUp()
    try:
        def build(state):
            blob = json.dumps(state.prefix).encode()
            path = tmp_path / hashlib.sha256(blob).hexdigest()
            path.write_bytes(blob)
            return Build(path, replace(fixture.key, artifact=ArtifactCacheKey(path.name)))
        def certify(state, dsl):
            assert dsl == record["steps"][len(state.prefix)]["action"]
            return prefix(record, len(state.prefix) + 1)
        runtime = SimpleNamespace(root_node=SearchNode("root", None, 0, "w", [], [], {}, {}, {}, "root"),
            root_state=base(record, 0), scope=fixture.scope, config=Config(run_id="run", seed=11), baseline=None,
            engine=Engine(certify), build=build, verify=lambda b: fixture.valid,
            measure=lambda b, v: fixture.confirmed)
        proof = native._fixed_gemm(SimpleNamespace(out=tmp_path), runtime)
        assert proof["cache"]["ledger"]["http_post"] == 0
        assert proof["cache"]["calls"] == {"B": 2, "V": 2, "E": 2}
        assert proof["cache"]["physical_certification"]["g3_binder_calls"] == 2
        assert proof["checkpoint"]["before_sha256"] == proof["checkpoint"]["after_sha256"]
        assert proof["scope"]["before"] == proof["scope"]["after"]
    finally:
        fixture.doCleanups()


def test_default_smoke_orchestration_executes_six_and_finalizes_each(tmp_path):
    from test_stage1d_finalizer import FinalizerTests
    fixture = FinalizerTests()
    fixture.setUp()
    calls = []
    args = SimpleNamespace(out=tmp_path, max_model_len=8192, tokenizer=tmp_path)
    @contextmanager
    def open_runtime(case):
        calls.append((case.arm, case.kernel, case.budget_limit))
        yield object()
    def execute(case, runtime, tokenizer):
        wire = {"SCOPE_GROUPS": [{"roles": [{"id": "@S0.comp00.i"}]}]}
        exchange = dict(status="OK", raw_request={"messages": [{}, {"content": "program\n\n" + json.dumps(wire)}]},
                        raw_response={"usage": {"prompt_tokens": 10, "completion_tokens": 10}})
        row = dict(transport_receipts=[exchange], transition={"operation": "legality", "legality": True, "isl_ast": "for i"},
                   validation={"validation_status": "VALID"}, measurement={"measurement_status": "CONFIRMED", "paired_blocks": [[4, 3]] * 3})
        final = fixture.finalizer(folder=case.out / "finalization").run()
        return SimpleNamespace(history=[row], ledger=dict(http_post=1, certified_transition=1,
                               native_legality_calls=1, B=1, V=1, E=1), final_result=final)
    try:
        rows = native.smoke_checks(args, open_runtime=open_runtime, execute_run=execute, tokenizer=object())
        assert len(calls) == 6 and all(limit == 6 for _, _, limit in calls)
        assert all(row["status"] == "PASS" for row in rows.values()), rows
    finally:
        fixture.doCleanups()


def test_smoke_halts_after_native_failure(tmp_path):
    args = SimpleNamespace(out=tmp_path, max_model_len=8192, tokenizer=tmp_path)
    count = []
    @contextmanager
    def missing(case):
        count.append(case.kernel)
        raise Unavailable("no compiler installed")
        yield
    result = native.smoke_checks(args, open_runtime=missing, execute_run=lambda *_: None, tokenizer=object())
    assert count == ["gemm"] and all(row["status"] == "UNKNOWN" for row in result.values())


def test_gpu_receipt_checks_fresh_nonce_without_cpu_weight_shards(tmp_path):
    from datetime import datetime, timezone
    profile = dict(revision=environment.MODEL_REVISION, weight_sha256={"model.safetensors": "a" * 64})
    service = dict(id="p0-qwen", root="/gpu/" + environment.MODEL_REVISION, max_model_len=8192)
    payload = dict(schema="gpu-model-fingerprint-v1", nonce="test-nonce", revision=profile["revision"],
                   weights=profile["weight_sha256"], service=service, gpu="NVIDIA RTX 4090, uuid",
                   collected_at=datetime.now(timezone.utc).isoformat(), machine_id="gpu-host", collector_sha256="b" * 64)
    path = tmp_path / "gpu.json"
    path.write_text(json.dumps(dict(payload, sha256=digest(payload))))
    assert environment.check_gpu_receipt(path, profile, "test-nonce", service)["weights"] == profile["weight_sha256"]
    with pytest.raises(ValueError, match="nonce"):
        environment.check_gpu_receipt(path, profile, "new-nonce", service)
    with pytest.raises(ValueError, match="service"):
        environment.check_gpu_receipt(path, profile, "test-nonce", dict(service, root="/other"))


def test_malformed_finalizer_pass_is_not_accepted():
    final = dict(status="PASS", finalization_status="CONFIRMED", final_confirmed_speedup=1.2,
                 baseline_confirmation=True, selected_confirmation=True)
    with pytest.raises(ValueError, match="Finalizer|confirmation"):
        native.validate_final_run(dict(final_result=final))


def test_bve_gate_accepts_real_success_after_rejected_and_stop_rounds():
    run = dict(arm="A+G", kernel="gemm", ledger=dict(B=2, V=1, E=1), history=[
        dict(status="COMPILE_REJECTED", validation=None, measurement=None),
        dict(status="CONFIRMED", validation=dict(validation_status="VALID"),
             measurement=dict(measurement_status="CONFIRMED", paired_blocks=[[4, 3]] * 3)),
        dict(status="STOP", validation=None, measurement=None)])
    assert native.validate_bve_run(run)["physical"] == run["ledger"]


def test_fixed_rollback_accounts_fault_injection_separately(tmp_path):
    # Archived VG is a boundary fixture; the real Engine still proves transactions.
    from test_stage1bc_transition import base, prefix
    from test_stage1a_cache import CacheTests
    from phase2_g.transition import Engine
    archive = Path(__file__).resolve().parents[1] / "phase1-45-20261202/phase1-45runs-evidence.tar"
    with tarfile.open(archive) as outer:
        with outer.extractfile("bundles/3mm-MEDIUM-s11-D.tgz") as stream, tarfile.open(fileobj=stream) as bundle:
            raw = json.load(bundle.extractfile("3mm-MEDIUM-s11-D/p015/vg.json"))
    fixture = CacheTests()
    fixture.setUp()
    class Binder:
        def __init__(self):
            self.calls = 0
        def __call__(self, state, dsl):
            self.calls += 1
            assert dsl == raw["steps"][len(state.prefix)]["action"]
            return prefix(raw, len(state.prefix) + 1)
        def cost_snapshot(self):
            return dict(g3_binder_calls=0, native_legality_calls=self.calls,
                        native_prefix_replay_steps=self.calls, state_cert_seconds=0.)
    binder = Binder()
    runtime = SimpleNamespace(root_state=base(raw, 3), engine=Engine(binder), binder=binder,
                              build=lambda state: fixture.art, verify=lambda b: fixture.valid,
                              measure=lambda b, v: fixture.confirmed)
    try:
        proof = native._fixed_3mm(SimpleNamespace(out=tmp_path), runtime)
        assert proof["fault_injection"]["step"] == 2
        assert proof["fault_injection"]["actual_binder_cost"]["native_legality_calls"] == 1
        assert proof["rollback"]["rolled_back"] and proof["injected_failure_step"] == 2
    finally:
        fixture.doCleanups()


def test_flock_uses_actual_native_global_and_pilot_locks(tmp_path, monkeypatch):
    import inspect
    from contextlib import contextmanager
    from phase2_g import native_runner
    assert "pilot_lock" in inspect.signature(environment.flock_check).parameters
    held = []
    pilot = tmp_path / "timing.lock"
    @contextmanager
    def timing_lock(path):
        assert path == pilot
        held.append(True)
        yield
        held.pop()
    calls = []
    def run(command, **kwargs):
        assert "open(sys.argv[1],'rb')" in command[2], "contenders must open frozen locks read-only"
        calls.append((command[-1], bool(held)))
        return SimpleNamespace(returncode=73 if held else 0, stdout="12345\n")
    monkeypatch.setattr(environment.sys, "platform", "linux")
    monkeypatch.setattr(native_runner, "timing_lock", timing_lock)
    monkeypatch.setattr(environment.subprocess, "run", run)
    proof = environment.flock_check(tmp_path, pilot_lock=pilot)
    assert len(proof["locks"]) == 2
    assert calls == [("/var/tmp/compilot-stage1d-timing.lock", True), (str(pilot), True),
                     ("/var/tmp/compilot-stage1d-timing.lock", False), (str(pilot), False)]


def test_same_path_compiler_change_rejects_segment_merge(tmp_path, monkeypatch):
    import yaml
    from phase2_g import stage1d_acceptance as gate
    assert hasattr(environment, "toolchain_identity"), "actual compiler bytes are not fingerprinted"
    compiler = tmp_path / "compiler"
    compiler.write_bytes(b"compiler-v1")
    snapshot = tmp_path / "snapshot"
    (snapshot / "configs").mkdir(parents=True)
    (snapshot / "configs/config.yaml").write_text(yaml.safe_dump({"env_vars": {"CC": str(compiler), "CXX": str(compiler)}}))
    monkeypatch.setattr(environment, "hardware", lambda: {"machine": "fixture"})
    monkeypatch.setattr(environment, "model_identity", lambda args: {"model": "fixture"})
    monkeypatch.setattr(environment, "library_identity", lambda args: {"library": "fixture"})
    monkeypatch.setattr(environment, "frozen_input_identity", lambda args: {"source": "fixture"})
    args = gate.parser().parse_args(["--stage", "0", "--out", str(tmp_path / "output"), "--snapshot", str(snapshot),
                                    "--pilot", str(tmp_path / "pilot"), "--tokenizer", str(tmp_path / "tokenizer")])
    adapter = SimpleNamespace(identity=lambda: environment.identity(args),
                              run_stage=lambda stage: {name: gate.checked({"local_fixture": name}) for name in gate.STAGE_GATES[stage]})
    before = adapter.identity()
    gate.accept(args.out, "0", adapter)
    compiler.write_bytes(b"compiler-v2-same-path")
    after = adapter.identity()
    assert before["code_sha256"] == after["code_sha256"]
    assert before["environment_sha256"] != after["environment_sha256"]
    with pytest.raises(ValueError, match="provenance"):
        gate.accept(args.out, "1", adapter)


def test_frozen_input_identity_covers_native_sources_and_observer():
    assert hasattr(environment, "FROZEN_SOURCES"), "actual frozen source content is not fingerprinted"
    for source in ("P0.5/evaluator/backend.py", "P0.5/evaluator/measure.py", "P0.5/planner/protocol.py",
                   "P0.6-final/vg/binding.py", "P0.6-final/vg/coordinates.py", "P0.6-final/vg/native_tree.py",
                   "P0.6-final/vg/split_proof.py", "P0.6-final/vg/ownership.py",
                   "P0.6-final/vg/coordinate_witness.cpp.in", "observed/halide_trace.cc"):
        assert source in environment.FROZEN_SOURCES


def test_noise_raw_reference_hashes_actual_file_bytes(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from phase2_g import native_runner
    monkeypatch.setattr(native_runner, "timing_lock", lambda path: nullcontext())
    monkeypatch.setattr(native, "parallel_actions", lambda state, kernel: [])
    monkeypatch.setattr(native, "submission", lambda state, actions: {})
    artifact = tmp_path / "elf-fixture"
    artifact.write_bytes(b"fixture")
    identity = hashlib.sha256(artifact.read_bytes()).hexdigest()
    product = SimpleNamespace(path=artifact, key=SimpleNamespace(artifact=SimpleNamespace(so_sha256=identity)), intact=lambda: True)
    calls = []
    def read(*args):
        calls.append(args)
        return dict(ms=1., kernel_start_unix=len(calls), kernel_end_unix=len(calls) + .5)
    runtime = SimpleNamespace(lock=tmp_path / "lock", root_state=object(),
        engine=SimpleNamespace(apply=lambda *_: SimpleNamespace(status="CERTIFIED", state=object())),
        build=lambda _: product, b=SimpleNamespace(measure=SimpleNamespace(read=read,
            verify=lambda *args, **kwargs: dict(status="VALID", library_sha256=identity))))
    @contextmanager
    def opened(case):
        case.out.mkdir(parents=True)
        yield runtime
    proof = native.noise_check(SimpleNamespace(out=tmp_path, max_model_len=8192), open_runtime=opened)
    assert proof["physical_timer_calls"] == 300
    for group in proof["groups"].values():
        assert group["raw_sha256"] == environment.sha(group["raw_file"])
