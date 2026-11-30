"""Recompute P2/P3 selection from pre-choice journals. Read-only; JSON on stdout."""
import argparse
import hashlib
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path
from types import CodeType

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
from m3_search.selector import choose
from m3_search.state import SkeletonStats, Tree

CASES = ("gemm-MEDIUM-s23", "3mm-MEDIUM-s11", "3mm-MEDIUM-s23")
SOURCE_HASHES = {
    "m3_search/selector.py": "f056a2cfef5d6d85de17e89fa13d3ddcbbbf59e43fc37bc13c8c880c535cba86",
    "m3_search/state.py": "019e9d8c6091de19efb924fc1be52417fe3acc5cc798cf2e8dc76ddf6f27974d",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def journal(directory):
    with (directory / "history.jsonl").open("rb") as stream:
        for line_number, line in enumerate(stream, 1):
            row = json.loads(line)
            canonical = json.dumps(row["snapshot"], sort_keys=True, separators=(",", ":"),
                                   ensure_ascii=False, allow_nan=False).encode()
            require(digest(canonical) == row["sha256"], f"{directory}: bad snapshot {line_number}")
            yield row


def saturated(node):
    return node["duplicate_hits"] >= 2 or node["consecutive_no_gain"] >= 3


def frontier(tree, cfg):
    nodes = tree["nodes"]
    stats = tree["skeleton_stats"]
    root, = (n for n in nodes.values() if n["parent_id"] is None)
    pool = []
    excluded = {}
    reason = "regular"
    for node_id, node in nodes.items():
        group = stats.get(node["skeleton_key"], {})
        reasons = []
        if node["status"] != "EXPANDABLE":
            reasons.append(node["status"])
        if node["N_expand"] >= cfg["max_expand"]:
            reasons.append("node_cap")
        if group.get("expansions", 0) >= cfg["max_skeleton_expansions"]:
            reasons.append("skeleton_cap")
        if group.get("consecutive_no_improve", 0) >= cfg["max_skeleton_no_improve"]:
            reasons.append("skeleton_no_improve")
        if reasons:
            excluded[node_id] = reasons
        else:
            pool.append(node)
    if cfg["budget_axis"] == "T" and root not in pool:
        alternatives = [n for n in pool if n["parent_id"] is not None and not saturated(n)]
        families = {n["skeleton_key"] for n in nodes.values() if n["parent_id"] is not None}
        extra_limit = max(cfg["max_expand"], 12, int(.4 * cfg["budget_limit"]))
        if not alternatives:
            reason = "root_no_alternative"
        elif (root["status"] != "TERMINAL" and len(families) < 6 and root["N_expand"] < extra_limit
              and all(stats.get(n["skeleton_key"], {}).get("expansions", 0) for n in alternatives)):
            reason = "root_diversity_window"
        if reason != "regular":
            pool.append(root)
            del excluded[root["node_id"]]
    fresh = [n for n in pool if not saturated(n)]
    if fresh:
        for n in pool:
            if saturated(n):
                excluded[n["node_id"]] = ["temporarily_saturated"]
    return fresh or pool, excluded, reason


def rank_row(node, tree, config):
    n = node["N_expand"]
    family_n = tree["skeleton_stats"].get(node["skeleton_key"], {}).get("expansions", 0)
    q = statistics.fmean(node["Q_stats"].values()) if node["Q_stats"] else 0.0
    bonus = math.sqrt(math.log1p(len(tree["attempts"])) / (1 + n + 0.5 * family_n))
    hits = tree["artifact_hits"].get(node["artifact_key"], 0)
    divisor = math.sqrt(max(2, hits)) if node["duplicate_artifact"] else 1.0
    penalty = config["duplicate_elf_penalty"] * node["duplicate_hits"]
    score = q + config["exploration"] * (bonus / divisor) - penalty
    nid = node["node_id"]
    return dict(node_id=nid, skeleton_key=node["skeleton_key"], schedule=node["active_schedule"],
                Q=q, N=n, N_skel=family_n, raw_bonus=bonus, elf_hits=hits, elf_divisor=divisor,
                duplicate_hits=node["duplicate_hits"], penalty=penalty, score=score,
                tiebreak=digest(f"{config['seed']}/{nid}".encode()))


def frozen_ranks(tree_data, cfg):
    # Observe rank return values without replacing the function or changing any source.
    tree = Tree.from_dict(tree_data)
    tree.skeleton_stats = {k: SkeletonStats(**v) for k, v in tree_data["skeleton_stats"].items()}
    tree.artifact_hits = tree_data["artifact_hits"]
    rank_code, = (c for c in choose.__code__.co_consts if isinstance(c, CodeType) and c.co_name == "rank")
    seen = {}
    def capture(frame, event, value):
        if frame.f_code is rank_code and event == "return":
            score, tie, node_id = value
            seen[node_id] = (score, tie.hex())
    previous = sys.getprofile()
    sys.setprofile(capture)
    try:
        winner = choose(tree, cfg["exploration"], cfg["max_expand"], cfg["seed"],
                        cfg["max_skeleton_expansions"], cfg["max_skeleton_no_improve"],
                        cfg["budget_limit"] if cfg["budget_axis"] == "T" else None,
                        cfg["duplicate_elf_penalty"])
    finally:
        sys.setprofile(previous)
    return winner.node_id, seen


def quality(node):
    r = node["reward"]
    if r is not None:
        require(node["measurement_status"] == "CONFIRMED" and node["validation_status"] == "VALID"
                and node["noise_flagged"] is False and node["measurement_key"] and math.isfinite(r),
                f"unqualified reward at {node['node_id']}")
    return r


def effects(before, after, attempt):
    parent = before["nodes"][attempt["parent_id"]]
    child_id = attempt["child_id"]
    p = quality(parent)
    c = None
    if child_id:
        child = after["nodes"][child_id]
        require(child_id not in before["nodes"] and child["parent_id"] == parent["node_id"]
                and any(e["parent_id"] == parent["node_id"] and e["child_id"] == child_id
                        for e in after["edges"]), "missing birth edge")
        c = quality(child)
    old = before["global_best"]
    new = after["global_best"]
    old_r = None if old is None else old["reward"]
    new_r = None if new is None else new["reward"]
    require(old_r is None or (new_r is not None and new_r >= old_r), "incumbent regressed")
    return dict(child_id=child_id, parent_reward=p, child_reward=c,
                improved_parent=(c > p if p is not None and c is not None else None),
                root_above_parity=(c > 0 if parent["parent_id"] is None and c is not None else None),
                cache_source=attempt["cache_source"], fresh_measurement=attempt["ledger_delta"]["E"] > 0,
                incumbent_before=old_r, incumbent_after=new_r,
                initial_record=old_r is None and new_r is not None,
                improved_record=old_r is not None and new_r is not None and new_r > old_r)


def summarize(rows):
    effects_rows = [r["effect"] for r in rows]
    comparable = [e for e in effects_rows if e["improved_parent"] is not None]
    fresh = [e for e in comparable if e["fresh_measurement"] and not e["cache_source"]]
    widths = Counter(len(r["frontier"]) for r in rows)
    return dict(rounds=len(rows), candidate_scores=sum(k*v for k, v in widths.items()),
                frontier_sizes=dict(sorted(widths.items())), forced=widths[1],
                competitive=len(rows)-widths[1],
                top_score_ties=sum(r["selection_mode"] == "tiebreak" for r in rows),
                new_children=sum(bool(e["child_id"]) for e in effects_rows),
                qualified_children=sum(e["child_reward"] is not None for e in effects_rows),
                parent_missing_reward=sum(e["child_reward"] is not None and e["parent_reward"] is None
                                          for e in effects_rows),
                comparable=len(comparable), improved=sum(e["improved_parent"] for e in comparable),
                fresh_comparable=len(fresh), fresh_improved=sum(e["improved_parent"] for e in fresh),
                root_above_parity=sum(e["root_above_parity"] is True for e in effects_rows),
                root_qualified=sum(e["root_above_parity"] is not None for e in effects_rows),
                initial_incumbents=sum(e["initial_record"] for e in effects_rows),
                strict_record_gains=sum(e["improved_record"] for e in effects_rows))


def replay_round(run, i, pre, post):
    tree, cfg = pre["snapshot"]["tree"], pre["snapshot"]["config"]
    after = post["snapshot"]["tree"]
    a = read(run / f"p{i:03}" / "attempt.json")
    require(len(tree["attempts"]) == i-1 and after["attempts"] == [*tree["attempts"], a],
            f"{run.name}/p{i:03}: journal/attempt disagreement")
    pool, excluded, root_rule = frontier(tree, cfg)
    ranked = sorted((rank_row(n, tree, cfg) for n in pool),
                    key=lambda n: (n["score"], n["tiebreak"], n["node_id"]), reverse=True)
    observed, frozen = frozen_ranks(tree, cfg)
    require({n["node_id"]: (n["score"], n["tiebreak"]) for n in ranked} == frozen,
            f"{run.name}/p{i:03}: frontier/score mismatch")
    require(ranked and ranked[0]["node_id"] == observed == a["parent_id"],
            f"{run.name}/p{i:03}: selected parent mismatch")
    if len(ranked) == 1:
        mode = "single"
    elif ranked[0]["score"] == ranked[1]["score"]:
        mode = "tiebreak"
    else:
        mode = "highest_score"
    return dict(proposal=f"p{i:03}", selection_mode=mode, response=Path(a["response_ref"]).name, parent=observed,
                pre_snapshot_sha256=pre["sha256"], root_rule=root_rule, excluded=excluded,
                frontier=ranked, status=a["status"], effect=effects(tree, after, a))


def final_result(run):
    tier = read(run / "three-tier/result.json")
    confirmation = read(run / "confirmation/result.json")
    values = {}
    threads = {}
    with (run / "three-tier/times.jsonl").open() as f:
        for line in f:
            e = json.loads(line)
            if e["phase"] == "measured":
                arm = e["arm"]
                samples = values.setdefault(arm, {})
                require(e["block"] not in samples, f"{run}: duplicate final timing block")
                samples[e["block"]] = e["ms"]
                threads.setdefault(arm, set()).add(e["actual_threads"])
    opt = values["optimized_4t"]
    base = values["unscheduled_1t"]
    require(base.keys() == opt.keys() and len(base) == tier["blocks"], "unmatched final blocks")
    speedup = statistics.median(base[b] / v for b, v in opt.items())
    require(speedup == tier["paired_speedup"]["optimized_vs_1t"]
            and threads["unscheduled_4t"] == {1} and threads["unscheduled_1t"] == {1}
            and all(confirmation[k]["status"] == "VALID" for k in ("selected_verify", "base_verify"))
            and confirmation["selected_sha"] == tier["selected_sha"], "final confirmation mismatch")
    return dict(proposal=confirmation["selected_folder"], elf=tier["selected_sha"],
                confirmed_speedup=confirmation["paired_speedup"], tier_speedup=speedup,
                optimized_ms=statistics.median(opt.values()), optimized_threads=sorted(threads["optimized_4t"]))


def replay(archive, case):
    run = archive / "runs/C" / case
    snapshots = journal(run / "controller")
    previous = next(snapshots)
    rows = []
    for i, current in enumerate(snapshots, 1):
        rows.append(replay_round(run, i, previous, current))
        previous = current
    require(rows and previous["snapshot"] == read(run / "controller/state.json"), f"{case}: final checkpoint")
    result = final_result(run)
    ref = final_result(archive / "runs/A" / case)
    winner = read(run / "summary.json")["winner"]
    require(winner["folder"] == result["proposal"] and winner["object"] == result["elf"]
            and previous["snapshot"]["tree"]["global_best"]["node_id"] == winner["selected_node"],
            f"{case}: winner differs between tree and final confirmation")
    result.update(selected_node=winner["selected_node"], reference=ref, relative_to_Bprime=result["tier_speedup"]/ref["tier_speedup"])
    return dict(run="C/"+case, all_rounds=summarize(rows),
                competitive_only=summarize([r for r in rows if len(r["frontier"]) > 1]),
                final=result, rounds=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ROOT/"pilot-c9i-multiseed")
    args = parser.parse_args()
    for filename, expected in SOURCE_HASHES.items():
        normalized = (ROOT/filename).read_text(encoding="utf-8").encode()
        require(digest(normalized) == expected, f"unexpected frozen comparator: {filename}")
    result = dict(schema=1, archive="pilot-c9i-multiseed",
                  reference_commit="642d5442a6d0a7b34b9acff83372f99c642129eb",
                  source_sha256=SOURCE_HASHES,
                  cases=[replay(args.archive, case) for case in CASES])
    print(json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
