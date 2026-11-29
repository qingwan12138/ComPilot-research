"""Audit sealed P1 receipts and repeat extraction. No binary is loaded or executed."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from elftools.elf.elffile import ELFFile

SANDBOX = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SANDBOX))
from m4_static.binary_e1 import analyze, compare

FROZEN = SANDBOX.parent / "feasibility-v1.1"
BATCH = FROZEN / "P1-Batch1"
REPORT = SANDBOX / "reports" / "a1.json"
WORK = Path("/tmp/m4-work/a1")


def read(path: Path) -> Any:
    return json.loads(path.read_text())


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def elf_range(path: Path, name: str) -> str:
    """Independent ELF symbol-to-file-offset calculation, never dlopen."""
    with path.open("rb") as handle:
        elf = ELFFile(handle)
        table = elf.get_section_by_name(".dynsym")
        symbols = table.get_symbol_by_name(name) or []
        if len(symbols) != 1:
            raise ValueError(f"Ambiguous independent ELF symbol: {name}")
        sym = symbols[0]
        sec = elf.get_section(sym["st_shndx"])
        start = sym["st_value"] - sec["sh_addr"]
        length = sym["st_size"]
        assert length > 0 and start >= 0 and start + length <= sec["sh_size"]
        return hashlib.sha256(sec.data()[start:start + length]).hexdigest()


def dump_row(run_id: str, label: str, path: Path, digest: str, symbol: str,
             contract: str, target: str, baseline: dict[str, Any] | None,
             previous: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    if sha(path) != digest:
        raise ValueError(f"Corrupt sealed object {path}")
    record = analyze(path, symbol, target=target, config=contract)
    repeat = analyze(path, symbol, target=target, config=contract)
    if record != repeat:
        raise ValueError(f"Non-deterministic extraction: {run_id}/{label}")
    assert record["so_sha256"] == digest
    assert record["machine_sha256"] == elf_range(path, symbol)
    folder = WORK / run_id
    folder.mkdir(parents=True, exist_ok=True)
    disassembly = folder / f"{label}-{digest[:12]}.asm"
    disassembly.write_text(record["raw_disassembly"])
    result = compare(record, record if baseline is None else baseline, prior=previous)
    row = {k: v for k, v in result.items() if k != "raw_disassembly"}
    row.update(run_id=run_id, label=label, artifact=str(path), symbol=symbol,
               artifact_sha256=digest, same_on_repeat=True, independently_verified_entry=True,
               disassembly=str(disassembly), disassembly_sha256=sha(disassembly))
    return row, record


def main() -> None:
    start = time.perf_counter()
    rows: list[dict[str, Any]] = []
    seals: dict[str, int] = {}
    retention: dict[str, Any] = {}
    target = sha(FROZEN / "target_profile.yaml")
    receipts = sorted((BATCH / "evidence/completed").glob("*.json"))
    for receipt in receipts:
        sealed = read(receipt)
        run_id = sealed["run"]
        run = BATCH / "runs" / run_id
        for filename, expected in sealed["files"].items():
            if sha(Path(filename)) != expected:
                raise ValueError(f"Receipt mismatch: {filename}")
        seals[run_id] = len(sealed["files"])
        setup = read(run / "backend-setup.json")
        assert read(run / "checkpoint.json")["completed"]
        generator = Path(setup["source"])
        symbol = generator.name.removesuffix("_generator.cpp")
        base_rows = [json.loads(line) for line in (run / "confirmation/times.jsonl").read_text().splitlines()]
        base_ids = {r["sha256"] for r in base_rows if r["arm"] == "baseline"}
        if len(base_ids) != 1:
            raise ValueError(f"Ambiguous paired baseline: {run_id}")
        base_id = base_ids.pop()
        objects = Path(sealed["audit"]["physical_store"]) / "objects"
        retained = set(sealed["audit"]["objects"])
        base_path = objects / base_id if base_id in retained else FROZEN / "P0.5/verify/bin" / (symbol + ".so")
        contract = json.dumps([setup["kernel"], setup["size"], sha(generator),
                               setup["server_sha256"], setup["execution_profile_sha256"],
                               sha(BATCH / "freeze/environment-sha256.json")])
        base_row, base = dump_row(run_id, "base", base_path, base_id, symbol, contract, target, None, [])
        rows.append(base_row)
        seen = {base_id}
        previous: list[dict[str, Any]] = []
        aliases: dict[str, list[str]] = {}
        discarded: set[str] = set()
        for record in sorted(run.glob("p*/candidate.json")):
            candidate = read(record)
            digest = candidate.get("object")
            if not digest:
                continue
            if digest not in retained:
                discarded.add(digest)
                continue
            label = record.parent.name
            aliases.setdefault(digest, []).append(label)
            if digest in seen:
                continue
            assert candidate["baseline_sha256"] == base_id
            row, extracted = dump_row(run_id, label, objects / digest, digest, symbol, contract, target, base, previous)
            rows.append(row)
            previous.append(extracted)
            seen.add(digest)
        if retained - seen:
            raise ValueError(f"Unattributed retained object: {retained - seen}")
        retention[run_id] = dict(retained=sorted(retained), aliases=aliases, historical_nonretained=sorted(discarded))
    result = dict(rows=rows, verified_receipt_entries=seals, retention=retention,
                  scope="sealed runs only; paired baseline and all retained object hashes",
                  B=0, S=0, V=0, E=0, H_seconds=time.perf_counter() - start)
    REPORT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(receipts)} receipts; {sum(seals.values())} checksums; {len(rows)} repeated extractions -> {REPORT}")


if __name__ == "__main__":
    main()
