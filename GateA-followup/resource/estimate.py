"""Gate A conditional budget. This program reads recorded timings and performs arithmetic only."""
import csv
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
GIB = 2**30
MIB = 2**20


@dataclass(frozen=True)
class Group:
    units: int
    runs: int
    mix: str


batch = Group(1440, 48, "regular")
all_p1 = [Group(3600, 120, "regular"), Group(480, 16, "cal"), Group(1350, 18, "long6")]
main = Group(4320, 144, "main8")
stages = {"P1 Batch 1": [batch], "P1 full": all_p1}
for attempts in (2720, 3000, 3200):
    stages[f"P2-M2 {attempts} A"] = [Group(attempts, 140, "map")]
stages["P3 T30"] = [main]
for arms in (2, 3, 4):
    long = Group(900 * arms, 12 * arms, "long4")
    stages[f"P3 T75 k={arms}"] = [long]
    stages[f"P3 total k={arms}"] = [main, long]


def mixture(data, group, high):
    # Return (weight, kernel time, process elapsed time) for the specimen mixture.
    by_size = defaultdict(list)
    for (kernel, size), clocks in data.items():
        if group == "cal" and kernel not in {"gemm", "2mm", "jacobi-2d", "cholesky"}:
            continue
        by_size[size].append((kernel, *clocks))
    matrix = {"gemm", "2mm", "3mm"}
    stencil = {"jacobi-2d", "fdtd-2d", "seidel-2d"}
    complex_deps = {"cholesky", "ludcmp", "durbin"}
    memory = {"atax", "mvt", "covariance"}
    if group == "long4" and not high:
        strata = [("LARGE", matrix), ("LARGE", stencil), ("MEDIUM", complex_deps), ("MEDIUM", memory)]
        return [(0.25 / len(names), *data[name, size]) for size, names in strata for name in sorted(names)]
    if group == "cal":
        share = 0
    elif group in {"regular", "long6", "long4", "map"}:
        share = 0.5 if not high or group == "regular" else 1
    else:
        share = 1 if high else 5 / 8
    weighted = []
    for size, weight in [("LARGE", share), ("MEDIUM", 1 - share)]:
        rows = by_size[size]
        if high and size == "LARGE" and group in {"main8", "long4"}:
            multistage_or_memory = {"2mm", "3mm"} | memory
            count, required = (8, 2) if group == "main8" else (4, 1)
            eligible = []
            for subset in combinations(rows, count):
                names = {r[0] for r in subset}
                if (all(len(names & category) >= required for category in [matrix, stencil, complex_deps])
                        and names & multistage_or_memory):
                    eligible.append(subset)
            rows = max(eligible, key=lambda subset: sum(r[2] for r in subset))
        elif high and size == "LARGE" and group in {"long6", "map"}:
            count = 6 if group == "long6" else 4
            rows = sorted(rows, key=lambda r: r[2], reverse=True)[:count]
        weighted.extend((weight / len(rows), kernel, elapsed) for _, kernel, elapsed in rows if weight)
    assert abs(sum(x[0] for x in weighted) - 1) < 1e-9
    return weighted


def estimate(groups, data, high, valid_rate):
    occupied = serial = 0
    data_keep = root_keep = build_total = exec_total = slot_total = gpu_total = 0
    confirm_total = cpu_parallel_total = 0
    offline = all(group.mix == "map" for group in groups)
    for group in groups:
        n, nr = group.units, group.runs
        mapping = group.mix == "map"
        warm = nr + (30 if mapping else 0)
        effective = valid_rate * n
        builds = effective * (1.10 if high else 42 / 41)
        # Independent executions and fresh reference/input generation.
        speed = 2.0 if high else 1.25
        ref = 3 if high else 1
        # (validation wall, candidate wrapper wall, unscheduled wrapper wall)
        validator = timed = base_time = base_val = 0
        for weight, kernel, wall in mixture(data, group.mix, high):
            init = max(0, wall - kernel)
            init_cost = init * (2 if high else 1)
            validator += weight * ((0.5 if high else 0.25) + init_cost + (2 * speed + ref) * kernel)
            base_val += weight * ((0.5 if high else 0.25) + init_cost + (2 + ref) * kernel)
            timed += weight * (init + speed * kernel)
            base_time += weight * (init + kernel)
        candidate_reps = 10 if high and group.mix == "cal" else 3
        init_reps = 15 if group.mix == "cal" else 3
        search_slot = effective * (validator + candidate_reps * timed) + warm * (base_val + init_reps * base_time)
        # Any failed build may get as far as the verifier; reserve a complete check.
        search_slot += (builds - effective) * validator
        nb, objects = (40, 3) if high else (11, 2)
        if group.mix in {"main8", "long4"}:
            objects += 1
        confirm_slot = nr * (base_val + (objects - 1) * validator +
                             nb * (base_time + (objects - 1) * timed))
        setup = warm * (32 if high else 24)
        solver = n * (1.0 if high else 0.35)
        compile_cpu = (builds + warm) * (4.3 if high else 2.15)
        links = nr * objects * (4 if high else 2)
        # Offline instantiation/replay or online packet/feedback. Never charge A as LLM T.
        extra = n * (1.0 if high else 0.25)
        q = 0 if mapping else (n * (2 if high else 1.56) + nr)
        cpu = setup + compile_cpu + solver + links + extra
        gpu = q / (0.6 if high else 1)
        slot_total += search_slot + confirm_slot
        confirm_total += confirm_slot
        gpu_total += gpu
        # No assumed cross-stage overlap; effective CPU lanes only on build/driver work.
        margin = 1.25 if high else 1.10
        parallel_cpu = cpu / (2 if high else 4)
        cpu_parallel_total += parallel_cpu
        occupied += margin * (gpu + parallel_cpu + search_slot + confirm_slot)
        serial += margin * (q * (7.757 if high else 4.599) + cpu + search_slot + confirm_slot)
        build_total += builds
        exec_total += effective
        # Full retention: scratch per run, distinct SHA per successful or failed build,
        # linked confirmations, root evidence incl. larger dossiers for independent T75.
        data_keep += (warm * (24 if high else 16) * MIB +
                      (builds + warm) * (256 if high else 144) * 1024 +
                      nr * (0.5 if high else 0.125) * MIB)
        root_keep += n * (256 if high else 64) * 1024
    sessions = 2 if len(groups) > 1 else 1
    startup_h = sessions * ((0.25 if high else 0.1) if offline else (0.5 if high else 0.25))
    return {
        "units": sum(g.units for g in groups),
        "runs_or_skeletons": sum(g.runs for g in groups),
        "scenario": "stress70" if high else "plan50",
        "candidate_B": round(build_total, 2), "candidate_E": round(exec_total, 2),
        "exclusive_slot_h_before_margin": slot_total / 3600,
        "search_slot_h_before_margin": (slot_total - confirm_total) / 3600,
        "confirmation_slot_h_before_margin": confirm_total / 3600,
        "gpu_service_h_before_margin": gpu_total / 3600,
        "parallel_build_driver_h_before_margin": cpu_parallel_total / 3600,
        "session_setup_h": startup_h, "one_planner_h": serial / 3600 + startup_h,
        "one_host_parallel_elapsed_h": occupied / 3600 + startup_h,
        "data_retained_gib": data_keep / GIB, "root_retained_gib": root_keep / GIB,
        "data_incremental_peak_gib": data_keep / GIB + (1 if high else 0.5),
        "root_incremental_peak_gib": root_keep / GIB + (0.25 if high else 0.125),
    }


def write_table(filename, rows):
    with (HERE / filename).open("w", newline="", encoding="utf-8") as dst:
        writer = csv.DictWriter(dst, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main():
    raw = list(csv.DictReader((HERE.parent / "large/timing-summary.csv").open(encoding="utf-8-sig")))
    assert len(raw) == 24 and all(int(r["n"]) == 11 for r in raw)
    results = []
    for stage, groups in stages.items():
        for high in [False, True]:
            q = "p90" if high else "median"
            data = {(r["kernel"], r["size"]): (float(r[q + "_ms"]) / 1000, float(r["process_wall_" + q + "_s"])) for r in raw}
            assert len(data) == 24
            base = estimate(groups, data, high, 0.7 if high else 0.5)
            other = estimate(groups, data, high, 0.5 if high else 0.7)
            base["same_mix_and_blocks_other_rate"] = 0.5 if high else 0.7
            base["elapsed_h_at_other_rate"] = other["one_host_parallel_elapsed_h"]
            results.append({"stage": stage, **base})
    write_table("scenario_estimates.csv", results)
    for row in results:
        print(row["stage"], row["scenario"], *(round(row[k], 2) for k in (
            "one_host_parallel_elapsed_h", "one_planner_h", "data_incremental_peak_gib",
            "root_incremental_peak_gib")))


if __name__ == "__main__":
    main()
