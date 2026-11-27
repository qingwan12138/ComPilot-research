"""Fresh isolated native program construction, exact schedule codegen and frozen numeric verification."""
import json
import os
import random
import resource
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

from inventory import HERE, ROOT, dump, read, sha

DATA = Path("/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.6-final/replay")
PROFILE = ROOT/"P0.5/execution_profile.yaml"
VERIFY = ROOT/"P0.5/verify"


def setup(kernel, rows, work):
    """Create a single runtime server, then compare all original program identities."""
    from tiralib.config import BaseConfig
    from tiralib.tiramisu import TiramisuProgram
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.chdir(work)
    for name in ("HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "TMPDIR", "TMP", "TEMP"):
        dest = work/name.lower()
        dest.mkdir(exist_ok=True)
        os.environ[name] = str(dest)
    tempfile.tempdir = str(work/"tmpdir")
    cfg = yaml.safe_load((ROOT/"configs/config.yaml").read_text())
    cfg["workspace"] = str(work)
    (work/"config.yaml").write_text(yaml.safe_dump(cfg))
    os.environ["TIRALIB_DIR"] = str(work)
    import compilot_utils as cu
    assert Path(cu.__file__).resolve() == ROOT/"reference/src/compilot_utils.py"
    BaseConfig.base_config.workspace = str(work)
    sources = {ROOT/r["paths"]["generator"] for r in rows}
    src, = sources
    assert {r["sha256"]["generator"] for r in rows} == {sha(src)}
    random.seed("P06-final-native-replay-" + kernel)
    program = TiramisuProgram.init_server(src.read_text(), load_annotations=True, load_tree=True)
    nest, names, ids = cu.annots_to_c_prog(program.annotations, True)
    actual = dict(ids=ids, nest=nest, renamed_loops=names, tree=str(program.tree),
                  annotations=program.annotations, source=str(src))
    for r in rows:
        assert json.loads(json.dumps(actual)) == read(ROOT/r["paths"]["program"])
    stem = program.temp_files_identifier
    server = work/(stem+"_server")
    meta = {"generator":str(src), "generator_sha256":sha(src), "server":str(server), "server_sha256":sha(server),
            "server_source_sha256":sha(work/(stem+"_server.cpp")), "program":actual,
            "native_config_sha256":sha(ROOT/"configs/config.yaml"), "runtime_config_sha256":sha(work/"config.yaml"),
            "runtime_config":cfg, "profile_sha256":sha(PROFILE), "verify_sources_sha256":{
                f:sha(VERIFY/f) for f in ("verify.py", "inputs.py", "oracle.py", "specs.json")},
            "oracle_binary_sha256":sha(VERIFY/"bin"/(program.name+"_ref.so"))}
    return program, ids, server, meta


def raw(stage, cmd, cwd, env, evidence, timeout=300):
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=timeout)
    for label, payload in (("stdout",proc.stdout),("stderr",proc.stderr)):
        (evidence/(stage+"."+label)).write_bytes(payload)
    dump(evidence/(stage+".json"), dict(argv=[str(x) for x in cmd], cwd=str(cwd), rc=proc.returncode,
          stdout_sha256=sha(evidence/(stage+".stdout")),stderr_sha256=sha(evidence/(stage+".stderr"))))
    return proc


def compile_and_verify(schedule, server, stem, native_dir, evidence, rec):
    from tiralib.tiramisu.function_server import ResultInterface
    from measure import Measurement, timing_lock
    env = dict(os.environ, MIN_RUNS="1", MAX_RUNS="1", TIME_BUDGET="-1")
    native_dir.mkdir(exist_ok=False)
    (native_dir/(stem+"_wrapper")).symlink_to("/bin/true")
    assert (native_dir/(stem+"_wrapper")).resolve() == Path("/bin/true").resolve()
    obj = native_dir/(stem+".o")
    so = native_dir/(stem+".o.so")
    assert not obj.exists() and not so.exists()
    rec.update(native_cwd=str(native_dir), empty_candidate_outputs=True,
               wrapper=str((native_dir/(stem+"_wrapper")).resolve()))
    cmd = [str(server), "legality", schedule.get_legality_str()]
    rec.update(final_legality_argv=cmd)
    gate = raw("final_legality", cmd, native_dir, env, evidence)
    if gate.returncode:
        rec.update(outcome="native_error", diagnostic="final native legality rc="+str(gate.returncode))
        return
    judged = ResultInterface(gate.stdout)
    rec.update(native_legal=judged.legality)
    if not judged.legality:
        rec.update(outcome="illegal", diagnostic="Final native dependence check rejected the supplied schedule.")
        return
    cmd = [str(server), "execution_no_check", str(schedule)]
    rec.update(build_attempted=True, compile_argv=cmd)
    built = raw("compile", cmd, native_dir, env, evidence)
    if built.returncode or not obj.is_file() or not so.is_file() or not ResultInterface(built.stdout).success:
        rec.update(outcome="compile_failure", diagnostic="native rc="+str(built.returncode)+", object/lib present="+str((obj.exists(),so.exists())))
        return
    rec.update(compiled=True, new_object_sha256=sha(obj), new_library_sha256=sha(so),
               object_path=str(obj), library_path=str(so))
    profile = yaml.safe_load(PROFILE.read_text())["execution_profile"]
    multi = any(str(a).startswith("P(") for a in schedule.optims_list)
    meas = Measurement(rec["kernel"],"MEDIUM",native_dir,profile["cpu_affinity"],profile["primary_cpu"],rec["seed"],
                       lambda event, **data: dump(evidence/(event+".json"), data))
    rec.update(verification_attempted=True, parallel=multi)
    with timing_lock():
        verified = meas.verify(so,multi,rec["seed"])
    rec.update(verify_status=verified["status"],verify_rc=verified["verify_rc"])
    dump(evidence/"verify_result.json",verified)
    if verified["status"] == "VALID":
        assert verified["library_sha256"] == rec["new_library_sha256"] and verified["deterministic"]
        assert len(verified["trials"]) == 2 and all(all(t["checks"].values()) for t in verified["trials"])
        rec.update(valid=True, outcome="VALID")
    else:
        rec.update(outcome="verification_"+verified["status"], diagnostic=verified.get("error") or "See per-buffer and residual checks in verify_result.json.")
