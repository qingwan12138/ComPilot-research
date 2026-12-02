"""Read-only cross-module checks on a retained ELF. No native code is executed."""
from pathlib import Path
import base64
import gzip
import hashlib
import json

from m4_static.binary_e1 import analyze, compare
from m4_static.formatter import CodegenEvent, append_feedback
from m4_static.llvm_remarks_e4 import feedback, map_remarks, parse_text


def test_unattributable_remarks_leave_codegen_evidence_available(tmp_path) -> None:
    fixture = json.loads((Path(__file__).parent/"fixtures/phase1-3mm-baseline-elf.json").read_text())
    raw = gzip.decompress(base64.b64decode(fixture["gzip_b64"]))
    assert hashlib.sha256(raw).hexdigest() == fixture["sha256"]
    path = tmp_path / "function_3mm_MEDIUM.so"
    path.write_bytes(raw)
    record = analyze(path, target="frozen-x86-avx", config="sealed/3mm-MEDIUM/baseline")
    result = compare(record, record)
    metadata = feedback(map_remarks(parse_text("remark: <unknown>:0:0: loop not vectorized"), record["symbol"]))
    assert metadata["LLVM_REMARKS"] == "UNAVAILABLE"
    assert result["KERNEL_SYMBOL"] == "function_3mm_MEDIUM"
    assert result["STATIC_VECTOR_INSN_COUNT"] == 3
    assert result["STACK_FRAME_BYTES"] == 56
    assert result["SPILL_STATUS"] == "UNKNOWN"
    original = "Existing result: speedup 1.00x [uncertain]."
    rendered = append_feedback(original, CodegenEvent.from_record(result))
    assert rendered.startswith(original) and "identical" in rendered
    assert "LLVM" not in rendered and "<schedule>" not in rendered
