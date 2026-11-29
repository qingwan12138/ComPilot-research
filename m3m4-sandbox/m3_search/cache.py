"""Run-local memoization. Static evidence and V/E receipts have separate stores."""
from __future__ import annotations

import copy
import math
from dataclasses import asdict, dataclass
from typing import Any

from .keys import KernelCodeKey, MeasurementCacheKey, canonical_json, require_identity


@dataclass(frozen=True)
class CacheHit:
    source: str
    result: dict[str, Any]
    status: str = "DUPLICATE_ARTIFACT"


class ArtifactMemo:
    def __init__(self) -> None:
        self._static: dict[KernelCodeKey, dict[str, Any]] = {}
        self._verified: dict[MeasurementCacheKey, CacheHit] = {}

    def static_get(self, key: KernelCodeKey) -> dict[str, Any] | None:
        if not isinstance(key, KernelCodeKey):
            raise TypeError("KernelCodeKey required for static reuse")
        return copy.deepcopy(self._static.get(key))

    def static_put(self, key: KernelCodeKey, evidence: dict[str, Any]) -> None:
        if not isinstance(key, KernelCodeKey) or not isinstance(evidence, dict):
            raise TypeError("Expected kernel identity and static evidence")
        # An M4 compare() record also contains file identity, reference-relative
        # deltas and ratios. Those must be recomputed for each artifact/baseline.
        intrinsic_fields = {
            "instructions", "architecture", "ARCHITECTURE", "scope_symbols", "SCOPE_SYMBOLS",
            "bodies", "simd", "stack", "XMM", "YMM", "ZMM", "PARALLEL_CODEGEN",
            "PARALLEL_SITES", "parallel_sites", "STACK_FRAME_BYTES", "STACK_MEMORY_OP_COUNT",
            "SCALAR_SIMD_INSN_COUNT", "UNCLASSIFIED_SIMD_INSN_COUNT", "KernelCodeKey",
            "STATIC_VECTOR_INSN_COUNT", "STATIC_VECTOR_LOAD_COUNT", "STATIC_VECTOR_STORE_COUNT",
            "STATIC_VECTOR_ARITH_COUNT", "SPILL_STATUS",
        }
        projected = {name: value for name, value in evidence.items() if name in intrinsic_fields}
        if not projected:
            return
        canonical_json(projected)
        self._static.setdefault(key, copy.deepcopy(projected))

    def lookup(self, key: MeasurementCacheKey) -> CacheHit | None:
        if not isinstance(key, MeasurementCacheKey):
            return None
        return copy.deepcopy(self._verified.get(key))

    def remember(self, key: MeasurementCacheKey, source: str, result: dict[str, Any]) -> None:
        if not isinstance(key, MeasurementCacheKey):
            raise TypeError("MeasurementCacheKey required for verification and measurement reuse")
        require_identity(source)
        if result.get("validation_status") != "VALID" or result.get("measurement_status") != "CONFIRMED":
            raise ValueError("V/E reuse requires valid independent verification and confirmed measurement")
        for field in ("measurement_ref", "validation_ref"):
            require_identity(result.get(field))
        blocks = result.get("paired_blocks")
        if not isinstance(blocks, (tuple, list)) or not blocks or not all(
                isinstance(block, (tuple, list)) and len(block) == 2 and all(
                    type(v) in (int, float) and math.isfinite(v) and v > 0 for v in block)
                for block in blocks):
            raise ValueError("Exact reuse requires finite positive paired blocks")
        canonical_json(result)
        self._verified.setdefault(key, CacheHit(source, copy.deepcopy(result)))

    def to_dict(self) -> dict[str, Any]:
        return {"version": 1,
                "static": [{"key": asdict(k), "evidence": copy.deepcopy(v)} for k, v in
                           sorted(self._static.items(), key=lambda item: item[0].digest)],
                "verified": [{"key": asdict(k), "source": v.source, "result": copy.deepcopy(v.result)}
                             for k, v in sorted(self._verified.items(), key=lambda item: item[0].digest)]}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ArtifactMemo:
        if data.get("version") != 1:
            raise ValueError("Unsupported memoization checkpoint")
        memo = cls()
        for row in data["static"]:
            memo.static_put(KernelCodeKey(**row["key"]), row["evidence"])
        for row in data["verified"]:
            memo.remember(MeasurementCacheKey.from_dict(row["key"]), row["source"], row["result"])
        return memo
