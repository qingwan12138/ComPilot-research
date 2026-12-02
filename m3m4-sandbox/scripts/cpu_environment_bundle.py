#!/usr/bin/env python3
"""Transfer the exact provisioned CPU runtime; never starts an experiment.

Uses only Python's standard library. Restore retains absolute paths because the
frozen timer and compiler configuration embed them. This is an environment
transfer tool, not a replacement for Stage 1D hardware/native/noise acceptance.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import posixpath
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone

SCHEMA = "compilot-cpu-environment-v1"
SNAPSHOT = "root/ComPilot-research/feasibility-v1.1"
PILOT = "root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed"
TOKENIZER = "root/compilot-stage1d-inputs/tokenizer"
ALLOWED = [SNAPSHOT, PILOT, "root/miniconda3",
           "root/autodl-tmp/ComPilot-research/feasibility-v1.1", TOKENIZER]
SELECTION = [
    "root/miniconda3", PILOT + "/env312", PILOT + "/nativepilot.py",
    PILOT + "/stage1/pin.so", PILOT + "/native-work/execution_profile.yaml",
    TOKENIZER,
] + [SNAPSHOT + "/" + path for path in (
    "P0.5/planner", "P0.5/evaluator/backend.py", "P0.5/evaluator/measure.py",
    "P0.5/verify/verify.py", "P0.5/verify/oracle.py", "P0.5/verify/inputs.py",
    "P0.5/verify/specs.json", "P0.5/verify/specs.tsv", "P0.5/verify/cache-manifest.json",
    "P0.5/verify/bin", "P0.6-final/vg", "P0.6.1/scope", "reference/src",
    "observed/current_env.sh", "observed/p0env.sh", "observed/halide_trace.cc",
    "observed/halide_trace.so", "configs", "working_set_report.csv", "target_profile.yaml",
    "compiler_flags_report.md", "dependencies/TiraLib/tiralib", "dependencies/TiraLib/pyproject.toml",
    "dependencies/TiraLibCpp/include", "dependencies/polybench-tiramisu",
    "dependencies/tiramisu-ef8659c6dbd7b31e7d93e06df2a83d2b4bf31478/include",
    "dependencies/tiramisu-ef8659c6dbd7b31e7d93e06df2a83d2b4bf31478/benchmarks",
    "dependencies/halide14", "dependencies/apt/sysroot", "dependencies/install-current",
    "dependencies/tbuild-current", "dependencies/cppbuild-current/src",
)]
PACKAGES = ["gcc", "g++", "gcc-11", "g++-11", "cpp-11", "binutils", "make", "git", "rsync",
            "zstd", "libc6", "libc6-dev", "libstdc++6", "libstdc++-11-dev", "libgcc-11-dev",
            "libgomp1", "libgmp10", "libmpfr6", "libmpc3", "libzstd1", "zlib1g"]
IMPORTS = ["numpy", "yaml", "sympy", "filelock", "jinja2", "openai", "elftools", "capstone",
           "transformers", "tokenizers", "tiralib.tiramisu.tiramisu_program", "compilot_utils"]
EXCLUDED_COMPONENTS = {".git", ".ssh", "__pycache__", ".pytest_cache", ".cache"}
# The frozen unpacked Debian sysroot has these inert legacy links; preserving
# their exact absence is more faithful than inventing or replacing libraries.
LEGACY_MISSING = (
    "dependencies/apt/sysroot/usr/share/doc/libgmp-dev/changelog.Debian.gz",
    "dependencies/apt/sysroot/usr/share/doc/zlib1g-dev/changelog.Debian.gz",
    "dependencies/apt/sysroot/usr/share/doc/libsqlite3-dev/changelog.Debian.gz",
    "dependencies/apt/sysroot/usr/lib/x86_64-linux-gnu/libgmpxx.so",
    "dependencies/apt/sysroot/usr/lib/x86_64-linux-gnu/libsqlite3.so",
    "dependencies/apt/sysroot/usr/lib/x86_64-linux-gnu/libgmp.so",
)
SYSTEM_LINK_TARGETS = ["lib/x86_64-linux-gnu/libz.so.1.2.11"]


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def seal(manifest):
    result = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    return dict(result, manifest_sha256=digest(result))


def safe_name(name, allowed):
    if (not isinstance(name, str) or not name or "\\" in name or name.startswith("/")
            or any(part in ("", ".", "..") for part in name.split("/"))):
        raise ValueError("unsafe archive path: " + repr(name))
    if not any(name == prefix or name.startswith(prefix + "/") for prefix in allowed):
        raise ValueError("path outside approved prefix: " + name)
    return name


def link_destination(name, target, allowed):
    if not isinstance(target, str) or not target or "\\" in target:
        raise ValueError("unsafe symlink target: " + repr(target))
    dest = posixpath.normpath(target.lstrip("/") if target.startswith("/") else
                             posixpath.join(posixpath.dirname(name), target))
    return safe_name(dest, list(allowed) + SYSTEM_LINK_TARGETS)


def legacy_missing(name):
    return any(name == prefix + "/" + suffix for prefix in (SNAPSHOT, ALLOWED[3]) for suffix in LEGACY_MISSING)


def excluded(name):
    return any(part in EXCLUDED_COMPONENTS for part in PurePosixPath(name).parts) or name.endswith((".pyc", ".pyo"))


def collect_entries(root, selection, allowed):
    """Include every selected object and its symlink target closure, without dereferencing archives."""
    root, entries, visiting = Path(root), {}, set()

    def add(name):
        safe_name(name, allowed)
        if excluded(name) or name in entries:
            return
        if name in visiting:
            raise ValueError("symlink cycle: " + name)
        visiting.add(name)
        parts = PurePosixPath(name).parts
        for i in range(1, len(parts)):
            ancestor = "/".join(parts[:i])
            candidate = root / ancestor
            if candidate.is_symlink():
                add(ancestor)
                dest = link_destination(ancestor, os.readlink(candidate), allowed)
                add(posixpath.join(dest, *parts[i:]))
                visiting.remove(name)
                return
        path = root / name
        mode = stat.S_IMODE(path.lstat().st_mode)
        if path.is_symlink():
            target = os.readlink(path)
            dest = link_destination(name, target, allowed)
            if dest in SYSTEM_LINK_TARGETS:
                entries[name] = dict(kind="symlink", target=target, mode=mode,
                                     system_target_sha256=sha(root / dest))
                visiting.remove(name)
                return
            if legacy_missing(name) and not (root / dest).exists():
                entries[name] = dict(kind="symlink", target=target, mode=mode, preserved_missing_target=True)
                visiting.remove(name)
                return
            # Resolve first so broken or cyclic links cannot become a sealed bundle.
            add(dest)
            entries[name] = dict(kind="symlink", target=target, mode=mode)
        elif path.is_dir():
            entries[name] = dict(kind="directory", mode=mode)
            for child in sorted(path.iterdir()):
                add(name + "/" + child.name)
        elif path.is_file():
            entries[name] = dict(kind="file", mode=mode, size=path.stat().st_size, sha256=sha(path))
        else:
            raise ValueError("unsupported filesystem object: " + name)
        visiting.remove(name)

    for name in selection:
        add(name)
    return dict(sorted(entries.items()))


def pack_tree(root, selection, allowed, output, *, metadata):
    root, output = Path(root), Path(output)
    if output.exists() or output.with_suffix(output.suffix + ".json").exists():
        raise ValueError("bundle output already exists; choose a new name")
    entries = collect_entries(root, selection, allowed)
    output.parent.mkdir(parents=True, exist_ok=True)
    # Keep an incomplete archive distinct from an immutable completed bundle.
    partial = output.with_name(output.name + ".partial")
    with partial.open("xb") as raw:
        with tarfile.open(fileobj=raw, mode="w:gz", dereference=False, compresslevel=1) as archive:
            for name, entry in entries.items():
                info = archive.gettarinfo(str(root / name), arcname=name)
                # Avoid implicit tar hardlinks: every file is independently hashed and restored.
                if entry["kind"] == "file":
                    info.type, info.linkname, info.size = tarfile.REGTYPE, "", entry["size"]
                    with (root / name).open("rb") as stream:
                        archive.addfile(info, stream)
                else:
                    archive.addfile(info)
    manifest = seal(dict(schema=SCHEMA, created_at=datetime.now(timezone.utc).isoformat(),
                         allowed_prefixes=allowed, entries=entries, metadata=metadata,
                         archive_sha256=sha(partial), payload_bytes=sum(e.get("size", 0) for e in entries.values())))
    inspect_archive(partial, manifest)
    partial.rename(output)
    output.with_suffix(output.suffix + ".json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf8")
    return manifest


def inspect_archive(archive, manifest):
    if manifest.get("schema") != SCHEMA or manifest.get("manifest_sha256") != seal(manifest)["manifest_sha256"]:
        raise ValueError("manifest SHA-256 or schema differs")
    if sha(archive) != manifest["archive_sha256"]:
        raise ValueError("archive SHA-256 differs")
    entries, allowed = manifest["entries"], manifest["allowed_prefixes"]
    seen = set()
    for name, entry in entries.items():
        safe_name(name, allowed)
        if entry["kind"] == "symlink":
            dest = link_destination(name, entry["target"], allowed)
            external = dest in SYSTEM_LINK_TARGETS and bool(entry.get("system_target_sha256"))
            missing = legacy_missing(name) and entry.get("preserved_missing_target") is True
            if dest not in entries and not external and not missing:
                raise ValueError("symlink target absent from inventory: " + name)
        if any(entries.get(str(parent), {}).get("kind") == "symlink" for parent in PurePosixPath(name).parents):
            raise ValueError("archive path traverses symlink: " + name)
    with tarfile.open(archive, "r:gz") as stream:
        for member in stream:
            name = safe_name(member.name, allowed)
            if name not in entries or name in seen:
                raise ValueError("archive inventory differs: " + name)
            seen.add(name)
            entry = entries[name]
            kind = "file" if member.isfile() else "directory" if member.isdir() else "symlink" if member.issym() else "unsupported"
            if kind != entry["kind"] or member.mode != entry["mode"]:
                raise ValueError("archive type/mode differs or unsupported: " + name)
            if kind == "file":
                payload = stream.extractfile(member)
                fingerprint = hashlib.sha256()
                for block in iter(lambda: payload.read(1024 * 1024), b""):
                    fingerprint.update(block)
                if member.size != entry["size"] or fingerprint.hexdigest() != entry["sha256"]:
                    raise ValueError("archive file hash/size differs: " + name)
            elif kind == "symlink" and member.linkname != entry["target"]:
                raise ValueError("archive symlink differs: " + name)
    if seen != set(entries):
        raise ValueError("archive inventory is incomplete")
    return manifest


def parent_check(root, name):
    for parent in (Path(root) / name).parents:
        if parent == Path(root):
            break
        if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
            raise ValueError("destination parent conflict: " + str(parent))


def matches(path, entry):
    if entry["kind"] == "symlink":
        return path.is_symlink() and os.readlink(path) == entry["target"]
    if path.is_symlink():
        return False
    if entry["kind"] == "directory":
        return path.is_dir()
    return (path.is_file() and path.stat().st_size == entry["size"] and sha(path) == entry["sha256"]
            and (os.name == "nt" or stat.S_IMODE(path.stat().st_mode) == entry["mode"]))


def existing_conflicts(root, manifest):
    conflicts = []
    for name, entry in manifest["entries"].items():
        parent_check(root, name)
        path = Path(root) / name
        if os.path.lexists(path) and not matches(path, entry):
            conflicts.append(name)
    return conflicts


def verify_tree(root, manifest):
    failures = []
    for name, entry in manifest["entries"].items():
        if not matches(Path(root) / name, entry):
            failures.append(name)
            continue
        if entry["kind"] == "symlink":
            target = Path(root) / link_destination(name, entry["target"], manifest["allowed_prefixes"])
            if entry.get("system_target_sha256") and (not target.is_file() or sha(target) != entry["system_target_sha256"]):
                failures.append(name + " (system link target hash)")
            if entry.get("preserved_missing_target") and target.exists():
                failures.append(name + " (legacy absent target appeared)")
    return failures


def require_space(*, free, payload, reserve=4 * 1024**3):
    if free < payload + reserve:
        raise ValueError(f"insufficient disk space: free={free}, payload={payload}, reserve={reserve}")


def restore_tree(archive, manifest, root):
    """Caller has authenticated/inspected the archive. Never overwrite an existing object."""
    root = Path(root).resolve(strict=True)
    conflicts = existing_conflicts(root, manifest)
    if conflicts:
        raise ValueError("destination conflict; no files replaced: " + ", ".join(conflicts[:20]))
    created, unchanged = 0, 0
    with tarfile.open(archive, "r:gz") as stream:
        for member in stream:
            name, entry = member.name, manifest["entries"][member.name]
            parent_check(root, name)
            path = root / name
            if os.path.lexists(path):
                if not matches(path, entry):
                    raise ValueError("destination changed during restore: " + name)
                unchanged += entry["kind"] == "file"
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            if entry["kind"] == "directory":
                path.mkdir(mode=entry["mode"])
            elif entry["kind"] == "symlink":
                os.symlink(entry["target"], path)
            else:
                # Exclusive create makes concurrent or unexpected files fail closed.
                with path.open("xb") as target, stream.extractfile(member) as source:
                    shutil.copyfileobj(source, target, 1024 * 1024)
                path.chmod(entry["mode"])
                created += 1
    failures = verify_tree(root, manifest)
    if failures:
        raise ValueError("post-restore integrity failed: " + repr(failures[:20]))
    return dict(created_files=created, unchanged_files=unchanged)


def run(command, **kwargs):
    return subprocess.run(command, check=True, text=True, capture_output=True, **kwargs).stdout.strip()


def system_identity():
    values = {}
    for line in Path("/etc/os-release").read_text().splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key] = value.strip('"')
    return dict(id=values.get("ID"), version=values.get("VERSION_ID"), arch=platform.machine())


def require_host(expected=None):
    if sys.platform != "linux" or os.geteuid() != 0:
        raise ValueError("pack/restore/check require Linux root; no Windows or non-root host mutation")
    actual = system_identity()
    expected = expected or dict(id="ubuntu", version="22.04", arch="x86_64")
    if actual != expected:
        raise ValueError("OS/architecture differs: " + repr(dict(expected=expected, actual=actual)))
    return actual


def installed_packages(names):
    result = subprocess.run(["dpkg-query", "-W", "-f=${Package}\t${Version}\t${db:Status-Status}\n", *names],
                            capture_output=True, text=True)
    packages = {}
    for line in result.stdout.splitlines():
        fields = line.split("\t")
        if len(fields) == 3 and fields[2] == "installed":
            packages[fields[0]] = fields[1]
    return packages


def package_delta(expected, actual):
    return {name: version for name, version in expected.items() if actual.get(name) != version}


def import_probe_source(names):
    return ("import importlib,json\nresults={}\n"
            f"for name in {names!r}:\n"
            " try:\n  module=importlib.import_module(name)\n"
            "  results[name]={'status':'PASS','origin':getattr(module,'__file__',None),'version':str(getattr(module,'__version__',''))}\n"
            " except Exception as error:\n  results[name]={'status':'FAIL','error':type(error).__name__+': '+str(error)}\n"
            "print(json.dumps(results))\n")


def environment_python(source, *, timeout=120):
    command = ['bash', '-c', 'source "$1/observed/p0env.sh"; export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false; exec "$2" -B -c "$3"',
               'cpu-env-check', '/' + SNAPSHOT, '/' + PILOT + '/env312/bin/python', source]
    return run(command, timeout=timeout)


def readiness(manifest):
    """Check all known dependency layers at once, without model requests or native timing."""
    checks = {}
    def check(name, callback):
        try:
            checks[name] = dict(status="PASS", detail=callback())
        except Exception as error:
            checks[name] = dict(status="FAIL", error=type(error).__name__ + ": " + str(error))
    check("host", lambda: require_host(manifest["metadata"]["system"]))
    def packages():
        delta = package_delta(manifest["metadata"]["packages"], installed_packages(PACKAGES))
        if delta:
            raise ValueError("system package version mismatch: " + repr(delta))
        return manifest["metadata"]["packages"]
    check("system_packages", packages)
    def integrity():
        bad = verify_tree(Path("/"), manifest)
        if bad:
            raise ValueError("missing/changed files: " + repr(bad[:30]))
        return dict(entries=len(manifest["entries"]))
    check("file_integrity", integrity)
    def imports():
        data = json.loads(environment_python(import_probe_source(IMPORTS)).splitlines()[-1])
        if any(row["status"] != "PASS" for row in data.values()):
            raise ValueError(json.dumps(data))
        return data
    check("python_imports", imports)
    def inventory():
        observed = environment_python(
            "import importlib.metadata,json; print(json.dumps(sorted((d.metadata['Name'],d.version) for d in importlib.metadata.distributions())))")
        if json.loads(observed.splitlines()[-1]) != json.loads(manifest["metadata"]["python_inventory"].splitlines()[-1]):
            raise ValueError("installed Python package inventory differs from sealed source")
        return json.loads(observed.splitlines()[-1])
    check("python_inventory", inventory)
    def tokenizer():
        code = ("from transformers import AutoTokenizer; "
                f"t=AutoTokenizer.from_pretrained('/{TOKENIZER}',local_files_only=True); "
                "s=t.apply_chat_template([{'role':'user','content':'offline environment check'}],tokenize=False,add_generation_prompt=True); "
                "assert s; print(type(t).__name__)")
        return environment_python(code)
    check("tokenizer", tokenizer)
    def linker():
        files = ["/" + SNAPSHOT + "/P0.5/verify/bin/time_kernel", "/" + PILOT + "/stage1/pin.so"]
        code = "import subprocess,json\nr={}\n"
        code += f"for path in {files!r}:\n p=subprocess.run(['ldd',path],capture_output=True,text=True)\n assert p.returncode==0 and 'not found' not in p.stdout,p.stdout+p.stderr\n r[path]=p.stdout\nprint(json.dumps(r))"
        return json.loads(environment_python(code).splitlines()[-1])
    check("dynamic_libraries", linker)
    def compiler():
        with tempfile.TemporaryDirectory(prefix="compilot-env-compile-") as directory:
            source, output = Path(directory) / "probe.cpp", Path(directory) / "probe"
            source.write_text("#include <iostream>\nint main(){std::cout << 42;}\n")
            run(["/usr/bin/g++", "-std=c++17", str(source), "-o", str(output)], timeout=60)
            if run([str(output)]) != "42":
                raise ValueError("compiler probe output differs")
        return run(["/usr/bin/g++", "--version"]).splitlines()[0]
    check("compiler", compiler)
    return dict(schema=SCHEMA + "-check", status="PASS" if all(v["status"] == "PASS" for v in checks.values()) else "FAIL",
                checks=checks, source_native_acceptance=manifest["metadata"].get("native_acceptance", "UNKNOWN"),
                preserved_legacy_missing_links=[name for name, entry in manifest["entries"].items() if entry.get("preserved_missing_target")],
                stage1d_status="NOT_RUN", eligible_for_stage2a=False,
                note="Environment checks do not certify native schedules, hardware, noise, or final results.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("pack", help="Seal the existing runtime, never changes installed dependencies")
    pack.add_argument("--out", type=Path, required=True)
    pack.add_argument("--source-gate", type=Path, help="Optional existing source Stage 1D gate; preserves actual status")
    pack.add_argument("--inventory-only", action="store_true", help="List selection/closure and bytes, no archive")
    restore = commands.add_parser("restore", help="Restore a sealed bundle; existing different files stop deployment")
    restore.add_argument("archive", type=Path)
    restore.add_argument("--manifest", type=Path)
    restore.add_argument("--manifest-sha256", required=True, help="Trusted SHA-256 of the manifest JSON file")
    restore.add_argument("--install-system-packages", action="store_true", help="Install exact captured apt versions if needed")
    restore.add_argument("--report", type=Path, required=True)
    check = commands.add_parser("check", help="Verify installed dependencies, no model/native timing")
    check.add_argument("--manifest", type=Path, required=True)
    check.add_argument("--manifest-sha256", required=True)
    check.add_argument("--report", type=Path, required=True)
    args = parser.parse_args(argv)
    report = None
    try:
        if getattr(args, "report", None) and args.report.exists():
            raise ValueError("report already exists; choose a new evidence path")
        system = require_host()
        if args.command == "pack":
            packages = installed_packages(PACKAGES)
            if set(packages) != set(PACKAGES):
                raise ValueError("source system packages missing: " + repr(set(PACKAGES) - set(packages)))
            if args.inventory_only:
                entries = collect_entries(Path("/"), SELECTION, ALLOWED)
                print(json.dumps(dict(entries=len(entries), bytes=sum(e.get("size", 0) for e in entries.values()),
                                      packages=packages, selection=SELECTION), indent=2))
                return 0
            source_gate = json.loads(args.source_gate.read_text()) if args.source_gate else {}
            metadata = dict(system=system, packages=packages, native_acceptance=source_gate.get("status", "UNKNOWN"),
                            source_gate_sha256=sha(args.source_gate) if args.source_gate else None,
                            stage2a_authorization=False, python_inventory=environment_python(
                                "import importlib.metadata,json; print(json.dumps(sorted((d.metadata['Name'],d.version) for d in importlib.metadata.distributions())))"))
            manifest = pack_tree(Path("/"), SELECTION, ALLOWED, args.out, metadata=metadata)
            manifest_path = args.out.with_suffix(args.out.suffix + ".json")
            print(json.dumps(dict(archive=str(args.out), manifest=str(manifest_path),
                                  manifest_sha256=sha(manifest_path), archive_sha256=manifest["archive_sha256"],
                                  payload_bytes=manifest["payload_bytes"], source_native_acceptance=metadata["native_acceptance"])))
            return 0
        manifest_path = args.manifest or args.archive.with_suffix(args.archive.suffix + ".json")
        if sha(manifest_path) != args.manifest_sha256:
            raise ValueError("manifest file SHA-256 differs from the trusted supplied value")
        manifest = json.loads(manifest_path.read_text())
        if manifest.get("manifest_sha256") != seal(manifest)["manifest_sha256"] or manifest.get("schema") != SCHEMA:
            raise ValueError("manifest SHA-256 or schema differs")
        require_host(manifest["metadata"]["system"])
        if args.command == "restore":
            inspect_archive(args.archive, manifest)
            conflicts = existing_conflicts(Path("/"), manifest)
            if conflicts:
                raise ValueError("destination conflict; refusing overwrite: " + repr(conflicts[:20]))
            require_space(free=shutil.disk_usage("/").free, payload=manifest.get("payload_bytes", 0))
            delta = package_delta(manifest["metadata"]["packages"], installed_packages(PACKAGES))
            if delta:
                if not args.install_system_packages:
                    raise ValueError("exact system packages needed; use --install-system-packages: " + repr(delta))
                subprocess.run(["apt-get", "update"], check=True)
                subprocess.run(["apt-get", "install", "-y", "--no-install-recommends", *[k + "=" + v for k, v in sorted(delta.items())]],
                               check=True, env=dict(os.environ, DEBIAN_FRONTEND="noninteractive"))
                if package_delta(manifest["metadata"]["packages"], installed_packages(PACKAGES)):
                    raise ValueError("apt did not produce exact source package versions")
            result = restore_tree(args.archive, manifest, Path("/"))
            lock = Path("/" + PILOT + "/timing.lock")
            if not lock.exists():
                with lock.open("xb"):
                    pass
        else:
            result = {}
        report = readiness(manifest)
        report["restore"] = result
        returncode = 0 if report["status"] == "PASS" else 1
    except Exception as error:
        report = dict(schema=SCHEMA + "-check", status="FAIL", error=type(error).__name__ + ": " + str(error),
                      stage1d_status="NOT_RUN", eligible_for_stage2a=False)
        returncode = 1
    if getattr(args, "report", None) and not args.report.exists():
        args.report.parent.mkdir(parents=True, exist_ok=True)
        # Never replace an earlier report; caller must choose a fresh evidence filename.
        with args.report.open("x", encoding="utf8") as stream:
            json.dump(report, stream, indent=2)
            stream.write("\n")
    print(json.dumps(report, indent=2))
    return returncode


if __name__ == "__main__":
    raise SystemExit(main())
