"""M4 evidence contract. serialize() emits explicit UNKNOWN / UNAVAILABLE sentinels."""
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "m4.static/1.1"
SIMD_FIELDS = ("xmm", "ymm", "zmm", "load", "store", "arithmetic", "scalar", "unclassified")
STACK_FIELDS = ("frame_bytes", "memory_ops")
METRICS = dict(xmm="XMM", ymm="YMM", zmm="ZMM", load="STATIC_VECTOR_LOAD_COUNT",
               store="STATIC_VECTOR_STORE_COUNT", arithmetic="STATIC_VECTOR_ARITH_COUNT",
               scalar="SCALAR_SIMD_INSN_COUNT", unclassified="UNCLASSIFIED_SIMD_INSN_COUNT",
               frame_bytes="STACK_FRAME_BYTES", memory_ops="STACK_MEMORY_OP_COUNT")
Record = dict[str, Any]


def empty_record(path: Path, symbol: str, target: str | None, config: str | None) -> Record:
    return dict(schema_version=SCHEMA_VERSION, path=str(path), symbol=symbol, target=target,
                config=config, architecture=None, abi=None, so_sha256=None, machine_sha256=None,
                normalized_sha256=None, scope_sha256=None, scope_symbols=[], bodies={},
                raw_disassembly=None, parallel_sites=None, simd=dict.fromkeys(SIMD_FIELDS),
                stack=dict.fromkeys(STACK_FIELDS), error=None)


def available(value: Any) -> Any:
    return "UNAVAILABLE" if value is None else value


def serialize(record: Record) -> Record:
    """Portable evidence only. Raw disassembly and backend details are separately archived."""
    sites = record["parallel_sites"]
    parallel = ("PARALLEL_CODEGEN_UNKNOWN" if sites is None else
                "PARALLEL_REGION_GENERATED" if sites else "PARALLEL_REGION_NOT_FOUND")
    output = dict(SCHEMA_VERSION=SCHEMA_VERSION, ARCHITECTURE=available(record["architecture"]),
                  ABI=available(record.get("abi")), TARGET=available(record["target"]), COMPILE_CONFIG=available(record["config"]),
                  SO_SHA256=available(record["so_sha256"]), KERNEL_SYMBOL=record["symbol"],
                  KernelCodeKey=dict(symbol=record["symbol"], architecture=available(record["architecture"]),
                                     abi=available(record.get("abi")), machine_sha256=available(record["machine_sha256"]),
                                     normalized_sha256=available(record["normalized_sha256"]),
                                     scope_sha256=available(record["scope_sha256"])),
                  SCOPE_SYMBOLS=record["scope_symbols"], SPILL_STATUS="UNKNOWN",
                  PARALLEL_CODEGEN=parallel, PARALLEL_SITES=available(sites),
                  IDENTITY_STATUS=record.get("identity_status", "KERNEL_IDENTITY_UNKNOWN"),
                  PRIOR_SOURCE=available(record.get("prior_source")),
                  COMPARABILITY=record.get("comparability", "NOT_COMPARABLE"))
    metrics = {**record["simd"], **record["stack"]}
    output.update({label: available(metrics[key]) for key, label in METRICS.items()})
    widths = [metrics[key] for key in ("xmm", "ymm", "zmm")]
    output["STATIC_VECTOR_INSN_COUNT"] = sum(widths) if None not in widths else "UNAVAILABLE"
    if "deltas" in record:
        comparable = record["comparability"] == "COMPARABLE"
        for key, label in METRICS.items():
            output[label + "_DELTA"] = available(record["deltas"][key]) if comparable else "NOT_COMPARABLE"
        widths = [record["deltas"][key] for key in ("xmm", "ymm", "zmm")]
        output["STATIC_VECTOR_INSN_COUNT_DELTA"] = (
            sum(widths) if None not in widths else ("UNAVAILABLE" if comparable else "NOT_COMPARABLE"))
        for key in STACK_FIELDS:
            output[METRICS[key] + "_RATIO"] = available(record["ratios"][key]) if comparable else "NOT_COMPARABLE"
    return output


def attach_fields(record: Record) -> Record:
    record.update(serialize(record))
    return record

