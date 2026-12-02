"""Shared, independently verified final confirmation for every Stage 1D arm.

Selection never compiles or ranks another schedule. The frozen Measurement
implementation supplies verification and paired interleaving; this boundary
checks its complete physical evidence before publishing a confirmed speedup.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from statistics import median


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _write(path, record):
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf8") as stream:
        json.dump(record, stream, ensure_ascii=False, sort_keys=True, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)


def _positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def confirmation_policy(latency_ms):
    """Exact P0.5/evaluator/measure.py policy, including its strict boundaries."""
    if not _positive(latency_ms):
        raise ValueError("invalid initial baseline latency for frozen confirmation")
    return ("slow", (5, 7)) if latency_ms > 1000 else (
        ("short", (11, 24, 40)) if latency_ms < 100 else ("middle", (7, 11)))


class Finalizer:
    def __init__(self, *, folder, baseline, selected, selected_schedule, selected_canonical,
                 search_seed, search_incumbent_speedup, baseline_latency_ms, measurement, timing_lock):
        self.folder = Path(folder).resolve()
        self.baseline, self.selected = baseline, selected
        self.measurement, self.timing_lock = measurement, timing_lock
        self.anchor = baseline_latency_ms
        self.seed = search_seed + 47000
        self.selection = dict(version=1, selected_schedule=list(selected_schedule),
            selected_canonical=selected_canonical, selected_sha256=selected.key.artifact.so_sha256,
            selected_path=str(selected.path), selected_measurement_key=selected.key.digest,
            baseline_sha256=baseline.key.artifact.so_sha256, baseline_path=str(baseline.path),
            baseline_measurement_key=baseline.key.digest, search_seed=search_seed,
            independent_validation_seed=self.seed, search_incumbent_speedup=search_incumbent_speedup,
            baseline_latency_ms=baseline_latency_ms)

    def _artifacts(self):
        if json.loads((self.folder/"selection.json").read_bytes()) != self.selection:
            raise ValueError("locked final schedule or artifact selection changed")
        for name, build in (("baseline", self.baseline), ("selected", self.selected)):
            if not build.intact():
                raise ValueError(f"{name} final artifact missing or digest changed")
            with build.path.open("rb") as stream:
                if stream.read(4) != b"\x7fELF":
                    raise ValueError(f"{name} final artifact is not an ELF shared object")
            if type((build.evidence or {}).get("parallel")) is not bool:
                raise ValueError(f"{name} final artifact lacks its parallel execution contract")

    @staticmethod
    def _item(build):
        return build.path, build.key.artifact.so_sha256, build.evidence["parallel"]

    def _verify(self, name, build):
        self._artifacts()
        folder = self.folder/name
        folder.mkdir(exist_ok=True)
        raw = self.measurement.verify(build.path, build.evidence["parallel"], self.seed)
        ref = folder/"validation.json"
        _write(ref, raw)
        self._artifacts()
        if (raw.get("status") != "VALID" or raw.get("seed") != self.seed
                or raw.get("library_sha256") != build.key.artifact.so_sha256):
            raise ValueError(f"independent {name} numerical verification incomplete or not VALID")
        return dict(raw, validation_status="VALID", validation_ref=str(ref), validation_sha256=sha256(ref))

    def _checked_timing(self, raw, name, build, verified):
        tier, targets = confirmation_policy(self.anchor)
        same = build.key.artifact.so_sha256 == self.baseline.key.artifact.so_sha256
        path = Path(raw["raw_file"]).resolve(strict=True)
        if path != self.folder/name/"times.jsonl":
            raise ValueError("final paired evidence outside its confirmation folder")
        if (raw.get("tier") != tier or raw.get("tier_reference_ms") != self.anchor
                or raw.get("warmups_per_arm") != 1 or type(raw.get("blocks")) is not int
                or raw["blocks"] not in targets):
            raise ValueError("confirmation did not use the frozen Phase 1 timing profile")
        rows = [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]
        count = raw["blocks"]
        if len(rows) != 2*(count+1):
            raise ValueError("missing or incomplete final paired evidence")
        values = {"baseline": [], "candidate": []}
        reverse = 0
        for block in range(count+1):
            pair = rows[2*block:2*block+2]
            if {row.get("arm") for row in pair} != set(values):
                raise ValueError("final evidence does not contain a baseline/candidate pair")
            for pos, row in enumerate(pair, 1):
                expected_sha = self.baseline.key.artifact.so_sha256 if row["arm"] == "baseline" else build.key.artifact.so_sha256
                if (row.get("phase") != ("measured" if block else "warmup")
                        or row.get("block") != block or row.get("position") != pos
                        or row.get("sha256") != expected_sha or not _positive(row.get("ms"))):
                    raise ValueError("inconsistent final raw timing identity, order or value")
                if block:
                    values[row["arm"]].append(row["ms"])
            if block and pair[0]["arm"] == "candidate":
                reverse += 1
            if block in targets and abs(2*reverse-block) > 1:
                raise ValueError("final paired interleaving is not balanced")
        bs, cs = values["baseline"], values["candidate"]
        ratios = [b/c for b,c in zip(bs, cs, strict=True)]
        speedup = median(ratios)
        mad = 1.4826*median(abs(x-speedup) for x in ratios)
        expected = dict(raw_ms=cs, baseline_raw_ms=bs, latency_ms=median(cs), baseline_median_ms=median(bs),
            normalized_latency=median(c/b for b,c in zip(bs, cs, strict=True)), paired_speedup=speedup,
            median_paired_speedup=speedup, scaled_MAD=mad)
        for key, value in expected.items():
            if raw.get(key) != value:
                raise ValueError("final timing summary differs from physical pairs: " + key)
        noisy = abs(speedup-1) <= max(.01, 2*mad)
        reason = raw.get("terminal_reason")
        if same:
            if count != targets[0] or reason != "same_binary_after_minimum_blocks":
                raise ValueError("same-binary baseline confirmation did not stop at the frozen minimum")
        else:
            for prior in targets:
                if prior >= count:
                    break
                r = ratios[:prior]
                m = median(r)
                if abs(m-1) > max(.01, 2*1.4826*median(abs(x-m) for x in r)):
                    raise ValueError("confirmation continued beyond the frozen early stopping rule")
            if noisy or reason != "outside_prespecified_noise_band":
                raise ValueError("final candidate remains within the frozen noise band")
        return dict(raw, validation_status="VALID", validation_ref=verified["validation_ref"],
            validation_sha256=verified["validation_sha256"], measurement_status="CONFIRMED",
            measurement_ref=str(path), paired_raw_sha256=sha256(path),
            paired_blocks=[[b,c] for b,c in zip(bs,cs,strict=True)], noise_flagged=False,
            same_binary=same, observed_noise_flagged=noisy)

    def _confirm(self, name, build, verified):
        self._artifacts()
        raw = self.measurement.paired(self.folder/name, self._item(self.baseline), self._item(build),
            "confirmation/baseline" if name == "baseline" else "confirmation", confirm_ms=self.anchor)
        _write(self.folder/name/"measurement.json", raw)
        self._artifacts()
        record = self._checked_timing(raw, name, build, verified)
        record.update(measurement_record_ref=str(self.folder/name/"measurement.json"),
                      measurement_record_sha256=sha256(self.folder/name/"measurement.json"))
        return record

    def _resume(self, path):
        if sha256(path) != (self.folder/"result.sha256").read_text(encoding="ascii"):
            raise ValueError("final confirmation result digest changed")
        result = json.loads(path.read_bytes())
        if any(result.get(k) != v for k,v in self.selection.items()):
            raise ValueError("final selection differs from its locked result")
        if result.get("status") != "PASS":
            return result
        self._audit_result(result)
        return result

    def _audit_result(self, result):
        self._artifacts()
        for name, build in (("baseline",self.baseline),("selected",self.selected)):
            receipt = result[name+"_confirmation"]
            for ref, digest in (("validation_ref","validation_sha256"),
                                ("measurement_ref","paired_raw_sha256"),
                                ("measurement_record_ref","measurement_record_sha256")):
                path = Path(receipt[ref]).resolve(strict=True)
                if not path.is_relative_to(self.folder/name) or sha256(path) != receipt[digest]:
                    raise ValueError("final confirmation physical evidence changed")
            verified = json.loads(Path(receipt["validation_ref"]).read_bytes())
            if (verified.get("status") != "VALID" or verified.get("seed") != self.seed
                    or verified.get("library_sha256") != build.key.artifact.so_sha256):
                raise ValueError("final independent verification record changed")
            raw = json.loads(Path(receipt["measurement_record_ref"]).read_bytes())
            self._checked_timing(raw,name,build,receipt)

    def run(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        result = dict(self.selection, status="FAIL", finalization_status="FINALIZATION_FAILED",
                      final_confirmed_speedup=None, no_improvement=None)
        dest = self.folder/"result.json"
        try:
            confirmation_policy(self.anchor)
            if not _positive(self.selection["search_incumbent_speedup"]):
                raise ValueError("search incumbent lacks a valid search-only speedup")
            lock = self.folder/"selection.json"
            if lock.exists():
                if json.loads(lock.read_bytes()) != self.selection:
                    raise ValueError("final winner selection was already locked")
                if not dest.is_file():
                    raise ValueError("interrupted final confirmation requires manual reconciliation")
                return self._resume(dest)
            with lock.open("x",encoding="utf8") as stream:
                json.dump(self.selection,stream,ensure_ascii=False,sort_keys=True,allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            self._artifacts()
            with self.timing_lock():
                base_v = self._verify("baseline",self.baseline)
                selected_v = self._verify("selected",self.selected)
                result["baseline_confirmation"] = self._confirm("baseline",self.baseline,base_v)
                result["selected_confirmation"] = self._confirm("selected",self.selected,selected_v)
            self._artifacts()
            same = self.selection["baseline_sha256"] == self.selection["selected_sha256"]
            speedup = 1.0 if same else result["selected_confirmation"]["paired_speedup"]
            result.update(status="PASS",finalization_status="CONFIRMED",final_confirmed_speedup=speedup,
                          no_improvement=speedup <= 1.0)
            self._audit_result(result)
        except Exception as error:
            result.update(status="FAIL",finalization_status="FINALIZATION_FAILED",final_confirmed_speedup=None,
                          no_improvement=None,error=str(error))
        _write(dest,result)
        (self.folder/"result.sha256").write_text(sha256(dest),encoding="ascii")
        return result
