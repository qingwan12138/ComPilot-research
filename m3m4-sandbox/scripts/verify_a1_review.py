"""Gate fixture for the retained panel. No rules here are imported by m4_static."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1] / "reports"

# Independently annotated mnemonic inventory for this panel. Any new mnemonic
# requires review; unknown decoded instructions cannot silently become zero.
SCALAR = set("vaddsd vdivsd vmovlpd vmovq vmovsd vmulsd vsqrtsd vsubsd".split())
ARITH = set("vaddpd vmulpd vsubpd".split())
MOVE = set("vbroadcastsd vextractf128 vinsertf128 vmovapd vmovddup vmovupd vmovups".split())
OTHER = set("vperm2f128 vpermilpd vxorpd".split())

# Maximum fixed explicit RSP decrement in any scoped body. Reviewed push,
# pop, sub, add and branch layouts from the independently decoded symbol bytes.
REVIEWED_FRAMES = {
    ("3mm-MEDIUM-s11", "base"): 56, ("3mm-MEDIUM-s11", "p017"): 136,
    ("3mm-MEDIUM-s11", "p033"): 136, ("3mm-MEDIUM-s11", "p040"): 136,
    ("cholesky-LARGE-s11", "base"): 24, ("durbin-LARGE-s23", "base"): 120,
    ("fdtd-2d-MEDIUM-s23", "base"): 48, ("fdtd-2d-MEDIUM-s23", "p038"): 48,
    ("ludcmp-LARGE-s11", "base"): 72, ("ludcmp-MEDIUM-s23", "base"): 72,
}


def main() -> None:
    rows = json.loads((REPORT / "a1.json").read_text())["rows"]
    independent = json.loads((REPORT / "a1-independent-decode.json").read_text())
    output = []
    for row, review in zip(rows, independent, strict=True):
        key = (row["run_id"], row["label"])
        assert key == (review["run_id"], review["label"])
        tally: Counter[str] = Counter()
        for body in review["bodies"]:
            assert body["sha256"] == row["bodies"][body["symbol"]]["machine_sha256"]
            for group, n in body["simd_operands"].items():
                op, width = group.split("/")
                assert op in SCALAR | ARITH | MOVE | OTHER, (key, op)
                if op not in SCALAR:
                    tally[width.upper()] += n
                if op in ARITH:
                    tally["STATIC_VECTOR_ARITH_COUNT"] += n
            for group, n in body["memory_operands"].items():
                op, position = group.split("/")
                if op in MOVE:
                    tally["STATIC_VECTOR_STORE_COUNT" if position.endswith("-0") else "STATIC_VECTOR_LOAD_COUNT"] += n
            tally["STACK_MEMORY_OP_COUNT"] += len(body["explicit_rsp_accesses"])
        tally["STACK_FRAME_BYTES"] = REVIEWED_FRAMES[key]
        tally["STATIC_VECTOR_INSN_COUNT"] = sum(tally[k] for k in ("XMM", "YMM", "ZMM"))
        for metric in ["XMM", "YMM", "ZMM", "STATIC_VECTOR_INSN_COUNT", "STATIC_VECTOR_ARITH_COUNT",
                       "STATIC_VECTOR_LOAD_COUNT", "STATIC_VECTOR_STORE_COUNT", "STACK_MEMORY_OP_COUNT", "STACK_FRAME_BYTES"]:
            assert row[metric] == tally[metric], (key, metric, row[metric], tally[metric])
        output.append(dict(run_id=key[0], label=key[1], scoped_functions=len(review["bodies"]), matched=True))
    assert len(output) == len(REVIEWED_FRAMES)
    (REPORT / "a1-review.json").write_text(json.dumps(output, indent=2) + "\n")
    print(f"Verified {len(output)} objects / {sum(r['scoped_functions'] for r in output)} scoped function instances.")


if __name__ == "__main__":
    main()
