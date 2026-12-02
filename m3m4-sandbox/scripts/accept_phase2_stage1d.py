"""Explicit Stage1D acceptance launcher. Does not start services or Stage2A."""
import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import sys


def main(argv=None):
    sys.dont_write_bytecode = True
    bootstrap = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    bootstrap.add_argument("--snapshot", type=Path)
    selected, _ = bootstrap.parse_known_args(argv)
    if selected.snapshot:
        root = selected.snapshot.resolve(strict=True)
        os.environ["PHASE2_FROZEN_ROOT"] = str(root)
        # Importing phase2_g loads Stage 1A's top-level `protocol` immediately.
        # Select the pinned snapshot first, as the individual-run launcher does.
        path = root / "P0.5/planner/protocol.py"
        if hashlib.sha256(path.read_bytes()).hexdigest() != "8fa5aeb0bd7c292b998cd287cbd94ae5c64fdc6bec82d66ae256f5ef1f04fa58":
            raise ValueError("frozen planner protocol fingerprint mismatch")
        if "protocol" in sys.modules:
            if Path(sys.modules["protocol"].__file__).resolve() != path:
                raise ValueError("another planner protocol is already loaded")
        else:
            spec = importlib.util.spec_from_file_location("protocol", path)
            module = importlib.util.module_from_spec(spec)
            sys.modules["protocol"] = module
            spec.loader.exec_module(module)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from phase2_g.stage1d_acceptance import main as accept
    return accept(argv)


if __name__ == "__main__":
    sys.exit(main())
