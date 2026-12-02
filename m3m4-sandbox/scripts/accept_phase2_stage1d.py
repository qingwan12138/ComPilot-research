"""Explicit Stage1D acceptance launcher. Does not start services or Stage2A."""
import argparse
import os
from pathlib import Path
import sys


def main(argv=None):
    sys.dont_write_bytecode = True
    bootstrap = argparse.ArgumentParser(add_help=False)
    bootstrap.add_argument("--snapshot", type=Path)
    selected, _ = bootstrap.parse_known_args(argv)
    if selected.snapshot:
        os.environ["PHASE2_FROZEN_ROOT"] = str(selected.snapshot.resolve())
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from phase2_g.stage1d_acceptance import main as accept
    return accept(argv)


if __name__ == "__main__":
    sys.exit(main())
