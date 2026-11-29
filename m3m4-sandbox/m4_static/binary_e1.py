"""Read-only ELF extraction. No shared object is ever loaded or executed."""
import hashlib
import io
import os
import re
import subprocess
from pathlib import Path

from elftools.common.exceptions import ELFError
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection

from . import disasm_e2_e3 as x86
from collections.abc import Iterable
from typing import Any, Protocol
from .schema import SIMD_FIELDS, STACK_FIELDS, attach_fields, empty_record

Record = dict[str, Any]
Symbols = dict[str, set[tuple[int, int, int]]]
Rows = list[tuple[int, str, str]]


class Backend(Protocol):
    REF: re.Pattern[str]
    DISPATCH: set[str]
    def parse(self, raw: str, start: int, data: bytes) -> Rows: ...
    def normalized(self, rows: Rows) -> str: ...
    def classify(self, rows: Rows) -> dict[str, int]: ...
    def flow(self, rows: Rows, jumps: dict[int, list[int]]) -> tuple[int | None, int | None, set[int]]: ...
    def jump_tables(self, rows: Rows, elf: ELFFile) -> dict[int, list[int]]: ...
    def disassembler_flags(self) -> list[str]: ...


BACKENDS: dict[str, Backend] = {"EM_X86_64": x86}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def functions(elf: ELFFile) -> Symbols:
    result = {}
    for table_name in (".symtab", ".dynsym"):
        table = elf.get_section_by_name(table_name)
        if table is None:
            continue
        for item in table.iter_symbols():
            if (item["st_info"]["type"] != "STT_FUNC" or not item["st_size"]
                    or not isinstance(item["st_shndx"], int)):
                continue
            entry = (item["st_value"], item["st_size"], item["st_shndx"])
            result.setdefault(item.name, set()).add(entry)
    return result


def body(path: Path, blob: bytes, elf: ELFFile, symbols: Symbols, name: str,
         backend: Backend) -> tuple[Rows, str, str, str]:
    entries = symbols.get(name, set())
    if len(entries) != 1:
        raise ValueError("missing or ambiguous function symbol: " + name)
    ((addr, size, section_index),) = entries
    section = elf.get_section(section_index)
    offset = addr - section["sh_addr"]
    if not section["sh_flags"] & 4 or offset < 0 or offset + size > section["sh_size"]:
        raise ValueError("symbol range outside executable section")
    file_pos = section["sh_offset"] + offset
    data = blob[file_pos:file_pos + size]
    command = ["objdump", "-d", "-z", "-w", *backend.disassembler_flags(), "-j", section.name,
               "--start-address=" + str(addr), "--stop-address=" + str(addr + size), "--", str(path)]
    raw = subprocess.run(command, check=True, capture_output=True, text=True,
                         env=dict(os.environ, LC_ALL="C")).stdout
    rows = backend.parse(raw, addr, data)
    return rows, raw, sha(data), sha(backend.normalized(rows).encode())


def relocation_names(elf: ELFFile) -> dict[int, str]:
    names = {}
    for sec in elf.iter_sections():
        if isinstance(sec, RelocationSection):
            table = elf.get_section(sec["sh_link"])
            for reloc in sec.iter_relocations():
                idx = reloc["r_info_sym"]
                if idx and reloc.entry.get("r_addend", 0) == 0:
                    names[reloc["r_offset"]] = table.get_symbol(idx).name
    return names


def references(args: str, relocs: dict[int, str], backend: Backend) -> list[str]:
    if "#" in args:
        slot = re.search(r"#\s*([0-9a-f]+)\b", args)
        if slot and int(slot[1], 16) in relocs:
            return [relocs[int(slot[1], 16)]]
    # Ignore nearest-symbol annotations with offsets, especially across GOT slots.
    return [ref.split("@")[0] for ref in backend.REF.findall(args) if "+" not in ref and "-" not in ref]


def analyze(path: str | Path, symbol: str | None = None, *, target: str | None = None,
            config: str | None = None) -> Record:
    path = Path(path).resolve()
    record = empty_record(path, symbol or "UNKNOWN", target, config)
    try:
        blob = path.read_bytes()
        record["so_sha256"] = sha(blob)
        elf = ELFFile(io.BytesIO(blob))
        record["architecture"] = elf["e_machine"]
        ident = elf.header["e_ident"]
        # Preserve all ABI-discriminating ELF header bits (including RISC-V float ABI).
        order = "LE" if elf.little_endian else "BE"
        record["abi"] = (f"ELF{elf.elfclass}-{order}:{ident['EI_OSABI']}:"
                         f"v{ident['EI_ABIVERSION']}:flags=0x{elf['e_flags']:x}")
        backend = BACKENDS.get(elf["e_machine"])
        if backend is None or elf["e_type"] not in {"ET_DYN", "ET_EXEC"}:
            raise ValueError("unsupported architecture or unlinked artifact")
        symbols = functions(elf)
        if symbol is None:
            candidates = [x for x in symbols if x + "_argv" in symbols and x + "_metadata" in symbols]
            if len(candidates) != 1:
                raise ValueError("cannot infer unique exported kernel entry")
            symbol = candidates[0]
            record["symbol"] = symbol
        relocs = relocation_names(elf)
        todo, bodies, raws, sites = [symbol], {}, [], []
        uncovered_dispatch = False
        uncertain_reachability = False
        while todo:
            name = todo.pop()
            if name in bodies:
                continue
            rows, raw, machine, normalized = body(path, blob, elf, symbols, name, backend)
            jumps = backend.jump_tables(rows, elf)
            # A tail jump through a relocated GOT slot naming a function exits this body.
            for addr, op, args in rows:
                if op == "jmp" and "[rip" in args and any(
                        ref in symbols or ref in backend.DISPATCH for ref in references(args, relocs, backend)):
                    jumps[addr] = []
            frame, memory, reached = backend.flow(rows, jumps)
            uncertain_reachability |= memory is None
            refs = set()
            body_sites = []
            for addr, op, args in rows:
                if addr not in reached:
                    continue
                for ref in references(args, relocs, backend):
                    ref = ref.split("@")[0]
                    if ref in backend.DISPATCH and op in {"call", "jmp"}:
                        body_sites.append(dict(symbol=name, offset=addr - rows[0][0], callee=ref))
                    if (ref in symbols and ref != name and
                        (ref.startswith(symbol + "_par_for") or ref.startswith(symbol + ".")
                         or ref.startswith(symbol + "_omp_outlined"))):
                        refs.add(ref)
            if body_sites and not refs:
                uncovered_dispatch = True
            sites.extend(body_sites)
            todo.extend(sorted(refs))
            raws.append(raw)
            bodies[name] = dict(machine_sha256=machine, normalized_sha256=normalized,
                                simd=backend.classify(rows), frame_bytes=frame, memory_ops=memory)
        record.update(bodies=bodies, raw_disassembly="\n".join(raws), parallel_sites=(None if uncertain_reachability and not sites else sites),
                      scope_symbols=list(bodies), machine_sha256=bodies[symbol]["machine_sha256"],
                      normalized_sha256=bodies[symbol]["normalized_sha256"])
        if uncovered_dispatch:
            raise ValueError("parallel dispatch with unresolved outlined body")
        record["scope_sha256"] = sha("\n".join(
            name + " " + bodies[name]["machine_sha256"] for name in sorted(bodies)).encode())
        record["simd"] = {key: sum(b["simd"][key] for b in bodies.values()) for key in SIMD_FIELDS}
        # Maximum fixed frame of any scoped body, never a sum of simultaneous worker stacks.
        # Explicit stack memory counts sum instruction sites over distinct bodies.
        for key, combine in (("frame_bytes", max), ("memory_ops", sum)):
            values = [b[key] for b in bodies.values()]
            record["stack"][key] = None if None in values else combine(values)
    except (OSError, ELFError, ValueError, subprocess.SubprocessError) as exc:
        record["error"] = str(exc)
    return attach_fields(record)


def identity(a: Record, b: Record) -> str:
    if any(not a.get(k) or a[k] != b.get(k) for k in ("architecture", "abi")):
        return "KERNEL_IDENTITY_UNKNOWN"
    if a.get("so_sha256") and a["so_sha256"] == b.get("so_sha256") and a["symbol"] == b["symbol"]:
        return "SO_IDENTICAL_TO_BASELINE"
    if not a.get("scope_sha256") or not b.get("scope_sha256") or a["symbol"] != b["symbol"]:
        return "KERNEL_IDENTITY_UNKNOWN"
    if a["scope_sha256"] == b["scope_sha256"]:
        return "KERNEL_IDENTICAL_TO_BASELINE"
    return "KERNEL_CODE_CHANGED"


def compare(candidate: Record, baseline: Record, prior: Iterable[Record] = ()) -> Record:
    """Compare matched contracts. Prior is an iterable of analyzed candidate dicts."""
    status = identity(candidate, baseline)
    source = next((p.get("candidate_id") or p["path"] for p in prior
                   if identity(candidate, p) in {"SO_IDENTICAL_TO_BASELINE", "KERNEL_IDENTICAL_TO_BASELINE"}), None)
    comparable = all(candidate.get(k) and candidate[k] == baseline.get(k)
                     for k in ("architecture", "abi", "target", "config", "symbol", "schema_version"))
    comparable = bool(comparable and candidate.get("scope_sha256") and baseline.get("scope_sha256"))
    deltas, ratios = {}, {}
    for group, keys in (("simd", SIMD_FIELDS), ("stack", STACK_FIELDS)):
        for key in keys:
            c, b = candidate[group][key], baseline[group][key]
            known = comparable and c is not None and b is not None
            deltas[key] = c - b if known else None
            if group == "stack":
                ratios[key] = c / b if known and b else None
    return attach_fields(dict(candidate, identity_status="IDENTICAL_TO_PRIOR_CANDIDATE" if source else status,
                baseline_identity_status=status, prior_source=source, deltas=deltas, ratios=ratios,
                comparability="COMPARABLE" if comparable else "NOT_COMPARABLE"))

