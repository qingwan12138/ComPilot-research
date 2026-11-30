"""One independent paired batch for a marginal, correctly validated timing receipt."""
from __future__ import annotations

import math
from pathlib import Path
from statistics import median


def paired_summary(blocks, minimum):
    """The frozen search timer's ratio median and two-scaled-MAD band."""
    if not isinstance(blocks, (list, tuple)) or len(blocks) < minimum:
        return None
    ratios = []
    for pair in blocks:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            return None
        if not all(type(v) in (float, int) and math.isfinite(v) and v > 0 for v in pair):
            return None
        ratio = pair[0] / pair[1]
        if not math.isfinite(ratio) or ratio <= 0:
            return None
        ratios.append(ratio)
    center = median(ratios)
    spread = 1.4826 * median(abs(r - center) for r in ratios)
    return center, max(0.01, 2 * spread)


def marginal_positive(receipt, minimum):
    if (receipt.get("measurement_status") != "UNCONFIRMED"
            or receipt.get("noise_flagged") is not True or not receipt.get("measurement_ref")):
        return False
    s = paired_summary(receipt.get("paired_blocks"), minimum)
    return s is not None and 0 < s[0] - 1 <= s[1]


def reconcile(first, repeat, key, minimum):
    """Pool both batches only after an independently positive replication."""
    ref = repeat.get("measurement_ref")
    if repeat.get("measurement_key") != key.digest:
        return first, "CONTRACT_MISMATCH"
    if not isinstance(ref, str) or not ref.strip() or ref == first["measurement_ref"]:
        return first, "MISSING_INDEPENDENT_RECEIPT"
    second = paired_summary(repeat.get("paired_blocks"), minimum)
    if (repeat.get("measurement_status") != "CONFIRMED" or repeat.get("noise_flagged") is not False
            or second is None or second[0] - 1 <= second[1]):
        return first, "REPEAT_NOT_POSITIVE_OUTSIDE_BAND"
    blocks = list(first["paired_blocks"]) + list(repeat["paired_blocks"])
    center, band = paired_summary(blocks, minimum)
    if center - 1 <= band:
        return first, "POOLED_WITHIN_BAND"
    # Keep the first reference for callers resolving the candidate's directory.
    return dict(first, measurement_status="CONFIRMED", noise_flagged=False, paired_blocks=blocks,
                measurement_sources=[first["measurement_ref"], ref]), "CONFIRMED_ON_REPEAT"


def native_paired_retest(timer, timing_lock, candidate_dir, baseline, candidate, key):
    """Backend adapter for hooks.remeasure; the caller supplies its existing timing lock.

    The baseline/candidate tuples are the same (path, SHA-256, parallel) tuples used
    in the first batch. A distinct directory and tag preserve both raw AB/BA ledgers.
    """
    if key.artifact.so_sha256 != candidate[1] or key.paired_baseline != baseline[1]:
        raise ValueError("paired retest ELF differs from its measurement contract")
    folder = Path(candidate_dir) / "paired-retest"
    folder.mkdir(exist_ok=False)
    with timing_lock():
        row = timer.paired(folder, baseline, candidate, folder.parent.name + "/paired-retest")
    blocks = list(map(list, zip(row["baseline_raw_ms"], row["raw_ms"], strict=True)))
    stats = paired_summary(blocks, 1)
    if stats is None:
        raise ValueError("invalid paired retest readings")
    noise = abs(stats[0] - 1) <= stats[1]
    return dict(measurement_key=key.digest, measurement_ref=row["raw_file"], paired_blocks=blocks,
                measurement_status="UNCONFIRMED" if noise else "CONFIRMED", noise_flagged=noise)
