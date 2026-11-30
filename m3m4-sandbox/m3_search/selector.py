"""Global deterministic UCB frontier and validated, paired performance reward."""
import hashlib
import math
from statistics import median, fmean
from dataclasses import asdict


from .keys import require_identity
from .state import SkeletonStats

DEFAULT_DUPLICATE_ELF_PENALTY = 0.35
DEFAULT_MIN_PAIRED_BLOCKS = 3
DEFAULT_MAX_SKELETON_EXPANSIONS = 12
DEFAULT_MAX_SKELETON_NO_IMPROVE = 3


def paired_reward(result, min_paired_blocks=DEFAULT_MIN_PAIRED_BLOCKS):
    if result.get("validation_status") != "VALID" or result.get("measurement_status") != "CONFIRMED":
        return None
    if result.get("noise_flagged") is not False:
        return None
    try:
        require_identity(result.get("validation_ref"))
        require_identity(result.get("measurement_ref"))
    except ValueError:
        return None
    blocks = result.get("paired_blocks")
    if not isinstance(blocks, (tuple, list)) or len(blocks) < min_paired_blocks:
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


def record_incumbent(tree, node):
    if node.reward is None or not node.measurement_key:
        return
    stats = tree.skeleton_stats.setdefault(node.skeleton_key, SkeletonStats())
    if stats.best_reward is None or node.reward > stats.best_reward:
        stats.best_reward = node.reward


def record_expansion(tree, attempt):
    parent = tree.nodes[attempt.parent_id]
    stats = tree.skeleton_stats.setdefault(parent.skeleton_key, SkeletonStats())
    artifact = attempt.stages.get("COMPILE", {}).get("artifact_key")
    if artifact:
        tree.artifact_hits[artifact] = tree.artifact_hits.get(artifact, 0) + 1
    stats.expansions += 1
    if (attempt.stages.get("CACHE") == "DUPLICATE_ARTIFACT"
            or attempt.stages.get("COMPILE", {}).get("identical_to_prior")):
        parent.duplicate_hits += 1
    gained = attempt.child_id or attempt.stages.get("UPGRADED_NODE")
    parent.consecutive_no_gain = 0 if gained else parent.consecutive_no_gain + 1
    child = tree.nodes.get(gained)
    if child is None or child.reward is None or not child.measurement_key:
        return
    if child.skeleton_key != parent.skeleton_key:
        record_incumbent(tree, child)
    if attempt.cache_source:
        return
    identity = child.measurement_key
    if identity in stats.measurements:
        return
    stats.measurements.append(identity)
    stats.valid_evals += 1
    if stats.best_reward is None or child.reward > stats.best_reward:
        stats.best_reward = child.reward
        stats.consecutive_no_improve = 0
    else:
        stats.consecutive_no_improve += 1


def discovered_families(nodes):
    """Legal families discovered anywhere in the tree, including closed branches."""
    return {n.skeleton_key for n in nodes if n.parent_id is not None
            and n.legality_status == "LEGAL" and n.skeleton_key}


def choose(tree, exploration, max_expand, seed,
           max_skeleton_expansions=DEFAULT_MAX_SKELETON_EXPANSIONS,
           max_skeleton_no_improve=DEFAULT_MAX_SKELETON_NO_IMPROVE, request_budget=None,
           duplicate_elf_penalty=DEFAULT_DUPLICATE_ELF_PENALTY, *,
           selector_version="v1.1", statement_count=None):
    if selector_version not in ("v1.1", "v1.2"):
        raise ValueError(f"unknown selector version {selector_version!r}")
    narrow = False
    def available(node):
        stats = tree.skeleton_stats.get(node.skeleton_key)
        return stats is None or (stats.expansions < max_skeleton_expansions and
                                 stats.consecutive_no_improve < max_skeleton_no_improve)

    total = len(tree.attempts)
    def rank(node):
        mean = fmean(node.Q_stats.values()) if node.Q_stats else 0.0
        stats = tree.skeleton_stats.get(node.skeleton_key)
        visits = stats.expansions if stats else 0
        bonus = math.sqrt(math.log1p(total) / (1 + node.N_expand + 0.5 * visits))
        if node.duplicate_artifact:
            hits = max(2, tree.artifact_hits.get(node.artifact_key, 0))
            bonus /= math.sqrt(math.sqrt(hits)) if narrow else math.sqrt(hits)
        penalty = duplicate_elf_penalty * (0.5 if narrow else 1)
        score = mean + exploration * bonus - penalty * node.duplicate_hits
        tie = hashlib.sha256(f"{seed}/{node.node_id}".encode()).digest()
        return (score, tie, node.node_id)
    candidates = [n for n in tree.nodes.values() if n.status == "EXPANDABLE"
                  and n.N_expand < max_expand and available(n)]
    if request_budget is not None:
        root = next(n for n in tree.nodes.values() if n.parent_id is None)
        alternatives = [n for n in candidates if n is not root and not n.temporarily_saturated]
        if not alternatives:
            # A billed STOP or a local cap may close a branch but cannot strand
            # a request-budgeted run with no unsaturated alternative.
            if root not in candidates:
                candidates.append(root)
        elif root.status != "TERMINAL" and root not in candidates:
            distinct = {n.skeleton_key for n in tree.nodes.values() if n.parent_id is not None}
            limit = max(max_expand, 12, int(0.4 * request_budget))
            # Let a freshly opened family receive its first visit before
            # competing with it for an extra (above nominal cap) root visit.
            unexplored_family = any(not tree.skeleton_stats.get(n.skeleton_key, SkeletonStats()).expansions
                                    for n in alternatives)
            if len(distinct) < 6 and root.N_expand < limit and not unexplored_family:
                candidates.append(root)
    fresh = [n for n in candidates if not n.temporarily_saturated]
    frontier = fresh or candidates
    if selector_version == "v1.2" and type(statement_count) is int and 1 <= statement_count <= 2:
        families = discovered_families(tree.nodes.values())
        narrow = 1 <= len(families) <= 2
        if narrow and tree.attempts:
            previous = tree.nodes[tree.attempts[-1].parent_id]
            # Group up to two visits, then hand selection back to global UCB.
            prior = tree.nodes[tree.attempts[-2].parent_id] if len(tree.attempts) >= 2 else None
            if previous.skeleton_key in families and previous.parent_id is not None and (prior is None or prior.skeleton_key != previous.skeleton_key):
                local = [n for n in frontier if n.parent_id is not None and n.skeleton_key == previous.skeleton_key]
                if local:
                    frontier = local
    return max(frontier, key=rank, default=None)


def best_snapshot(node):
    snapshot = asdict(node)
    return {name: snapshot[name] for name in (
        "node_id", "reward", "raw_schedule", "active_schedule", "artifact_key",
        "measurement_key", "validation_ref", "measurement_ref", "paired_blocks", "noise_flagged")}


def backpropagate(tree, child):
    reward = child.reward
    if reward is None or not child.measurement_key:
        return
    for node in tree.ancestors(tree.nodes[child.parent_id]):
        node.Q_stats.setdefault(child.measurement_key, reward)
    if tree.global_best is None or reward > tree.global_best["reward"]:
        tree.global_best = best_snapshot(child)
