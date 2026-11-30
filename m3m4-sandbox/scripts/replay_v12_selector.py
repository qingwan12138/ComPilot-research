"""Fixed-frontier selection replay. No proposals, evaluations or measured outcomes."""
import argparse
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from m3_search.program_features import extract_program_features
from m3_search.selector import choose, discovered_families
from m3_search.state import ExpansionAttempt, SkeletonStats, Tree

DEFAULT = ROOT / "pilot-c9i-multiseed/runs/C/gemm-MEDIUM-s23/controller/state.json"


def observed_history(tree):
    """K before each recorded choice, reconstructing discovery from committed child IDs."""
    seen_nodes = {}
    counts = []
    for attempt in tree.attempts:
        counts.append(len(discovered_families(seen_nodes.values())))
        if attempt.child_id:
            seen_nodes[attempt.child_id] = tree.nodes[attempt.child_id]
    return {"pre_choice_K": counts, "choices_with_K_1_or_2": sum(k in (1, 2) for k in counts),
            "choices_with_K_le_2": sum(k <= 2 for k in counts)}


def replay(path=DEFAULT):
    snapshot = json.loads(Path(path).read_text(encoding="utf-8"))
    original = Tree.from_dict(snapshot["tree"])
    # Exact realized tile-size siblings, a distinct tile-only family and
    # an additional distinct family for the wide control.
    base = ["n000006", "n000003", "n000008"]
    report = {"source": str(path), "budget": 12,
              "observed_full_tree_history": observed_history(original),
              "protocol": "Counterfactual fixed subtrees of real nodes; fresh equal visit counts and empty Q; only visits advance. Root excluded to isolate family scheduling."}
    program = json.loads((Path(path).parents[1] / "program.json").read_text())
    features = extract_program_features(program)
    statements = features["statement_count"]
    report["archived_statement_count"] = statements
    for label, count, ids in [("two_families", statements, base), ("three_families", statements, base + ["n000002"]),
                              ("three_statements", 3, base), ("unknown_statements", None, base)]:
        runs = report[label] = {}
        for version in ("v1.1", "v1.2"):
            tree = Tree({key: copy.deepcopy(original.nodes[key]) for key in ["root", *ids]})
            tree.nodes["root"].status = "TERMINAL"
            tree.artifact_hits = dict(snapshot["tree"]["artifact_hits"])
            for key in ids:
                n = tree.nodes[key]
                n.N_expand = n.duplicate_hits = n.consecutive_no_gain = 0
                n.Q_stats.clear()
            selected, families, param_swaps = [], [], 0
            for i in range(report["budget"]):
                n = choose(tree, 1, 12, 23, selector_version=version, statement_count=count)
                if selected:
                    prev = tree.nodes[selected[-1]]
                    param_swaps += int(prev.skeleton_key == n.skeleton_key and prev.parameter_instance != n.parameter_instance)
                selected.append(n.node_id)
                families.append(n.skeleton_key)
                n.N_expand += 1
                tree.skeleton_stats.setdefault(n.skeleton_key, SkeletonStats()).expansions += 1
                tree.attempts.append(ExpansionAttempt(str(i), n.node_id))
            runs[version] = {"selected": selected, "families": families, "switches": sum(
                a != b for a,b in zip(families, families[1:])), "parameter_sibling_visits": param_swaps}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", nargs="?", default=DEFAULT)
    print(json.dumps(replay(parser.parse_args().checkpoint), indent=2))

