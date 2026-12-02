"""Real ELF fixtures are only assembled/linked and disassembled, never loaded."""
import base64
import gzip
import hashlib
import json
from pathlib import Path



from m4_static.binary_e1 import analyze, compare
from m4_static.schema import serialize
from m4_static.disasm_e2_e3 import classify, flow


def fixture_elf(root: Path, worker_op: str = "vaddps", noise: int = 1) -> Path:
    root.mkdir()
    source = root / "kernel.S"
    source.write_text(f"""
.text
.globl example
.type example,@function
example:
    push %rbp
    mov %rsp,%rbp
    sub $32,%rsp
    mov %rax,-8(%rbp)
    lea -16(%rbp),%rax
    mov example_par_for_task@GOTPCREL(%rip),%rsi
    call halide_do_par_for@PLT
    leave
    ret
.size example,.-example
.globl example_par_for_task
.type example_par_for_task,@function
example_par_for_task:
    {worker_op} %ymm0,%ymm1,%ymm2
    vmovaps (%rsi),%xmm2
    vmovaps %xmm2,(%rsi)
    vaddsd %xmm0,%xmm1,%xmm2
    ret
.size example_par_for_task,.-example_par_for_task
.globl unrelated_par_for_other
.type unrelated_par_for_other,@function
unrelated_par_for_other:
    vaddps %zmm0,%zmm1,%zmm2
    ret
.size unrelated_par_for_other,.-unrelated_par_for_other
.globl example_argv,example_metadata
.type example_argv,@function
.type example_metadata,@function
example_argv:
    ret
.size example_argv,.-example_argv
example_metadata:
    ret
.size example_metadata,.-example_metadata
.data
.byte {noise}
.section .note.GNU-stack,"",@progbits
""", newline="\n")
    path = root / "kernel.so"
    # Replay the exact source-matched ELF built in the original M4-A1 unit test.
    fixtures = json.loads((Path(__file__).parent / "fixtures/m4-elf-v1.json").read_text())
    row = fixtures[hashlib.sha256(source.read_bytes()).hexdigest()]
    data = gzip.decompress(base64.b64decode(row["gzip_b64"]))
    assert hashlib.sha256(data).hexdigest() == row["sha256"]
    path.write_bytes(data)
    return path


def test_elf_scope_identity_and_deltas(tmp_path: Path) -> None:
    opts = dict(target="x86", config="inputs/compiler/options")
    a = analyze(fixture_elf(tmp_path / "a"), **opts)
    b = analyze(fixture_elf(tmp_path / "b", noise=2), **opts)
    c = analyze(fixture_elf(tmp_path / "c", worker_op="vsubps"), **opts)
    assert a["error"] is None
    assert a["scope_symbols"] == ["example", "example_par_for_task"]
    assert a["STATIC_VECTOR_INSN_COUNT"] == 3
    assert [a[k] for k in ("XMM","YMM","ZMM")] == [2,1,0]
    assert [a[k] for k in ("STATIC_VECTOR_LOAD_COUNT","STATIC_VECTOR_STORE_COUNT",
                            "STATIC_VECTOR_ARITH_COUNT","SCALAR_SIMD_INSN_COUNT")] == [1,1,1,1]
    assert a["STACK_FRAME_BYTES"] == 40 and a["STACK_MEMORY_OP_COUNT"] == 1
    assert a["PARALLEL_CODEGEN"] == "PARALLEL_REGION_GENERATED"
    assert compare(a,a)["identity_status"] == "SO_IDENTICAL_TO_BASELINE"
    assert a["so_sha256"] != b["so_sha256"]
    assert compare(a,b)["identity_status"] == "KERNEL_IDENTICAL_TO_BASELINE"
    assert compare(a,c)["identity_status"] == "KERNEL_CODE_CHANGED"
    assert compare(a,c,[b])["prior_source"] == b["path"]
    assert compare(a,c)["STATIC_VECTOR_INSN_COUNT_DELTA"] == 0
    assert compare(a,dict(c, target="different"))["STACK_FRAME_BYTES_DELTA"] == "NOT_COMPARABLE"
    assert compare(a,c)["STACK_FRAME_BYTES_RATIO"] == 1
    unrelated = analyze(a["path"], "unrelated_par_for_other", **opts)
    assert unrelated["PARALLEL_CODEGEN"] == "PARALLEL_REGION_NOT_FOUND"
    assert unrelated["STACK_FRAME_BYTES"] == 0
    assert compare(unrelated, unrelated)["STACK_FRAME_BYTES_RATIO"] == "UNAVAILABLE"


def test_unknown_and_scalar(tmp_path: Path) -> None:
    missing = analyze(tmp_path / "missing.so")
    assert serialize(missing)["XMM"] == "UNAVAILABLE"
    assert missing["PARALLEL_CODEGEN"] == "PARALLEL_CODEGEN_UNKNOWN"
    assert missing["SPILL_STATUS"] == "UNKNOWN"
    assert classify([(1,"vmovddup","xmm0,QWORD PTR [rax]")])["xmm"] == 1
    assert classify([(1,"vmovlpd","xmm0,xmm1,QWORD PTR [rax]")])["scalar"] == 1
    assert flow([(0,"sub","rsp,rax"), (1,"ret","")])[0] is None
    assert flow([(0,"jmp","rax")])[:2] == (None,None)



def test_sysv_stack_alignment() -> None:
    assert flow([(0,"and","rsp,0xfffffffffffffff0"), (1,"ret","")])[0] == 8
    assert flow([(0,"sub","rsp,4"), (1,"and","rsp,-8"), (2,"ret","")])[0] == 8
    assert flow([(0,"push","rbp"), (1,"and","rsp,-16"), (2,"ret","")])[0] == 8
    assert flow([(0,"lea","rsp,[rsp-0x28]"), (1,"lea","rsp,[rsp+0x28]"), (2,"ret","")])[0] == 40
    for operand in ("rsp,-32", "rsp,0xffffffffffffffc0", "rsp,-12"):
        assert flow([(0,"and",operand), (1,"ret","")])[0] is None
    assert flow([(0,"sub","esp,32"), (1,"ret","")])[0] is None
