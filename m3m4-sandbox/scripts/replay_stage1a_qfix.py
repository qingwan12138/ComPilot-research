"""Conditional self-Q replay on each recorded pre-choice frontier (offline)."""
import argparse
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from m3_search.state import SearchNode
from phase2_stage1a.qfix import credit_self, verified_keys
from scripts.recompute_ucb_audit import frozen_ranks, journal, rank_row, read, replay_round, require


def replay(run):
    rows = []
    snapshots = journal(run / "controller")
    previous = next(snapshots)
    for i, current in enumerate(snapshots, 1):
        original = replay_round(run, i, previous, current)
        snapshot = previous["snapshot"]
        tree = copy.deepcopy(snapshot["tree"])
        cfg = snapshot["config"]
        keys = verified_keys(snapshot["cache"])
        for raw in tree["nodes"].values():
            node = SearchNode(**raw)
            credit_self(node, keys, snapshot["execution_contract_fingerprint"], cfg["min_paired_blocks"])
        chosen, scores = frozen_ranks(tree, cfg)
        old = original["frontier"]
        revised = [rank_row(tree["nodes"][n["node_id"]], tree, cfg) for n in old]
        require({n["node_id"]: (n["score"], n["tiebreak"]) for n in revised} == scores,
                "changed frontier or revised scores differ from frozen selector")
        revised.sort(key=lambda n: (n["score"], n["tiebreak"], n["node_id"]), reverse=True)
        positions = {n["node_id"]: (rank, n) for rank, n in enumerate(revised, 1)}
        require(revised[0]["node_id"] == chosen, "changed selector tie break")
        candidates = []
        for rank, n in enumerate(old, 1):
            new_rank, new = positions[n["node_id"]]
            candidates.append(dict(node_id=n["node_id"], old_rank=rank, new_rank=new_rank,
                                   old_score=n["score"], new_score=new["score"],
                                   old_q=n["Q"], new_q=new["Q"], tiebreak=n["tiebreak"]))
        rows.append(dict(proposal=original["proposal"], pre_sha256=previous["sha256"],
                         recorded_parent=original["parent"], conditional_parent=chosen,
                         changed=chosen != original["parent"], candidates=candidates,
                         child_id=original["effect"]["child_id"]))
        previous = current
    require(len(rows) == 29 and previous["snapshot"] == read(run/"controller/state.json"),
            "incomplete seed-53 journal")
    chain = [r for r in rows if r["child_id"]]
    require(len(chain) == 12 and all(a["child_id"] == b["recorded_parent"] for a,b in zip(chain,chain[1:])),
            "historical deep chain differs")
    return dict(case=run.name, interpretation="Independent conditional rankings on recorded frontiers; "
                "later proposals, timings and trajectories after divergence are unknown.",
                verified_original_rounds=len(rows), candidate_scores=sum(len(r["candidates"]) for r in rows),
                changed_rounds=sum(r["changed"] for r in rows), deep_chain_rounds=len(chain),
                changed_deep_chain=sum(r["changed"] for r in chain),
                changed_proposals=[r["proposal"] for r in rows if r["changed"]], rounds=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(replay(args.run), indent=2, allow_nan=False) + "\n", encoding="utf-8")
