#!/usr/bin/env python3
"""Profile-based CPU/GPU deployment; no Stage 2A path and no automatic retries.

The public CLI runs on Windows or Linux with Python, Git and OpenSSH. Private
worker subcommands run the same standard-library file on the selected Linux GPU.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shlex
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

SNAPSHOT = "/root/ComPilot-research/feasibility-v1.1"
PILOT = "/root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed"
TOKENIZER = "/root/compilot-stage1d-inputs/tokenizer"
REVISION = "c03e6d358207e414f1eca0bb1891e29f1db0e242"
ENDPOINT = "http://127.0.0.1:17604/v1"
OPTIONS = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=15"]
CPU_EXPERIMENT_ENTRIES = ("accept_phase2_stage1d.py", "run_phase2_stage1d.py",
                          "orchestrate_stage2a.py", "phase2_g.runner")
HARD_GATES = (
    "environment_fingerprint", "real_model_post", "native_certification_all_arms",
    "real_bve_all_arms", "scope_conflict_preserves_state", "independent_batch",
    "cache_ledger", "checkpoint_resume", "linux_flock", "finalizer",
)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def sha(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def write_json(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    temporary.replace(path)


def endpoint(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value):
        raise ValueError("unsafe SSH host/user: " + repr(value))
    return value


def absolute(value):
    if (not isinstance(value, str) or not re.fullmatch(r"/[A-Za-z0-9_./-]+", value)
            or ".." in PurePosixPath(value).parts):
        raise ValueError("expected an absolute Linux path using letters/digits/._/- without parent traversal")
    return value


def make_job(profiles, profile_name, cpu_host, commit, run_id, mode, stage):
    if profiles.get("schema") != 1:
        raise ValueError("unknown profile schema")
    profile = deepcopy(profiles["profiles"][profile_name])
    if profile.get("enabled") is not True:
        raise ValueError("profile is disabled; fill and verify its actual configuration first")
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("commit must be a complete frozen Git SHA-1, not a branch")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id):
        raise ValueError("invalid run_id")
    if mode not in ("cpu", "gpu", "stage1d") or stage not in (None, "0", "all"):
        raise ValueError("only CPU/GPU setup or Stage 1D 0/all are supported")
    if (mode == "stage1d") != (stage is not None):
        raise ValueError("--stage is required exactly for mode=stage1d")
    if mode != "gpu" and not cpu_host:
        raise ValueError("--cpu-host is required for CPU/Stage1D")
    for ssh in (profile["gpu"]["ssh"], profile["cpu"]):
        endpoint(ssh["user"])
        if type(ssh["port"]) is not int or not 1 <= ssh["port"] <= 65535:
            raise ValueError("invalid SSH port")
    endpoint(profile["gpu"]["ssh"]["host"])
    profile["cpu"]["host"] = endpoint(cpu_host) if cpu_host else None
    for key in ("bootstrap_python", "venv", "weights", "launch_root"):
        absolute(profile["gpu"][key])
    absolute(profile["cpu"]["launch_root"])
    absolute(profile["environment"]["archive"])
    if Path(profile["gpu"]["weights"]).name != REVISION:
        raise ValueError("only the frozen model revision is supported")
    if not re.fullmatch(r"[0-9,-]+", profile["gpu"]["inference_cpuset"]):
        raise ValueError("invalid inference CPU affinity")
    cpus(profile["gpu"]["inference_cpuset"])
    for key in ("archive_sha256", "manifest_sha256"):
        if not re.fullmatch(r"[a-f0-9]{64}", profile["environment"][key]):
            raise ValueError("missing trusted environment digest")
    return dict(schema=1, profile=profile_name, commit=commit, run_id=run_id, mode=mode,
                stage=stage, gpu=profile["gpu"], cpu=profile["cpu"], environment=profile["environment"],
                stage2a_started=False)


def describe(job):
    steps = (["cpu_idle"] if job["cpu"]["host"] else []) + ["gpu_checkout"]
    if job["mode"] != "gpu":
        steps += ["cpu_transport", "restore_cpu", "cpu_checkout"]
    if job["mode"] != "cpu":
        steps += ["verify_weights", "gpu_service", "model_receipt"]
        if job["cpu"]["host"]:
            steps += ["model_tunnel"]
    if job["mode"] == "stage1d":
        steps += ["native_acceptance"]
    return dict(commit=job["commit"], profile=job["profile"], cpu=job["cpu"]["host"],
                mode=job["mode"], stage=job["stage"], steps=steps, stage2a_started=False)


def ssh_command(ssh, command):
    return ["ssh", *OPTIONS, "-o", "ClearAllForwardings=yes", "-p", str(ssh["port"]),
            endpoint(ssh["user"]) + "@" + endpoint(ssh["host"]), shlex.join(command)]


def command(args, *, input=None):
    result = subprocess.run(args, input=input, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"command exited {result.returncode}: {shlex.join(args)}\n{result.stderr[-3000:]}\n{result.stdout[-3000:]}")
    return result.stdout.strip()


def copy_to(ssh, paths, destination):
    return command(["scp", *OPTIONS, "-o", "ClearAllForwardings=yes", "-P", str(ssh["port"]),
                    *map(str, paths), f"{ssh['user']}@{ssh['host']}:{destination}/"])


def run_steps(job, folder, action):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "state.json"
    if path.exists():
        state = json.loads(path.read_text())
        if state.get("job_sha256") != digest(job):
            raise ValueError("run identity changed; choose a new run-id")
        if state.get("status") == "RUNNING":
            raise ValueError("run is running or interrupted; inspect status, never reset its POST budget")
        return state
    state = dict(job_sha256=digest(job), status="RUNNING", steps=[], stage2a_started=False)
    write_json(path, state)
    try:
        for name in describe(job)["steps"]:
            state["active_step"] = name
            write_json(path, state)
            print(json.dumps({"step": name, "status": "RUNNING"}), flush=True)
            value = action(name)
            state["steps"].append(dict(step=name, status="PASS", result=value))
            write_json(path, state)
        state["status"] = "PASS"
    except Exception as error:
        state.update(status="FAIL", error=f"{type(error).__name__}: {error}")
    write_json(path, state)
    return state


def checkout(bundle, expected_hash, shallow, commit, destination):
    if sha(bundle) != expected_hash:
        raise ValueError("code bundle digest differs")
    destination = Path(destination)
    if not destination.exists():
        destination.mkdir(parents=True)
        command(["git", "init", str(destination)])
        if shallow:
            (destination / ".git/shallow").write_text(shallow, encoding="ascii")
        command(["git", "-C", str(destination), "fetch", "--update-shallow", str(bundle), "HEAD"])
        command(["git", "-C", str(destination), "checkout", "--detach", commit])
    if command(["git", "-C", str(destination), "rev-parse", "HEAD"]) != commit:
        raise ValueError("existing checkout differs; refusing overwrite")
    if command(["git", "-C", str(destination), "status", "--porcelain"]):
        raise ValueError("code checkout is dirty")
    return dict(commit=commit, directory=str(destination))


def models():
    with build_opener(ProxyHandler({})).open(ENDPOINT + "/models", timeout=3) as response:
        rows = json.load(response)["data"]
    return rows


def port_open():
    with socket.socket() as stream:
        stream.settimeout(3)
        return stream.connect_ex(("127.0.0.1", 17604)) == 0


def cpus(value):
    result = set()
    for item in value.split(","):
        limits = [int(n) for n in item.split("-")]
        if len(limits) == 1:
            result.add(limits[0])
        elif len(limits) == 2 and limits[0] <= limits[1]:
            result.update(range(limits[0], limits[1] + 1))
        else:
            raise ValueError("invalid CPU set")
    return result


def validate_models(rows, profile):
    match = [r for r in rows if r.get("id") == "p0-qwen"]
    if len(match) != 1 or match[0].get("root") != profile["weights"] or match[0].get("max_model_len") != 8192:
        raise ValueError("/v1/models differs from the selected frozen service")
    return {key: match[0][key] for key in ("id", "root", "max_model_len")}


def service_command_matches(argv, profile):
    expected = {"--host": "127.0.0.1", "--port": "17604", "--model": profile["weights"],
                "--served-model-name": "p0-qwen", "--dtype": "half", "--max-model-len": "8192",
                "--max-num-seqs": "8", "--gpu-memory-utilization": "0.87"}
    expected["--enforce-eager"] = None
    expected["--structured-outputs-config"] = {"backend": "xgrammar", "disable_fallback": True}
    if argv[:4] != [profile["venv"] + "/bin/python", "-B", "-m", "vllm.entrypoints.openai.api_server"]:
        return False
    try:
        seen, index = set(), 4
        while index < len(argv):
            flag = argv[index]
            if flag not in expected or flag in seen:
                return False
            seen.add(flag)
            index += 1
            if expected[flag] is not None:
                actual = json.loads(argv[index]) if flag == "--structured-outputs-config" else argv[index]
                if actual != expected[flag]:
                    return False
                index += 1
        return seen == set(expected)
    except (ValueError, IndexError, TypeError):
        return False


def owns_model_listener(pid, proc=Path("/proc")):
    """Bind the inspected command to the actual loopback listener, not a bystander."""
    inodes = set()
    for line in (proc / "net/tcp").read_text().splitlines()[1:]:
        fields = line.split()
        if fields[1] == f"0100007F:{17604:04X}" and fields[3] == "0A":
            inodes.add(fields[9])
    for fd in (proc / str(pid) / "fd").iterdir():
        try:
            if os.readlink(fd) in {f"socket:[{inode}]" for inode in inodes}:
                return True
        except FileNotFoundError:
            continue
    return False


def process_record(pid):
    root = Path(f"/proc/{pid}")
    return dict(pid=pid, start_ticks=(root / "stat").read_text().rsplit(")", 1)[1].split()[19],
                command=(root / "cmdline").read_bytes().decode().split("\0")[:-1])


def owned_process(record):
    try:
        return process_record(record["pid"]) == record
    except (FileNotFoundError, ProcessLookupError):
        return False


def cpu_busy(proc=Path("/proc")):
    for path in proc.glob("[0-9]*/cmdline"):
        try:
            argv = path.read_bytes().decode(errors="replace").split("\0")
            if any(Path(arg).name in CPU_EXPERIMENT_ENTRIES for arg in argv):
                raise ValueError("CPU already has an active Phase2 experiment process")
        except FileNotFoundError:
            continue


def cpu_busy_probe(proc=Path("/proc")):
    # The GPU-only and stop paths cannot assume that the CPU has a deployed worker.
    return ("from pathlib import Path\n"
            f"for p in Path({str(proc)!r}).glob('[0-9]*/cmdline'):\n"
            " try: args=p.read_bytes().decode(errors='replace').split('\\0')\n"
            " except FileNotFoundError: continue\n"
            f" if any(Path(a).name in {CPU_EXPERIMENT_ENTRIES!r} for a in args): raise ValueError('CPU has an active Phase2 experiment')\n")


def cpu_action(job, action):
    root = Path(job["cpu"]["launch_root"])
    work = root / "runs" / job["run_id"]
    code = root / "code" / job["commit"]
    if action == "checkout":
        cpu_busy()
        return checkout(work / "code.bundle", job["bundle_sha256"], job["shallow"], job["commit"], code)
    if action == "busy":
        cpu_busy()
        return {"idle": True}
    if action == "models":
        return models()
    if action == "status":
        result = {"running": not (work / "acceptance.exit").exists()}
        record = work / "acceptance-process.json"
        if result["running"] and record.exists() and not owned_process(json.loads(record.read_text())):
            return dict(running=False, exit_code=1, gate=None, error="acceptance process disappeared without an exit record")
        if not result["running"]:
            result["exit_code"] = int((work / "acceptance.exit").read_text())
            gate = work / "acceptance/stage1d-gate.json"
            result["gate"] = json.loads(gate.read_text()) if gate.exists() else None
        return result
    if action != "accept":
        raise ValueError("unknown CPU action")
    cpu_busy()
    checkout(work / "code.bundle", job["bundle_sha256"], job["shallow"], job["commit"], code)
    if (work / "acceptance.started").exists() or (work / "acceptance").exists():
        raise ValueError("acceptance was already started; no automatic retry")
    args = [PILOT + "/env312/bin/python", "-Bu", str(code / "m3m4-sandbox/scripts/accept_phase2_stage1d.py"),
            "--stage", job["stage"], "--out", str(work / "acceptance"), "--snapshot", SNAPSHOT,
            "--pilot", PILOT, "--tokenizer", TOKENIZER, "--base-url", ENDPOINT,
            "--model", "p0-qwen", "--revision", REVISION, "--max-model-len", "8192",
            "--reserved-output-tokens", "512", "--gpu-receipt", str(work / "gpu-model-receipt.json"),
            "--receipt-nonce", (work / "receipt-nonce.txt").read_text().strip()]
    # Only the new run directory is writable; frozen environment and code remain intact.
    wrapper = ("set -eu -o pipefail\n"
               f"trap 'rc=$?; printf \"%s\\n\" \"$rc\" > {shlex.quote(str(work / 'acceptance.exit'))}' EXIT\n"
               f"source {shlex.quote(SNAPSHOT + '/observed/p0env.sh')}\n"
               f"export PYTHONPATH={shlex.quote(SNAPSHOT + '/dependencies/TiraLib:' + str(code / 'm3m4-sandbox'))}\n"
               "export PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false\n"
               + shlex.join(["taskset", "-c", "1,3,5,7", *args]) + "\n")
    (work / "acceptance.sh").write_text(wrapper)
    (work / "acceptance.started").write_text(str(time.time()))
    with (work / "acceptance.log").open("x") as log:
        process = subprocess.Popen(["bash", str(work / "acceptance.sh")], stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    record = process_record(process.pid)
    write_json(work / "acceptance-process.json", record)
    return record


class Coordinator:
    def __init__(self, job, work):
        self.job, self.work = job, Path(work)
        self.gpu = job["gpu"]
        self.code = Path(self.gpu["launch_root"]) / "code" / job["commit"]
        self.cpu_work = str(PurePosixPath(job["cpu"]["launch_root"]) / "runs" / job["run_id"])

    def cpu(self, action):
        args = ["python3", self.cpu_work + "/launch_phase2.py", "_cpu", self.cpu_work + "/job.json", action]
        return json.loads(command(ssh_command(self.job["cpu"], args)))

    def __call__(self, step):
        return getattr(self, step)()

    def gpu_checkout(self):
        return checkout(self.work / "code.bundle", self.job["bundle_sha256"], self.job["shallow"], self.job["commit"], self.code)

    def cpu_idle(self):
        command(ssh_command(self.job["cpu"], ["python3", "-c", cpu_busy_probe()]))
        return {"idle": True}

    def cpu_transport(self):
        env = self.job["environment"]
        archive = Path(env["archive"])
        manifest = Path(str(archive) + ".json")
        if sha(archive) != env["archive_sha256"] or sha(manifest) != env["manifest_sha256"]:
            raise ValueError("GPU environment archive/manifest differs; refusing transfer")
        command(ssh_command(self.job["cpu"], ["mkdir", "-p", str(PurePosixPath(self.cpu_work).parent)]))
        # GPU-local run IDs are insufficient: another GPU may already use this CPU ID.
        command(ssh_command(self.job["cpu"], ["mkdir", self.cpu_work]))
        copy_to(self.job["cpu"], [self.work / "launch_phase2.py", self.work / "job.json"], self.cpu_work)
        self.cpu("busy")
        copy_to(self.job["cpu"], [archive, manifest, self.work / "code.bundle",
                                  self.code / "m3m4-sandbox/scripts/cpu_environment_bundle.py"], self.cpu_work)
        return {"archive_sha256": env["archive_sha256"]}

    def restore_cpu(self):
        archive = self.cpu_work + "/" + Path(self.job["environment"]["archive"]).name
        args = ["python3", self.cpu_work + "/cpu_environment_bundle.py", "restore", archive,
                "--manifest-sha256", self.job["environment"]["manifest_sha256"],
                "--install-system-packages", "--report", self.cpu_work + "/restore-check.json"]
        output = command(ssh_command(self.job["cpu"], args))
        (self.work / "restore.log").write_text(output)
        return {"report": self.cpu_work + "/restore-check.json"}

    def cpu_checkout(self):
        return self.cpu("checkout")

    def verify_weights(self):
        profile = self.code / "configs/model_profile.yaml"
        script = ("import json,yaml,hashlib,pathlib; "
                  f"p=yaml.safe_load(pathlib.Path({str(profile)!r}).read_text()); root=pathlib.Path({self.gpu['weights']!r}); "
                  "actual={}\nfor n in p['weight_sha256']:\n"
                  " with (root/n).open('rb') as f: actual[n]=hashlib.file_digest(f,'sha256').hexdigest()\n"
                  "if actual!=p['weight_sha256']: raise ValueError('model weights/tokenizer differ')\nprint(json.dumps(actual))")
        weights = json.loads(command([self.gpu["venv"] + "/bin/python", "-B", "-c", script]))
        version = command([self.gpu["venv"] + "/bin/python", "-B", "-c", "import vllm; print(vllm.__version__)"]).splitlines()[-1]
        if version != self.gpu["vllm_version"]:
            raise ValueError("vLLM version differs from profile")
        gpu = command(["nvidia-smi", "--query-gpu=index,name,uuid", "--format=csv,noheader"])
        if not any(line.startswith("0,") and "4090" in line for line in gpu.splitlines()):
            raise ValueError("frozen service requires RTX 4090 at GPU index 0")
        return dict(weights=weights, vllm=version, gpu=gpu)

    def gpu_service(self):
        try:
            service = validate_models(models(), self.gpu)
        except URLError:
            if port_open():
                raise ValueError("GPU :17604 is occupied but has no matching model endpoint; refusing another service")
            env = dict(os.environ, PHASE2_SERVICE_DIR=str(self.work / "service"), VLLM_ENV=self.gpu["venv"],
                       QWEN_MODEL_DIR=self.gpu["weights"], MAX_MODEL_LEN="8192", INFERENCE_CPUSET=self.gpu["inference_cpuset"])
            with (self.work / "service.log").open("x") as log:
                process = subprocess.Popen(["bash", str(self.code / "m3m4-sandbox/scripts/serve_phase2.sh")],
                                           stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                           start_new_session=True, env=env)
            write_json(self.work / "service-process.json", process_record(process.pid))
            deadline = time.monotonic() + 240
            while True:
                if process.poll() is not None:
                    raise RuntimeError("vLLM exited; inspect service.log")
                try:
                    service = validate_models(models(), self.gpu)
                    break
                except URLError:
                    if time.monotonic() > deadline:
                        raise RuntimeError("vLLM readiness timeout; process preserved for inspection")
                    time.sleep(1)
        matches = []
        for path in Path("/proc").glob("[0-9]*/cmdline"):
            try:
                record = process_record(int(path.parent.name))
            except (FileNotFoundError, ProcessLookupError):
                continue
            if service_command_matches(record["command"], self.gpu):
                matches.append(record)
        if len(matches) != 1:
            raise ValueError("existing service arguments are not the frozen launch parameters; no process was killed")
        if os.sched_getaffinity(matches[0]["pid"]) != cpus(self.gpu["inference_cpuset"]):
            raise ValueError("existing vLLM CPU affinity differs from the selected profile")
        if not owns_model_listener(matches[0]["pid"]):
            raise ValueError("matching vLLM process does not own the model endpoint listener")
        if (self.work / "service-process.json").exists():
            write_json(self.work / "service-process.json", matches[0])
        return dict(service=service, process=matches[0], reused=not (self.work / "service-process.json").exists())

    def model_receipt(self):
        nonce = secrets.token_hex(24)
        (self.work / "receipt-nonce.txt").write_text(nonce + "\n")
        args = [self.gpu["venv"] + "/bin/python", "-B", str(self.code / "m3m4-sandbox/scripts/collect_phase2_model_fingerprint.py"),
                "--profile", str(self.code / "configs/model_profile.yaml"), "--weights", self.gpu["weights"],
                "--receipt-nonce", nonce]
        value = json.loads(command(args))
        write_json(self.work / "gpu-model-receipt.json", value)
        return {"receipt_sha256": value["sha256"], "nonce": nonce}

    def tunnel_path(self):
        cpu = self.job["cpu"]
        key = digest({k: cpu[k] for k in ("host", "user", "port")})
        return Path(self.gpu["launch_root"]) / "tunnels" / (key + ".json")

    def stop_tunnel(self):
        saved = self.tunnel_path()
        if not saved.exists():
            raise ValueError("no owned tunnel record; refusing to stop an unmanaged tunnel")
        record = json.loads(saved.read_text())
        if not owned_process(record):
            return {"status": "NOT_RUNNING", "process": record}
        self.cpu_idle()
        # Recheck identity after the SSH round trip, guarding against PID reuse.
        if not owned_process(record):
            raise ValueError("tunnel PID identity changed; refusing to signal")
        os.kill(record["pid"], signal.SIGTERM)
        for _ in range(50):
            if not owned_process(record):
                value = {"status": "STOPPED", "process": record, "time": time.time()}
                write_json(saved.with_suffix(".stopped.json"), value)
                return value
            time.sleep(0.1)
        raise RuntimeError("owned tunnel did not exit after SIGTERM; no force kill was attempted")

    def model_tunnel(self):
        cpu = self.job["cpu"]
        saved = self.tunnel_path()
        saved.parent.mkdir(parents=True, exist_ok=True)
        if saved.exists() and owned_process(json.loads(saved.read_text())):
            record = json.loads(saved.read_text())
        else:
            probe = "import socket; s=socket.socket(); print(s.connect_ex(('127.0.0.1',17604)))"
            if command(ssh_command(cpu, ["python3", "-c", probe])) == "0":
                raise ValueError("CPU :17604 belongs to an unmanaged/other GPU tunnel; close it explicitly before switching")
            args = ["ssh", "-F", "/dev/null", *OPTIONS, "-NT", "-p", str(cpu["port"]),
                    "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3", "-o", "ExitOnForwardFailure=yes",
                    "-R", "127.0.0.1:17604:127.0.0.1:17604", cpu["user"] + "@" + cpu["host"]]
            with (self.work / "tunnel.log").open("x") as log:
                process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log,
                                           stderr=subprocess.STDOUT, start_new_session=True)
            record = process_record(process.pid)
            write_json(saved, record)
        # GPU-only mode may have no CPU deployment; fetch /models through plain stdlib Python.
        probe = "import urllib.request,json; print(urllib.request.urlopen('http://127.0.0.1:17604/v1/models',timeout=5).read().decode())"
        for attempt in range(10):
            try:
                rows = json.loads(command(ssh_command(cpu, ["python3", "-c", probe])))["data"]
                service = validate_models(rows, self.gpu)
                return dict(service=service, process=record)
            except RuntimeError:
                if attempt == 9 or not owned_process(record):
                    raise
                time.sleep(1)

    def native_acceptance(self):
        copy_to(self.job["cpu"], [self.work / "gpu-model-receipt.json", self.work / "receipt-nonce.txt"], self.cpu_work)
        started = self.cpu("accept")
        write_json(self.work / "cpu-acceptance-process.json", started)
        while True:
            status = self.cpu("status")
            write_json(self.work / "cpu-status.json", status)
            if not status["running"]:
                if not accepted_stage(self.job, status):
                    raise RuntimeError("Stage1D failed; evidence remains at " + self.cpu_work + "/acceptance")
                gate = status["gate"]
                return {"directory": self.cpu_work + "/acceptance", "gate": gate, "stage2a_started": False}
            time.sleep(5)


def accepted_stage(job, status):
    gate = status.get("gate") or {}
    if gate.get("provenance", {}).get("mode") != "real":
        return False
    gates = gate.get("gates", {})
    if set(gates) != set(HARD_GATES):
        return False
    if job["stage"] == "all":
        return (status.get("exit_code") == 0 and gate.get("status") == "PASS"
                and gate.get("eligible_for_stage2a") is True
                and all(v.get("status") == "PASS" for v in gates.values()))
    # The acceptance CLI intentionally exits 1 until all ten gates are PASS.
    # A successful requested Stage 0 retains the complete gate's UNKNOWN items.
    return (status.get("exit_code") in (0, 1)
            and all(gates.get(k, {}).get("status") == "PASS" for k in ("environment_fingerprint", "linux_flock"))
            and all(v.get("status") in ("PASS", "UNKNOWN") for v in gates.values()))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "_cpu":
        job = json.loads(Path(argv[1]).read_text())
        print(json.dumps(cpu_action(job, argv[2])))
        return 0
    if argv and argv[0] == "_worker":
        work = Path(argv[1])
        job = json.loads((work / "job.json").read_text())
        state = run_steps(job, work, Coordinator(job, work))
        print(json.dumps(state, ensure_ascii=False))
        return 0 if state["status"] == "PASS" else 1
    if argv and argv[0] == "_stop":
        job = json.loads(argv[1])
        print(json.dumps(Coordinator(job, ".").stop_tunnel()))
        return 0
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("plan", "start", "status", "stop-tunnel"))
    p.add_argument("--profiles", type=Path, default=Path(__file__).resolve().parents[1] / "configs/phase2-launch-profiles.json")
    p.add_argument("--profile", required=True)
    p.add_argument("--cpu-host")
    p.add_argument("--commit", required=True)
    p.add_argument("--run-id", required=True)
    p.add_argument("--mode", choices=("cpu", "gpu", "stage1d"), required=True)
    p.add_argument("--stage", choices=("0", "all"))
    p.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    args = p.parse_args(argv)
    job = make_job(json.loads(args.profiles.read_text(encoding="utf8")), args.profile, args.cpu_host,
                   args.commit, args.run_id, args.mode, args.stage)
    if args.action == "plan":
        print(json.dumps(describe(job), ensure_ascii=False, indent=2))
        return 0
    work = str(PurePosixPath(job["gpu"]["launch_root"]) / "runs" / job["run_id"])
    if args.action == "status":
        result = command(ssh_command(job["gpu"]["ssh"], ["cat", work + "/state.json"]))
        print(result)
        return 1 if json.loads(result).get("status") == "FAIL" else 0
    if command(["git", "-C", str(args.repo), "rev-parse", "HEAD"]) != args.commit:
        raise ValueError("local HEAD must equal --commit; check out the approved commit first")
    if command(["git", "-C", str(args.repo), "status", "--porcelain"]):
        raise ValueError("local source checkout must be clean")
    if args.action == "stop-tunnel":
        if not job["cpu"]["host"]:
            raise ValueError("stop-tunnel requires --cpu-host")
        script = "import sys; exec(compile(sys.stdin.read(), '<launcher>', 'exec'))"
        print(command(ssh_command(job["gpu"]["ssh"], [job["gpu"]["bootstrap_python"], "-c", script,
                                                    "_stop", json.dumps(job)]),
                      input=Path(__file__).read_text(encoding="utf8")))
        return 0
    with tempfile.TemporaryDirectory(prefix="compilot-launch-") as temporary:
        local = Path(temporary)
        command(["git", "-C", str(args.repo), "bundle", "create", str(local / "code.bundle"), "HEAD"])
        shallow_path = Path(command(["git", "-C", str(args.repo), "rev-parse", "--git-path", "shallow"]))
        if not shallow_path.is_absolute():
            shallow_path = args.repo / shallow_path
        job.update(bundle_sha256=sha(local / "code.bundle"), shallow=shallow_path.read_text() if shallow_path.exists() else "")
        write_json(local / "job.json", job)
        # Existing run directories are never overwritten, even after interruption.
        command(ssh_command(job["gpu"]["ssh"], ["mkdir", "-p", str(PurePosixPath(work).parent)]))
        command(ssh_command(job["gpu"]["ssh"], ["mkdir", work]))
        copy_to(job["gpu"]["ssh"], [local / "code.bundle", local / "job.json", Path(__file__)], work)
    return subprocess.call(ssh_command(job["gpu"]["ssh"], [job["gpu"]["bootstrap_python"], work + "/launch_phase2.py", "_worker", work]))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, RuntimeError, OSError, KeyError) as error:
        print(json.dumps({"status": "FAIL", "error": str(error), "stage2a_started": False}), file=sys.stderr)
        raise SystemExit(1)
