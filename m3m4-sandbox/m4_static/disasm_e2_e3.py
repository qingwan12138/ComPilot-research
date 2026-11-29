"""Intel syntax x86-64 backend. Metrics are static, per emitted instruction."""
import re
from elftools.elf.elffile import ELFFile
from collections import deque

Rows = list[tuple[int, str, str]]
from .schema import SIMD_FIELDS

LINE = re.compile(r"^\s*([0-9a-f]+):\s*((?:[0-9a-f]{2}\s+)+)\s*(\S+)(?:\s+(.*))?$")
REF = re.compile(r"<([^>]+)>")
BRANCH = re.compile(r"^([0-9a-f]+)\s+<")
REG = re.compile(r"\b([xyz]mm)\d+\b")
MEM = re.compile(r"\[([^\]]+)\]")
SCALAR = re.compile(r"(?:ss|sd|sh)(?:2[a-z0-9]+)?$")
PACKED = re.compile(r"(?:ps|pd|ph)(?:2[a-z0-9]+)?$")
INTEGER = re.compile(r"^p(?:add|sub|mul|avg|min|max|abs|sign|and|or|xor|cmp|test|shuf|unpck|pack|blend|align|broadcast|extr|ins|sll|srl|sra|mov|hadd|hsub|sad|madd|erm|conflict|compress|expand|ternlog|opcnt|lzcnt)")
ARITH = re.compile(r"^(?:p?(?:add|sub|mul|div|min|max|avg|abs|madd|hadd|hsub)|f(?:n?madd|n?msub)|sqrt|rsqrt|rcp)")
DISPATCH = {"halide_do_par_for", "halide_do_parallel_tasks", "GOMP_parallel", "__kmpc_fork_call", "halide_do_loop_task", "pthread_create",
            "GOMP_parallel_start", "GOMP_parallel_loop_static", "GOMP_parallel_loop_dynamic",
            "GOMP_parallel_loop_guided", "GOMP_parallel_loop_runtime", "__kmpc_fork_teams"}


def parse(raw: str, start: int, data: bytes) -> Rows:
    rows = []
    pos = 0
    for line in raw.splitlines():
        match = LINE.match(line)
        if not match:
            continue
        addr, hexbytes, mnemonic, operands = match.groups()
        addr = int(addr, 16)
        chunk = bytes.fromhex(hexbytes)
        if addr != start + pos or chunk != data[pos:pos + len(chunk)]:
            raise ValueError("non-contiguous disassembly or mismatching symbol bytes")
        if mnemonic in {"(bad)", ".byte"}:
            raise ValueError("undecoded instruction")
        rows.append((addr, mnemonic, operands or ""))
        pos += len(chunk)
    if pos != len(data) or not rows:
        raise ValueError("incomplete disassembly")
    return rows


def normalized(rows: Rows) -> str:
    entries = []
    for _, op, args in rows:
        args = re.sub(r"\b[0-9a-f]+ <([^>]+)>", r"<\1>", args)
        if "#" in args:
            args, comment = args.split("#", 1)
            if "[rip" in args and "<" in comment:
                args = re.sub(r"\[rip[^]]*\]", comment.strip(), args)
        entries.append(op + " " + " ".join(args.split()))
    return "\n".join(entries)


def classify(rows: Rows) -> dict[str, int]:
    counts = dict.fromkeys(SIMD_FIELDS, 0)
    for _, op, annotated in rows:
        args = annotated.split("#")[0]
        widths = REG.findall(args)
        if not widths:
            continue
        width = max(widths, key=("xmm", "ymm", "zmm").index)
        mnemonic = op.removeprefix("v")
        # Broadcasts produce a full vector, including broadcastss/broadcastsd.
        if mnemonic.startswith(("broadcast", "pbroadcast")):
            pass
        elif mnemonic.startswith(("insert", "extract", "movddup", "movsldup", "movshdup")):
            pass
        elif SCALAR.search(mnemonic) or mnemonic in {"movd", "movq", "pextrd", "pextrq", "pinsrd", "pinsrq", "movlpd", "movhpd", "movlps", "movhps"}:
            counts["scalar"] += 1
            continue
        elif not (width != "xmm" or PACKED.search(mnemonic) or INTEGER.match(mnemonic)
                  or mnemonic.startswith(("movdqa", "movdqu", "movntdq", "shufp", "unpck", "blend"))):
            counts["unclassified"] += 1
            continue
        counts[width] += 1
        # Disjoint categories. Fused memory arithmetic is arithmetic.
        operands = args.split(",")
        if mnemonic.startswith(("mov", "broadcast", "pbroadcast", "gather", "scatter", "extract", "insert", "pextr", "pinsr")):
            if "[" in operands[0]:
                counts["store"] += 1
            elif "[" in args:
                counts["load"] += 1
        elif ARITH.match(mnemonic):
            counts["arithmetic"] += 1
    return counts


def flow(rows: Rows, jumps: dict[int, list[int]] | None = None) -> tuple[int | None, int | None, set[int]]:
    """Track explicit stack depth and a proven frame pointer across direct CFG edges.

    Frame = maximum explicit decrement relative to entry RSP (incl. saved registers,
    excl. caller return address, red zone, callees). A conflicting state, unknown
    RSP write, or indirect jump makes frame depth unavailable. Memory ops count
    explicit RSP- or established RBP-relative operands, once per instruction.
    """
    index = {addr: i for i, (addr, _, _) in enumerate(rows)}
    seen, accesses, reached = {}, set(), set()
    todo = deque([(0, 0, None)])
    peak = 0
    unknown_frame = unknown_mem = False
    while todo:
        i, depth, bp = todo.popleft()
        if i in seen:
            old_depth, old_bp = seen[i]
            merged = (depth if depth == old_depth else None, bp if bp == old_bp else None)
            if merged == seen[i]:
                continue
            depth, bp = merged
        seen[i] = (depth, bp)
        addr, op, annotation = rows[i]
        reached.add(addr)
        args = annotation.split("#")[0].strip()
        dest, _, src = args.partition(",")
        if op not in {"lea", "nop"} and "nop " not in args:
            for operand in MEM.findall(args):
                if re.search(r"\b(?:rsp|esp)\b", operand):
                    accesses.add(addr)
                elif re.search(r"\b(?:rbp|ebp)\b", operand) and bp is not None:
                    accesses.add(addr)
        if op in {"push", "pushf", "pushfq", "pop", "popf", "popfq"}:
            if depth is not None:
                depth += 8 if op.startswith("push") else -8
            if op == "pop" and dest == "rbp":
                bp = None
            if op == "pop" and dest == "rsp":
                depth = None
        elif op == "leave":
            depth = None if bp is None else bp - 8
            bp = None
        elif dest in {"rsp", "esp", "sp", "spl"} and op not in {"cmp", "test"}:
            imm = re.fullmatch(r"-?(?:0x[0-9a-f]+|\d+)", src)
            offset = re.fullmatch(r"\[rsp(?:([+-])(0x[0-9a-f]+|\d+))?\]", src)
            if dest != "rsp":
                # A 32-bit destination zero-extends; narrower writes truncate.
                depth = None
            elif op in {"sub", "add"} and imm and depth is not None:
                delta = int(src, 0)
                if delta >= 1 << 63:
                    delta -= 1 << 64
                depth += delta if op == "sub" else -delta
            elif op == "and" and imm and depth is not None:
                # System V AMD64 ABI: entry RSP is congruent to 8 modulo 16.
                alignment = (-int(src, 0)) % (1 << 64)
                if alignment in {1, 2, 4, 8, 16}:
                    depth += (8 - depth) % alignment
                else:
                    depth = None
            elif op == "lea" and offset and depth is not None:
                step = int(offset[2], 0) if offset[2] else 0
                depth += step if offset[1] == "-" else -step
            elif op == "mov" and src == "rbp":
                depth = bp
            else:
                depth = None
        elif dest in {"rbp", "ebp", "bp", "bpl"} and op not in {"cmp", "test"}:
            bp = depth if (op, dest, src) == ("mov", "rbp", "rsp") else None
        if depth is None or depth < 0:
            unknown_frame = True
        else:
            peak = max(peak, depth)
        if op.startswith("j") or op.startswith("loop"):
            match = BRANCH.match(args)
            if match and int(match[1], 16) in index:
                todo.append((index[int(match[1], 16)], depth, bp))
            elif jumps and addr in jumps:
                todo.extend((index[target], depth, bp) for target in jumps[addr])
            elif not match:
                unknown_frame = unknown_mem = True
        if i + 1 < len(rows) and op not in {"jmp", "ud2", "hlt"} and not op.startswith("ret"):
            todo.append((i + 1, depth, bp))
    return (None if unknown_frame else peak, None if unknown_mem else len(accesses), reached)



def disassembler_flags() -> list[str]:
    return ["-M", "intel"]

def jump_tables(rows: Rows, elf: ELFFile) -> dict[int, list[int]]:
    """Resolve LLVM PIC signed-offset tables with a direct unsigned range guard."""
    result = {}
    addresses = {addr for addr, _, _ in rows}
    for i in range(4, len(rows)):
        addr, op, dst = rows[i]
        if op != "jmp" or not re.fullmatch(r"r[a-z0-9]+", dst):
            continue
        (base_addr, lea, base_args), (_, load, load_args), (_, add, add_args) = rows[i-3:i]
        base = base_args.partition(",")[0]
        slot = re.search(r"#\s*([0-9a-f]+)", base_args)
        if (lea != "lea" or "[rip" not in base_args or slot is None or add != "add"
                or add_args != dst + "," + base or load != "movsxd"):
            continue
        match = re.fullmatch(dst + r",DWORD PTR \[" + base + r"\+(\w+)\*4\]", load_args)
        if not match:
            continue
        idx = match[1]
        low = ("e" + idx[1:] if idx in {"rax","rbx","rcx","rdx","rsi","rdi"} else idx + "d")
        guards = []
        for j, (_, branch, args) in enumerate(rows):
            dest = BRANCH.match(args)
            if not dest or int(dest[1], 16) != base_addr or not j:
                continue
            guard = re.fullmatch(r"(?:" + idx + "|" + low + r"),(0x[0-9a-f]+|\d+)", rows[j-1][2])
            if branch != "jbe" or rows[j-1][1] != "cmp" or not guard:
                guards = []
                break
            guards.append(int(guard[1], 0))
        if not guards or max(guards) > 4095 or rows[i-4][1] not in {"ret", "jmp", "ud2"}:
            continue
        table, count = int(slot[1], 16), max(guards) + 1
        for sec in elf.iter_sections():
            offset = table - sec["sh_addr"]
            if sec["sh_flags"] & 2 and not sec["sh_flags"] & 1 and 0 <= offset <= sec["sh_size"] - 4 * count:
                data = sec.data()[offset:offset + 4 * count]
                targets = [table + int.from_bytes(data[j:j+4], "little", signed=True)
                           for j in range(0, len(data), 4)]
                if all(t in addresses for t in targets):
                    result[addr] = targets
                break
    return result
