"""Exercise the actual CLI import boundary with a separately provisioned snapshot."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


@pytest.mark.parametrize("case", ["separate_snapshot", "tampered_protocol", "already_loaded_other_origin"])
def test_acceptance_bootstraps_protocol_before_package_import(tmp_path, case):
    sandbox = Path(__file__).resolve().parents[1]
    snapshot = tmp_path / "frozen"
    (snapshot / "P0.5/planner").mkdir(parents=True)
    source = sandbox.parent / "P0.5/planner/protocol.py"
    protocol = snapshot / "P0.5/planner/protocol.py"
    shutil.copyfile(source, protocol)
    shutil.copytree(sandbox.parent / "P0.6-final/vg", snapshot / "P0.6-final/vg")
    if case == "tampered_protocol":
        with protocol.open("a", encoding="utf8") as f:
            f.write("\n# changed\n")
    child = r'''
import builtins, importlib.util, json, pathlib, sys, types
launcher, snapshot, source, case = sys.argv[1:]
if case == "already_loaded_other_origin":
    spec = importlib.util.spec_from_file_location("protocol", source)
    module = importlib.util.module_from_spec(spec)
    sys.modules["protocol"] = module
    spec.loader.exec_module(module)
spec = importlib.util.spec_from_file_location("accept_launcher", launcher)
entry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(entry)
original = builtins.__import__
def probe(argv):
    from phase2_g.stage1d_native_checks import bootstrap_protocol
    bootstrap_protocol(pathlib.Path(snapshot))
    assert pathlib.Path(sys.modules["protocol"].__file__).resolve() == pathlib.Path(snapshot)/"P0.5/planner/protocol.py"
    print("SELECTED_PROTOCOL_OK")
    return 0
def intercept(name, *args, **kwargs):
    result = original(name, *args, **kwargs)
    if name == "phase2_g.stage1d_acceptance":
        return types.SimpleNamespace(main=probe)
    return result
builtins.__import__ = intercept
sys.exit(entry.main(["--snapshot", snapshot]))
'''
    result = subprocess.run([sys.executable, "-B", "-c", child,
        str(sandbox / "scripts/accept_phase2_stage1d.py"), str(snapshot), str(source), case],
        text=True, capture_output=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    if case == "separate_snapshot":
        assert result.returncode == 0, result.stderr
        assert "SELECTED_PROTOCOL_OK" in result.stdout
    else:
        assert result.returncode != 0
        assert ("fingerprint" if case == "tampered_protocol" else "already loaded") in result.stderr
