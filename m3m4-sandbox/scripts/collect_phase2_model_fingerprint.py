"""Run manually on the authorized RTX 4090 host; no POST, SSH or service startup."""
import argparse
import json
from pathlib import Path
import sys


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from phase2_g.stage1d_environment import collect_gpu_receipt, MODEL_REVISION
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--weights", type=Path, default=Path("/root/autodl-tmp/ComPilot-research/models") / MODEL_REVISION)
    p.add_argument("--profile", type=Path, required=True)
    p.add_argument("--receipt-nonce", required=True)
    p.add_argument("--base-url", default="http://127.0.0.1:17604/v1")
    p.add_argument("--model", default="p0-qwen")
    p.add_argument("--revision", default=MODEL_REVISION)
    p.add_argument("--max-model-len", type=int, default=8192)
    p.add_argument("--timeout", type=float, default=30.)
    print(json.dumps(collect_gpu_receipt(p.parse_args()), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
