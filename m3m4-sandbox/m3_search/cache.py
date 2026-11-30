"""Run-local memoization. Static evidence and V/E receipts have separate stores."""
from __future__ import annotations

import copy
from .selector import paired_reward, DEFAULT_MIN_PAIRED_BLOCKS
from dataclasses import asdict, dataclass
from typing import Any

from .keys import ArtifactCacheKey, KernelCodeKey, MeasurementCacheKey, canonical_json, require_identity


@dataclass(frozen=True)
class ArtifactSymbolKey(ArtifactCacheKey):
    symbol: str

    def __post_init__(self):
        super().__post_init__()
        require_identity(self.symbol)


@dataclass(frozen=True)
class CacheHit:
    source: str
    result: dict[str, Any]
    status: str = "DUPLICATE_ARTIFACT"


class ArtifactMemo:
    def __init__(self, min_paired_blocks=DEFAULT_MIN_PAIRED_BLOCKS) -> None:
        if type(min_paired_blocks) is not int or min_paired_blocks < 1:
            raise ValueError("min_paired_blocks must be a positive integer")
        self.min_paired_blocks = min_paired_blocks
        self._static: dict[KernelCodeKey | ArtifactSymbolKey, dict[str, Any]] = {}
        self._verified: dict[MeasurementCacheKey, CacheHit] = {}

    def static_get(self, key: KernelCodeKey | ArtifactSymbolKey) -> dict[str, Any] | None:
        if not isinstance(key, (KernelCodeKey, ArtifactSymbolKey)):
            raise TypeError("Kernel or artifact identity required for static reuse")
        return copy.deepcopy(self._static.get(key))

    def static_put(self, key: KernelCodeKey | ArtifactSymbolKey, evidence: dict[str, Any]) -> None:
        if not isinstance(key, (KernelCodeKey, ArtifactSymbolKey)) or not isinstance(evidence, dict):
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
        hit = self._verified.get(key)
        if hit and paired_reward(hit.result, self.min_paired_blocks) is not None:
            return copy.deepcopy(hit)
        return None

    def remember(self, key: MeasurementCacheKey, source: str, result: dict[str, Any]) -> None:
        if not isinstance(key, MeasurementCacheKey):
            raise TypeError("MeasurementCacheKey required for verification and measurement reuse")
        require_identity(source)
        if result.get("validation_status") != "VALID" or result.get("measurement_status") != "CONFIRMED":
            raise ValueError("V/E reuse requires valid independent verification and confirmed measurement")
        for field in ("measurement_ref", "validation_ref"):
            require_identity(result.get(field))
        if paired_reward(result, self.min_paired_blocks) is None:
            raise ValueError("Exact reuse requires qualified noise-free paired measurements")
        canonical_json(result)
        self._verified.setdefault(key, CacheHit(source, copy.deepcopy(result)))

    def to_dict(self) -> dict[str, Any]:
        return {"version": 1, "min_paired_blocks": self.min_paired_blocks,
                "static": [{"key": asdict(k), "evidence": copy.deepcopy(v)} for k, v in
                           sorted(self._static.items(), key=lambda item: item[0].digest)],
                "verified": [{"key": asdict(k), "source": v.source, "result": copy.deepcopy(v.result)}
                             for k, v in sorted(self._verified.items(), key=lambda item: item[0].digest)]}

    @classmethod
    def from_dict(cls, data: dict[str, Any], min_paired_blocks=None) -> ArtifactMemo:
        if data.get("version") != 1:
            raise ValueError("Unsupported memoization checkpoint")
        memo = cls(data.get("min_paired_blocks", DEFAULT_MIN_PAIRED_BLOCKS) if min_paired_blocks is None else min_paired_blocks)
        for row in data["static"]:
            if "so_sha256" in row["key"]:
                if "symbol" in row["key"]:
                    memo.static_put(ArtifactSymbolKey(**row["key"]), row["evidence"])
                # Legacy ELF-only records cannot identify the analyzed symbol.
                continue
            if not all(row["key"].get(k) for k in ("architecture", "abi")):
                continue  # No cross-architecture identity proof in a v0.9 checkpoint.
            memo.static_put(KernelCodeKey(**row["key"]), row["evidence"])
        for row in data["verified"]:
            if not all(row["key"]["kernel"].get(k) for k in ("architecture", "abi")):
                continue
            if paired_reward(row["result"], memo.min_paired_blocks) is None:
                continue
            memo.remember(MeasurementCacheKey.from_dict(row["key"]), row["source"], row["result"])
        return memo
