"""Separate identities for schedule families, code, files, and reusable measurements."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, fields
from typing import Any, Sequence


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def require_identity(value: str) -> None:
    if not isinstance(value, str) or not value.strip() or value.upper() in {"UNKNOWN", "UNAVAILABLE", "NONE"}:
        raise ValueError("Missing identity component")


def sha256_id(value: str) -> None:
    if not isinstance(value, str) or re.fullmatch("[0-9a-f]{64}", value) is None:
        raise ValueError("Expected full lowercase SHA-256")


def string_tuple(values: tuple[str, ...], *, nonempty: bool = True) -> None:
    if not isinstance(values, tuple) or (nonempty and not values):
        raise ValueError("Expected immutable identity sequence")
    for value in values:
        require_identity(value)


def dimensions(shape: tuple[int, ...]) -> None:
    if not isinstance(shape, tuple) or not shape or any(type(i) is not int or i <= 0 for i in shape):
        raise ValueError("Concrete positive input dimensions required")


class Identity:
    schema_version = "v0.9"

    @property
    def digest(self) -> str:
        wire = canonical_json([type(self).__name__, self.schema_version, asdict(self)])
        return hashlib.sha256(wire.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class BoundAction:
    op: str
    computations: tuple[str, ...]
    iterators: tuple[str, ...]
    scope: str
    params: tuple[int, ...] = ()
    structure: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        require_identity(self.op)
        require_identity(self.scope)
        string_tuple(self.computations)
        string_tuple(self.iterators)
        string_tuple(self.structure, nonempty=False)
        if not isinstance(self.params, tuple) or any(type(p) is not int for p in self.params):
            raise ValueError("Expected concrete integer action parameters")
        if any(re.fullmatch(r"L-?\d+", i) for i in self.iterators):
            raise ValueError("A positional level alone cannot identify an iterator")

    def family(self) -> tuple[Any, ...]:
        arity = {"Unroll": 1, "Tile2D": 2, "Tile3D": 3}.get(self.op)
        if arity is not None and len(self.params) != arity:
            raise ValueError(f"Incomplete parameter instance for {self.op}")
        if self.op == "Skew" and len(self.params) < 2:
            raise ValueError("Skew requires the native solved factors")
        slots = self.params if arity is None else tuple(f"{self.op}:slot{i}" for i in range(arity))
        return self.op, self.computations, self.iterators, self.scope, self.structure, slots


@dataclass(frozen=True)
class SkeletonKey(Identity):
    schema_version = "v1.0"

    workload: str
    source: str
    shape: tuple[int, ...]
    computations: tuple[str, ...]
    lineage: tuple[str, ...]
    canonical_skeleton: tuple[tuple[Any, ...], ...]


def make_skeleton(workload: str, source: str, shape: tuple[int, ...], computations: tuple[str, ...],
                  lineage: tuple[str, ...], actions: Sequence[BoundAction]) -> SkeletonKey:
    require_identity(workload)
    require_identity(source)
    dimensions(shape)
    string_tuple(computations)
    string_tuple(lineage)
    if any(re.fullmatch(r"L-?\d+", i) for i in lineage):
        raise ValueError("Expected stable iterator lineage")
    canonical: list[tuple[Any, ...]] = []
    for action in actions:
        if not set(action.computations).issubset(computations):
            raise ValueError("Action references a computation outside this workload")
        item = action.family()
        if action.op == "Parallelize" and canonical and item == canonical[-1]:
            continue
        canonical.append(item)
    return SkeletonKey(workload, source, shape, computations, lineage, tuple(canonical))


@dataclass(frozen=True)
class KernelCodeKey(Identity):
    symbol: str
    machine_sha256: str
    normalized_sha256: str
    scope_sha256: str
    architecture: str
    abi: str

    def __post_init__(self) -> None:
        require_identity(self.symbol)
        require_identity(self.architecture)
        require_identity(self.abi)
        for value in (self.machine_sha256, self.normalized_sha256, self.scope_sha256):
            sha256_id(value)


@dataclass(frozen=True)
class ArtifactCacheKey(Identity):
    so_sha256: str

    def __post_init__(self) -> None:
        sha256_id(self.so_sha256)


@dataclass(frozen=True)
class MeasurementCacheKey(Identity):
    artifact: ArtifactCacheKey
    kernel: KernelCodeKey
    workload: str
    source: str
    shape: tuple[int, ...]
    io_contract: str
    compiler: str
    llvm: str
    halide: str
    tiralib: str
    compile_options: tuple[str, ...]
    target_profile: str
    execution_profile: str
    threads: int
    cpu_affinity: tuple[int, ...]
    measurement_protocol: str
    paired_baseline: str
    verification_contract: str

    def __post_init__(self) -> None:
        if not isinstance(self.artifact, ArtifactCacheKey) or not isinstance(self.kernel, KernelCodeKey):
            raise TypeError("Complete artifact and kernel identities required")
        dimensions(self.shape)
        string_tuple(self.compile_options, nonempty=False)
        for field in fields(self):
            if field.name not in {"artifact", "kernel", "shape", "compile_options", "threads", "cpu_affinity"}:
                require_identity(getattr(self, field.name))
        cpus = self.cpu_affinity
        if (type(self.threads) is not int or self.threads < 1 or not isinstance(cpus, tuple) or not cpus
                or any(type(i) is not int or i < 0 for i in cpus) or len(set(cpus)) != len(cpus)):
            raise ValueError("A concrete thread count and affinity are required")

    @property
    def execution_contract_fingerprint(self) -> str:
        contract = {f.name: getattr(self, f.name) for f in fields(self)
                    if f.name not in {"artifact", "kernel"}}
        contract.update(architecture=self.kernel.architecture, abi=self.kernel.abi)
        return hashlib.sha256(canonical_json(contract).encode("utf-8")).hexdigest()

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> MeasurementCacheKey:
        data = dict(value)
        data["artifact"] = ArtifactCacheKey(**data["artifact"])
        data["kernel"] = KernelCodeKey(**data["kernel"])
        for field in ("shape", "compile_options", "cpu_affinity"):
            data[field] = tuple(data[field])
        return cls(**data)
