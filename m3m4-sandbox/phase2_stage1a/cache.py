"""Three separate run-local caches for an opt-in search driver.

Create one instance per Scope. The caller supplies the entire canonical DSL and
a pre-build contract that identifies source, toolchain, target and environment.
Callbacks own the physical operations. Their expected failures should return
receipts, so callers can account for attempted work even on failed candidates.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Lock
from typing import Any, Callable

from m3_search.keys import MeasurementCacheKey, canonical_json, require_identity, sha256_id
from m3_search.selector import paired_reward


@dataclass(frozen=True)
class Scope:
    run: str
    seed: int
    operator: str
    machine: str
    contract: str

    def __post_init__(self):
        for name in (self.run, self.operator, self.machine):
            require_identity(name)
        if type(self.seed) is not int:
            raise ValueError("A concrete seed is required")
        sha256_id(self.contract)


@dataclass(frozen=True)
class Build:
    path: Path
    key: MeasurementCacheKey
    evidence: dict | None = None

    def __post_init__(self):
        object.__setattr__(self, "path", Path(self.path).absolute())
        if not isinstance(self.key, MeasurementCacheKey):
            raise TypeError("A full MeasurementCacheKey is required")

    def intact(self) -> bool:
        try:
            with self.path.open("rb") as handle:
                return hashlib.file_digest(handle, "sha256").hexdigest() == self.key.artifact.so_sha256
        except OSError:
            return False


@dataclass(frozen=True)
class BuildFailure:
    status: str
    build_attempted: bool

    def __post_init__(self):
        require_identity(self.status)
        if type(self.build_attempted) is not bool:
            raise ValueError("Expected physical build-attempt flag")


@dataclass
class Outcome:
    parent: Any
    ledger_delta: dict[str, int]
    cache_source: dict[str, str | None]
    build: Build | None = None
    validation: dict | None = None
    measurement: dict | None = None
    status: str = "PENDING"
    noisy_sources: tuple[str, ...] = ()

    @property
    def measurement_status(self) -> str | None:
        if self.status == "NOISY_RETRY_EXHAUSTED":
            return "UNCONFIRMED"
        return self.measurement.get("measurement_status") if self.measurement else None


def _matches_key(receipt: dict, key: MeasurementCacheKey) -> bool:
    expected = {
        "measurement_key": key.digest,
        "so_sha256": key.artifact.so_sha256,
        "library_sha256": key.artifact.so_sha256,
        "kernel_digest": key.kernel.digest,
    }
    return all(receipt.get(name, value) == value for name, value in expected.items())


def _reusable_validation(receipt: dict, key: MeasurementCacheKey) -> bool:
    if not _matches_key(receipt, key):
        return False
    status = receipt.get("validation_status")
    if status != "VALID" and not (status == "INVALID" and receipt.get("deterministic") is True):
        return False
    try:
        require_identity(receipt.get("validation_ref"))
    except ValueError:
        return False
    return True


class RunCache:
    """Serializes callbacks. An optional run-specific state file supports resume."""

    def __init__(self, scope: Scope, *, state_path: Path | None = None):
        self._scope = canonical_json(asdict(scope))
        self._contract = scope.contract
        self._lock = Lock()
        self._builds = {}
        self._validations = {}
        self._measurements = {}
        self._noisy = {}
        self._retried = {}
        self._seeds = {}

        self._state_path = Path(state_path).absolute() if state_path is not None else None
        if self._state_path is not None:
            self._state_path.parent.mkdir(parents=True, exist_ok=True)
            with self._transaction():
                pass

    @contextmanager
    def _transaction(self):
        with self._lock:
            if self._state_path is None:
                yield
                return
            # A separate lock file keeps a stable inode while replacing JSON.
            lock_path = self._state_path.with_name(self._state_path.name + ".lock")
            with lock_path.open("a+b") as handle:
                handle.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle, fcntl.LOCK_EX)
                if self._state_path.exists():
                    self._restore()
                try:
                    yield
                finally:
                    self._persist()

    def _persist(self):
        if self._state_path is None:
            return
        keys = set(self._validations) | set(self._measurements) | set(self._noisy) | set(self._seeds)
        keys.update(build.key for _, build in self._builds.values())
        data = {
            "version": 1, "scope": self._scope,
            "keys": {k.digest: asdict(k) for k in keys},
            "builds": {s: [src, str(b.path), b.key.digest, b.evidence]
                       for s, (src, b) in self._builds.items()},
            "validations": {k.digest: v for k,v in self._validations.items()},
            "measurements": {k.digest: v for k,v in self._measurements.items()},
            "noisy": {k.digest: v for k,v in self._noisy.items()},
            "retried": {k.digest: v for k,v in self._retried.items()},
            "seeds": {k.digest: v for k, v in self._seeds.items()},
        }
        wire = canonical_json(data)
        record = canonical_json({"payload": data, "sha256": hashlib.sha256(wire.encode()).hexdigest()})
        path = self._state_path
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=path.name + ".", delete=False) as temp:
            temp_path = Path(temp.name)
            try:
                temp.write(record)
                temp.flush()
                os.fsync(temp.fileno())
            except BaseException:
                temp.close()
                temp_path.unlink(missing_ok=True)
                raise
        try:
            os.replace(temp_path, path)
        finally:
            temp_path.unlink(missing_ok=True)

    def _restore(self):
        record = json.loads(self._state_path.read_text(encoding="utf-8"))
        data = record["payload"]
        if (data["version"] != 1 or data["scope"] != self._scope
                or record["sha256"] != hashlib.sha256(canonical_json(data).encode()).hexdigest()):
            raise ValueError("Invalid checksum, scope or version in run cache")
        keys = {digest: MeasurementCacheKey.from_dict(raw) for digest,raw in data["keys"].items()}
        if any(k.digest != digest or k.execution_contract_fingerprint != self._contract
               for digest,k in keys.items()):
            raise ValueError("Invalid checkpoint key or contract")
        self._validations = {keys[k]: v for k,v in data["validations"].items()}
        self._measurements = {keys[k]: v for k,v in data["measurements"].items()}
        for k, (src, validation) in self._validations.items():
            require_identity(src)
            if not _reusable_validation(validation, k):
                raise ValueError("Invalid checkpoint verification")
        for k, (src, measured) in self._measurements.items():
            require_identity(src)
            validation = self._validations[k][1]
            if (paired_reward(measured) is None or not _matches_key(measured, k)
                    or validation["validation_status"] != "VALID"
                    or validation["validation_ref"] != measured["validation_ref"]):
                raise ValueError("Invalid checkpoint measurement")
        self._builds = {}
        for schedule, (src, path, digest, evidence) in data["builds"].items():
            require_identity(src)
            if json.loads(schedule)[0] != self._scope:
                raise ValueError("Invalid checkpoint build scope")
            self._builds[schedule] = (src, Build(Path(path), keys[digest], evidence))
        self._noisy = {keys[k]: v for k,v in data["noisy"].items()}
        self._retried = {keys[k]: v for k,v in data["retried"].items()}
        for src in (*self._noisy.values(), *self._retried.values()):
            require_identity(src)
        if not self._retried.keys() <= self._noisy.keys():
            raise ValueError("Invalid noise retry reservation")
        self._seeds = {keys[k]: v for k, v in data["seeds"].items()}

    def _observe(self, source, key, validation, measurement):
        receipt = deepcopy(measurement)
        receipt.setdefault("validation_status", validation["validation_status"])
        receipt.setdefault("validation_ref", validation["validation_ref"])
        if receipt["validation_ref"] != validation["validation_ref"] or not _matches_key(receipt, key):
            receipt["measurement_status"] = "INVALID_MEASUREMENT_RECEIPT"
            return receipt
        if paired_reward(receipt) is not None:
            self._measurements.setdefault(key, (source, deepcopy(receipt)))
        else:
            if receipt.get("measurement_status") == "UNCONFIRMED" or receipt.get("noise_flagged") is True:
                self._noisy.setdefault(key, source)
            if receipt.get("measurement_status") == "CONFIRMED":
                receipt["reported_measurement_status"] = "CONFIRMED"
                receipt["measurement_status"] = (
                    "UNCONFIRMED" if receipt.get("noise_flagged") is True else "INVALID_MEASUREMENT_RECEIPT"
                )
        return receipt

    def seed(self, source: str, build: Build, validation: dict, measurement: dict | None):
        """Import an observed root's V/E receipts. No schedule or build is cached."""
        require_identity(source)
        with self._transaction():
            if build.key.execution_contract_fingerprint != self._contract:
                raise ValueError('Baseline contract differs from run scope')
            if not build.intact():
                raise ValueError("Baseline file does not match its recorded ELF")
            if not _reusable_validation(validation, build.key):
                raise ValueError("Baseline lacks reusable validation evidence")
            if measurement is not None and validation["validation_status"] != "VALID":
                raise ValueError("Measurement requires valid baseline verification")
            seed_digest = hashlib.sha256(canonical_json([source, validation, measurement]).encode()).hexdigest()
            if self._seeds.get(build.key) == seed_digest:
                return
            if build.key in self._validations:
                raise ValueError("Cannot replace earlier verification or baseline evidence")
            self._validations.setdefault(build.key, (source, deepcopy(validation)))
            if measurement is not None:
                self._observe(source, build.key, validation, measurement)
            self._seeds[build.key] = seed_digest

    def attempt(self, source: str, parent: Any, proposal, build: Callable,
                verify: Callable, measure: Callable) -> Outcome:
        require_identity(source)
        if not isinstance(proposal, (tuple, list)):
            raise TypeError("Supply the complete ordered DSL sequence")
        schedule = canonical_json([self._scope, proposal])
        out = Outcome(parent, dict(B=0, V=0, E=0), dict(L1=None, L2=None, L3=None))
        with self._transaction():
            cached = self._builds.get(schedule)
            if cached is not None and cached[1].intact():
                out.cache_source["L1"], out.build = deepcopy(cached)
            else:
                self._builds.pop(schedule, None)
                product = build()
                if isinstance(product, BuildFailure):
                    out.ledger_delta["B"] = int(product.build_attempted)
                    out.status = product.status
                    return out
                if not isinstance(product, Build):
                    raise TypeError("Build callback must return Build or BuildFailure")
                out.ledger_delta["B"] = 1
                if product.key.execution_contract_fingerprint != self._contract:
                    raise ValueError('Build contract differs from run scope')
                if not product.intact():
                    out.status = "ARTIFACT_UNAVAILABLE"
                    return out
                out.build = product
                self._builds[schedule] = (source, deepcopy(product))

            key = out.build.key
            if key in self._validations:
                out.cache_source["L2"], receipt = self._validations[key]
                out.validation = deepcopy(receipt)
            else:
                out.ledger_delta["V"] = 1
                out.validation = deepcopy(verify(out.build))
                if not out.build.intact():
                    out.validation = None
                    out.status = "ARTIFACT_UNAVAILABLE"
                    return out
                if _reusable_validation(out.validation, key):
                    self._validations[key] = (source, deepcopy(out.validation))
            if out.validation.get("validation_status") != "VALID" or not _reusable_validation(out.validation, key):
                out.status = out.validation.get("validation_status", "VALIDATION_UNAVAILABLE")
                if out.status == 'VALID':
                    out.status = 'INVALID_VALIDATION_RECEIPT'
                return out

            if key in self._measurements:
                out.cache_source["L3"], receipt = self._measurements[key]
                out.measurement = deepcopy(receipt)
            elif key in self._retried:
                out.status = "NOISY_RETRY_EXHAUSTED"
                out.noisy_sources = (self._noisy[key], self._retried[key])
                return out
            else:
                if key in self._noisy:
                    self._retried[key] = source
                    self._persist()  # Reserve the only retry before physical E.
                out.ledger_delta["E"] = 1
                measured = measure(out.build, deepcopy(out.validation))
                if not out.build.intact():
                    out.status = "ARTIFACT_UNAVAILABLE"
                    return out
                out.measurement = self._observe(source, key, out.validation, measured)
            out.noisy_sources = tuple(sources[key] for sources in (self._noisy, self._retried)
                                      if key in sources)
            out.status = out.measurement.get("measurement_status", "MEASUREMENT_UNAVAILABLE")
            return out
