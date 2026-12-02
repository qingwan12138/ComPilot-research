"""Local-only orchestration tests; never contacts CPU/GPU services."""
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/launch_phase2.py"
spec = importlib.util.spec_from_file_location("phase2_launcher", SCRIPT)
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)
PROFILES = SCRIPT.parent.parent / "configs/phase2-launch-profiles.json"


def job(mode="stage1d"):
    profiles = json.loads(PROFILES.read_text(encoding="utf8"))
    return launcher.make_job(profiles, "clone4090", "8.136.215.49", "a" * 40,
                             "test-run", mode, "all" if mode == "stage1d" else None)


def test_plan_does_not_execute_remote_commands(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("plan must be offline"))
    plan = launcher.describe(job())
    assert plan["stage2a_started"] is False
    assert plan["commit"] == "a" * 40
    assert "native_acceptance" in plan["steps"]


@pytest.mark.parametrize("field,value", [("commit", "HEAD"), ("run_id", "../escape"),
                                        ("cpu_host", "-oProxyCommand=evil"), ("stage", "2a")])
def test_job_rejects_unsafe_or_unfrozen_inputs(field, value):
    args = dict(profile_name="clone4090", cpu_host="8.136.215.49", commit="a" * 40,
                run_id="one", mode="stage1d", stage="all")
    args[field] = value
    with pytest.raises(ValueError):
        launcher.make_job(json.loads(PROFILES.read_text(encoding="utf8")), **args)


def test_unconfigured_gpu_profile_cannot_connect():
    with pytest.raises(ValueError, match="disabled"):
        launcher.make_job(json.loads(PROFILES.read_text(encoding="utf8")), "gpu2", "8.136.215.49", "a" * 40,
                          "one", "gpu", None)


def test_cpu_mode_has_no_service_model_or_acceptance_steps():
    steps = launcher.describe(job("cpu"))["steps"]
    assert "restore_cpu" in steps
    assert not {"model_receipt", "native_acceptance", "gpu_service"}.intersection(steps)


@pytest.mark.parametrize("script", ["accept_phase2_stage1d.py", "run_phase2_stage1d.py", "orchestrate_stage2a.py", "phase2_g.runner"])
def test_cpu_busy_blocks_native_and_formal_experiment_scripts(tmp_path, script):
    process = tmp_path / "123"
    process.mkdir()
    (process / "cmdline").write_bytes(("python3\0/frozen/" + script + "\0").encode())
    with pytest.raises(ValueError, match="experiment"):
        launcher.cpu_busy(proc=tmp_path)
    with pytest.raises(ValueError, match="experiment"):
        exec(launcher.cpu_busy_probe(proc=tmp_path), {})


def test_gpu_mode_checks_cpu_before_model_activity():
    assert launcher.describe(job("gpu"))["steps"][0] == "cpu_idle"


def test_formal_experiment_blocks_all_following_launcher_steps(tmp_path):
    calls = []
    def action(step):
        calls.append(step)
        if step == "cpu_idle":
            raise ValueError("Stage2A experiment is active")
        pytest.fail("must not restore environment, touch service, or open tunnel")
    result = launcher.run_steps(job(), tmp_path, action)
    assert result["status"] == "FAIL" and calls == ["cpu_idle"]


def test_gpu_mode_does_not_restore_or_run_cpu():
    steps = launcher.describe(job("gpu"))["steps"]
    assert "gpu_service" in steps and "model_receipt" in steps
    assert "restore_cpu" not in steps and "native_acceptance" not in steps


def test_step_failure_stops_before_any_later_step(tmp_path):
    calls = []
    def action(name):
        calls.append(name)
        if name == "verify_weights":
            raise RuntimeError("missing shard")
        return {"ok": True}
    result = launcher.run_steps(job(), tmp_path, action)
    assert result["status"] == "FAIL"
    assert calls[-1] == "verify_weights"
    assert "gpu_service" not in calls and "native_acceptance" not in calls


def test_repeated_job_does_not_repeat_completed_or_failed_work(tmp_path):
    calls = []
    result = launcher.run_steps(job("cpu"), tmp_path, lambda name: calls.append(name) or {})
    assert result["status"] == "PASS"
    same = launcher.run_steps(job("cpu"), tmp_path, lambda name: pytest.fail("duplicate work"))
    assert same == result


def test_interrupted_step_is_not_automatically_repeated(tmp_path):
    item = job()
    (tmp_path / "state.json").write_text(json.dumps({"job_sha256": launcher.digest(item),
                                                   "status": "RUNNING", "steps": []}))
    with pytest.raises(ValueError, match="interrupted|running"):
        launcher.run_steps(item, tmp_path, lambda _: pytest.fail("may duplicate POST"))


def test_reused_run_id_with_changed_host_is_rejected(tmp_path):
    launcher.run_steps(job("cpu"), tmp_path, lambda _: {})
    changed = job("cpu")
    changed["cpu"]["host"] = "8.136.215.50"
    with pytest.raises(ValueError, match="identity"):
        launcher.run_steps(changed, tmp_path, lambda _: pytest.fail("identity changed"))


def test_existing_service_must_match_all_frozen_arguments():
    profile = job()["gpu"]
    cmd = [profile["venv"] + "/bin/python", "-B", "-m", "vllm.entrypoints.openai.api_server", "--host", "127.0.0.1",
           "--port", "17604", "--model", profile["weights"], "--served-model-name", "p0-qwen",
           "--dtype", "half", "--max-model-len", "8192", "--max-num-seqs", "8",
           "--gpu-memory-utilization", "0.87", "--enforce-eager", "--structured-outputs-config",
           '{"backend":"xgrammar","disable_fallback":true}']
    assert launcher.service_command_matches(cmd, profile)
    assert not launcher.service_command_matches(["/other/venv/bin/python", *cmd[1:]], profile)
    for suffix in (["--dtype", "bfloat16"], ["--dtype=bfloat16"], ["--quantization", "awq"]):
        assert not launcher.service_command_matches(cmd + suffix, profile)
    for flag, wrong in [("--max-model-len", "4096"), ("--dtype", "bfloat16"), ("--port", "8000")]:
        changed = list(cmd)
        changed[changed.index(flag) + 1] = wrong
        assert not launcher.service_command_matches(changed, profile)


def test_final_gate_failure_is_not_reported_as_success(tmp_path):
    def action(name):
        if name == "native_acceptance":
            raise RuntimeError("stage1d gate FAIL, exit=1")
        return {}
    result = launcher.run_steps(job(), tmp_path, action)
    assert result["status"] == "FAIL" and result["stage2a_started"] is False


def test_ssh_arguments_disable_implicit_forwards_and_require_known_host():
    command = launcher.ssh_command(job()["gpu"]["ssh"], ["python3", "/path with space/probe.py"])
    assert "ClearAllForwardings=yes" in command
    assert "StrictHostKeyChecking=yes" in command
    assert command[-1] == "python3 '/path with space/probe.py'"


def test_stage_zero_pass_still_preserves_whole_gate_not_eligible():
    item = job()
    item["stage"] = "0"
    status = dict(exit_code=1, gate=dict(status="FAIL", eligible_for_stage2a=False,
                  provenance={"mode": "real"}, gates={name: {"status": "PASS" if name in
                      ("environment_fingerprint", "linux_flock") else "UNKNOWN"}
                      for name in launcher.HARD_GATES}))
    assert launcher.accepted_stage(item, status)
    assert status["gate"]["eligible_for_stage2a"] is False
    status["gate"]["gates"]["environment_fingerprint"]["status"] = "FAIL"
    assert not launcher.accepted_stage(item, status)


def test_full_stage_requires_all_ten_real_passes():
    status = dict(exit_code=0, gate=dict(status="PASS", eligible_for_stage2a=True,
                  provenance={"mode": "real"}, gates={name: {"status": "PASS"}
                  for name in launcher.HARD_GATES}))
    assert launcher.accepted_stage(job(), status)
    del status["gate"]["gates"]["finalizer"]
    assert not launcher.accepted_stage(job(), status)


def test_occupied_model_port_never_starts_another_service(monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "models", lambda: (_ for _ in ()).throw(launcher.URLError("busy")))
    monkeypatch.setattr(launcher, "port_open", lambda: True)
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("occupied port"))
    with pytest.raises(ValueError, match="occupied"):
        launcher.Coordinator(job(), tmp_path).gpu_service()


def test_stop_tunnel_never_kills_unowned_process(monkeypatch, tmp_path):
    item = job()
    item["gpu"]["launch_root"] = str(tmp_path)
    coordinator = launcher.Coordinator(item, tmp_path)
    path = coordinator.tunnel_path()
    path.parent.mkdir()
    path.write_text(json.dumps({"pid": 42, "start_ticks": "1", "command": ["ssh"]}))
    monkeypatch.setattr(launcher, "owned_process", lambda _: False)
    monkeypatch.setattr(launcher.os, "kill", lambda *a: pytest.fail("unowned PID"))
    assert coordinator.stop_tunnel()["status"] == "NOT_RUNNING"


def test_stop_tunnel_checks_cpu_idle_before_killing(monkeypatch, tmp_path):
    item = job()
    item["gpu"]["launch_root"] = str(tmp_path)
    coordinator = launcher.Coordinator(item, tmp_path)
    path = coordinator.tunnel_path()
    path.parent.mkdir()
    path.write_text(json.dumps({"pid": 42, "start_ticks": "1", "command": ["ssh"]}))
    monkeypatch.setattr(launcher, "owned_process", lambda _: True)
    monkeypatch.setattr(launcher, "command", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("CPU busy")))
    monkeypatch.setattr(launcher.os, "kill", lambda *a: pytest.fail("active experiment"))
    with pytest.raises(RuntimeError, match="busy"):
        coordinator.stop_tunnel()


def test_cpu_run_collision_stops_before_copy(monkeypatch, tmp_path):
    item = job("cpu")
    coordinator = launcher.Coordinator(item, tmp_path)
    env = item["environment"]
    monkeypatch.setattr(launcher, "sha", lambda path: env["manifest_sha256"] if str(path).endswith(".json")
                        else env["archive_sha256"])
    calls = []
    def run(args, **kwargs):
        calls.append(args[-1])
        if args[-1] == "mkdir " + coordinator.cpu_work:
            raise RuntimeError("File exists")
        return ""
    monkeypatch.setattr(launcher, "command", run)
    monkeypatch.setattr(launcher, "copy_to", lambda *a: pytest.fail("old CPU evidence overwritten"))
    with pytest.raises(RuntimeError, match="exists"):
        coordinator.cpu_transport()


def test_service_must_own_loopback_listener_inode(monkeypatch, tmp_path):
    (tmp_path / "net").mkdir()
    (tmp_path / "net/tcp").write_text("header\n0: 0100007F:44C4 00000000:0000 0A 0 0 0 0 0 123 0\n")
    descriptor = tmp_path / "42/fd"
    descriptor.mkdir(parents=True)
    (descriptor / "3").touch()
    monkeypatch.setattr(launcher.os, "readlink", lambda _: "socket:[999]")
    assert not launcher.owns_model_listener(42, tmp_path)
    monkeypatch.setattr(launcher.os, "readlink", lambda _: "socket:[123]")
    assert launcher.owns_model_listener(42, tmp_path)


def test_shallow_code_bundle_roundtrip_and_dirty_checkout_rejection(tmp_path):
    source = tmp_path / "source"
    subprocess.run(["git", "init", str(source)], check=True, capture_output=True)
    for index in range(2):
        (source / "value.txt").write_text(str(index))
        subprocess.run(["git", "-C", str(source), "add", "value.txt"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(source), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit", "-m", str(index)], check=True, capture_output=True)
    shallow_source = tmp_path / "shallow"
    subprocess.run(["git", "clone", "--depth", "1", source.as_uri(), str(shallow_source)], check=True, capture_output=True)
    commit = launcher.command(["git", "-C", str(shallow_source), "rev-parse", "HEAD"])
    bundle = tmp_path / "code.bundle"
    launcher.command(["git", "-C", str(shallow_source), "bundle", "create", str(bundle), "HEAD"])
    boundary = (shallow_source / ".git/shallow").read_text()
    target = tmp_path / "restored"
    result = launcher.checkout(bundle, launcher.sha(bundle), boundary, commit, target)
    assert result["commit"] == commit and (target / "value.txt").read_text() == "1"
    (target / "value.txt").write_text("changed")
    with pytest.raises(ValueError, match="dirty"):
        launcher.checkout(bundle, launcher.sha(bundle), boundary, commit, target)
