"""Bootstrap the selected frozen snapshot before importing compiler/planner modules."""
import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import sys


def main(argv=None):
    sys.dont_write_bytecode = True
    sandbox = Path(__file__).resolve().parents[1]
    bootstrap = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    bootstrap.add_argument("--snapshot",type=Path)
    options,_ = bootstrap.parse_known_args(argv)
    selected = options.snapshot or os.environ.get("PHASE2_FROZEN_ROOT")
    provisioned = sandbox.parent/"feasibility-v1.1"
    root = Path(selected).resolve(strict=True) if selected else (
        provisioned if provisioned.is_dir() else sandbox.parent)
    os.environ["PHASE2_FROZEN_ROOT"] = str(root)
    # Stage 1A imports the frozen planner under its original top-level name.
    # Bind that name to the exact selected file before importing any Phase 2 package.
    path = root/"P0.5/planner/protocol.py"
    if hashlib.sha256(path.read_bytes()).hexdigest() != "8fa5aeb0bd7c292b998cd287cbd94ae5c64fdc6bec82d66ae256f5ef1f04fa58":
        raise ValueError("frozen planner protocol fingerprint mismatch")
    if "protocol" in sys.modules:
        if Path(sys.modules["protocol"].__file__).resolve() != path:
            raise ValueError("another planner protocol is already loaded")
    else:
        spec = importlib.util.spec_from_file_location("protocol",path)
        module = importlib.util.module_from_spec(spec)
        sys.modules["protocol"] = module
        spec.loader.exec_module(module)
    sys.path.insert(0,str(sandbox))
    from phase2_g.runner import main as run
    run(argv)


if __name__ == "__main__":
    main()
