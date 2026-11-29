"""Global deterministic UCB frontier and validated, paired performance reward."""
import hashlib
import math
from statistics import median, fmean
from dataclasses import asdict


def paired_reward(result):
    if result.get("validation_status") != "VALID" or result.get("measurement_status") != "CONFIRMED":
        return None
    if not result.get("validation_ref") or not result.get("measurement_ref"):
        return None
    blocks = result.get("paired_blocks")
    if not isinstance(blocks, (tuple, list)) or not blocks:
        return None
    logs = []
    for block in blocks:
        if not isinstance(block, (tuple, list)) or len(block) != 2:
            return None
        if any(type(v) not in (int, float) or v <= 0 or not math.isfinite(v) for v in block):
            return None
        baseline, candidate = block
        logs.append(math.log(baseline) - math.log(candidate))
    return median(logs)


def choose(tree, exploration, max_expand, seed):
    total = len(tree.attempts)
    def rank(node):
        mean = fmean(node.Q_stats.values()) if node.Q_stats else 0.0
        score = mean + exploration * math.sqrt(math.log1p(total) / (1 + node.N_expand))
        tie = hashlib.sha256(f"{seed}/{node.node_id}".encode()).digest()
        return (score, tie, node.node_id)
    return max((n for n in tree.nodes.values() if n.status == "EXPANDABLE"
                and n.N_expand < max_expand), key=rank, default=None)


def backpropagate(tree, child):
    reward = child.reward
    if reward is None:
        return
    if child.measurement_key:
        for node in tree.ancestors(tree.nodes[child.parent_id]):
            node.Q_stats.setdefault(child.measurement_key, reward)
    if tree.global_best is None or reward > tree.global_best["reward"]:
        snapshot = asdict(child)
        tree.global_best = {k: snapshot[k] for k in (
            "node_id", "reward", "raw_schedule", "active_schedule", "artifact_key",
            "measurement_key", "validation_ref", "measurement_ref", "paired_blocks")}

