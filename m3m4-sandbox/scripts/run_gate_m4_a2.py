"""Real diagnostic-object builds only. Write evidence to reports and compiler files to scratch."""
from __future__ import annotations

import collections
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from m4_static.llvm_remarks_e4 import feedback, map_remarks, parse_text, parse_yaml

FROZEN = ROOT.parent / "feasibility-v1.1"
SCRATCH = Path("/tmp/m4-work")
FLAGS = "-pass-remarks=vector -pass-remarks-missed=vector -pass-remarks-analysis=vector"
Record = dict[str, Any]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compile_driver(generator: Path, cwd: Path, flags: str) -> tuple[subprocess.CompletedProcess[bytes], float]:
    cwd.mkdir()
    env = dict(os.environ, TMPDIR=str(SCRATCH), PYTHONDONTWRITEBYTECODE="1", HL_LLVM_ARGS=flags)
    start = time.monotonic()
    run = subprocess.run(["bash", "-c", 'source "$1" && exec "$2"', "_",
                          str(FROZEN / "observed/current_env.sh"), str(generator)],
                         env=env, cwd=cwd, capture_output=True, check=False)
    elapsed = time.monotonic() - start
    (cwd / "generator.stdout").write_bytes(run.stdout)
    return run, elapsed


def collect(program: str, work: Path, reports: Path, yaml_probe: bool = False) -> Record:
    cwd = work / (program + "-yaml" if yaml_probe else program)
    archive = FROZEN / "analyses/P0/native-current" / program
    generator = archive / "gen"
    symbol = "function_" + program + "_MEDIUM"
    obj = cwd / (symbol + ".o")
    yaml_path = cwd / "opt.yaml"
    flags = FLAGS + (f" -pass-remarks-output={yaml_path}" if yaml_probe else "")
    run, elapsed = compile_driver(generator, cwd, flags)
    log = reports / ("a2-yaml-option.stderr" if yaml_probe else program + "-a2-vector-remarks.log")
    log.write_bytes(run.stderr)
    if yaml_probe:
        records = parse_yaml(yaml_path.read_text()) if yaml_path.is_file() else []
        if yaml_path.is_file():
            (reports / "a2-opt.yaml").write_bytes(yaml_path.read_bytes())
    else:
        records = parse_text(run.stderr.decode(errors="replace"))
    mapped = map_remarks(records, symbol)
    return dict(program=program, generator=str(generator), generator_sha256=digest(generator),
                generator_source=str(archive / (symbol + "_generator.cpp")),
                kernel=symbol, exit_code=run.returncode, B_attempts=1, B_objects=int(obj.exists()),
                H_compile_seconds=elapsed, E=0, flags=flags, yaml_emitted=yaml_path.is_file(),
                object_sha256=digest(obj) if obj.exists() else None,
                archive_reference_sha256=(archive / "unobserved.sha256").read_text().split()[0],
                target=(archive / (symbol + ".o.target")).read_text().strip(),
                raw_log=log.name, raw_log_sha256=digest(log), total_vector_remarks=len(mapped),
                raw_remark_lines=sum(b"remark:" in line for line in run.stderr.splitlines()),
                levels=dict(collections.Counter(x["scope"] for x in mapped)),
                source_locations=dict(collections.Counter(str(x["location"]) for x in mapped)),
                **feedback(mapped))


def main() -> None:
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="gate-a2-", dir=SCRATCH))
    probe = collect("gemm", work, reports, yaml_probe=True)
    results = [collect(program, work, reports) for program in ("gemm", "jacobi2d")]
    attempts = [probe, *results]
    verified = all(x["exit_code"] == 0 and x["object_sha256"] == x["archive_reference_sha256"]
                   and x["total_vector_remarks"] for x in results)
    usable = any(x["exit_code"] == 0 and x["object_sha256"] == x["archive_reference_sha256"]
                 and x["LLVM_REMARKS"] != "UNAVAILABLE" for x in attempts)
    report = dict(source_environment=str(FROZEN / "observed/current_env.sh"), HL_LLVM_ARGS=FLAGS,
                  compile_only=True, B_attempts=len(attempts), B_objects=sum(x["B_objects"] for x in attempts),
                  H_compile_seconds=sum(x["H_compile_seconds"] for x in attempts), E=0,
                  yaml_probe=probe, programs=results, gate_m4_a2="AVAILABLE" if usable else "DISABLED",
                  LLVM_REMARKS="AVAILABLE" if usable else "UNAVAILABLE",
                  fallback="E1-E3", ordinary_builds_verified=verified)
    (reports / "a2.json").write_text(json.dumps(report, indent=2) + "\n")
    if not verified:
        raise SystemExit("Diagnostic run incomplete or changed object identity")


if __name__ == "__main__":
    main()
