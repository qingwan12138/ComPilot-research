"""Independent A1 cross-check: decode archived symbol bytes with Capstone.

This verifier is isolated from the feature extractor. It lists instruction and
operand evidence for human review, including each outlined body separately.
"""
from __future__ import annotations

import collections
import hashlib
import json
from pathlib import Path
from typing import Any

from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86_const import X86_OP_MEM, X86_OP_REG
from elftools.elf.elffile import ELFFile


def audit(path: Path, symbol: str) -> dict[str, Any]:
    counts: collections.Counter[str] = collections.Counter()
    rsp_access: list[str] = []
    frame_updates: list[str] = []
    accesses: collections.Counter[str] = collections.Counter()
    with path.open("rb") as handle:
        elf = ELFFile(handle)
        sym = elf.get_section_by_name(".symtab").get_symbol_by_name(symbol)[0]
        section = elf.get_section(sym["st_shndx"])
        addr = sym["st_value"]
        offset = addr - section["sh_addr"]
        code = section.data()[offset:offset + sym["st_size"]]
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    used = 0
    for ins in decoder.disasm(code, addr):
        used += ins.size
        operands = ins.operands
        regs = [ins.reg_name(op.reg) for op in operands if op.type == X86_OP_REG]
        widths = [reg[:3] for reg in regs if reg.startswith(("xmm", "ymm", "zmm"))]
        mem = [op for op in operands if op.type == X86_OP_MEM]
        if widths:
            width = max(widths, key=("xmm", "ymm", "zmm").index)
            counts[f"{ins.mnemonic}/{width}"] += 1
            if mem:
                accesses[f"{ins.mnemonic}/memory-operand-{next(i for i, op in enumerate(operands) if op.type == X86_OP_MEM)}"] += 1
        line = f"{ins.address:x} {ins.mnemonic} {ins.op_str}"
        if ins.mnemonic not in {"lea", "nop"} and any(ins.reg_name(op.mem.base) == "rsp" for op in mem):
            rsp_access.append(line)
        if ins.mnemonic in {"push", "pop", "leave"} or (regs and regs[0] == "rsp" and operands[0].type == X86_OP_REG):
            frame_updates.append(line)
    if used != len(code):
        raise AssertionError(f"Capstone incomplete: {path}/{symbol}")
    return dict(symbol=symbol, sha256=hashlib.sha256(code).hexdigest(), decoded_bytes=used,
                simd_operands=dict(sorted(counts.items())), memory_operands=dict(sorted(accesses.items())),
                explicit_rsp_accesses=rsp_access, stack_updates=frame_updates)


def main() -> None:
    report = Path(__file__).resolve().parents[1] / "reports"
    receipts = json.loads((report / "a1.json").read_text())
    rows = []
    for target in receipts["rows"]:
        symbols = target["scope_symbols"]
        bodies = [audit(Path(target["artifact"]), name) for name in symbols]
        rows.append(dict(run_id=target["run_id"], label=target["label"], bodies=bodies))
    (report / "a1-independent-decode.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
