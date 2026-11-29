"""Five-section view assembled from the recoverable tree, with complete mandatory input."""
from .state import canonical, fingerprint
from m4_static.formatter import append_feedback, CodegenEvent


class ContextOverflow(ValueError):
    pass


def format_m4(record, token_count=None):
    if not record:
        return ""
    return append_feedback("", CodegenEvent.from_record(record, record.get("remark")),
                           token_count=token_count).strip()


def scope_identity(node):
    return fingerprint([node.node_id, node.workload_key, node.iterator_lineage,
                        node.computation_scope, node.preconditions, node.active_schedule])


def current_feedback(node, environment):
    evidence = node.m4_evidence or {}
    if evidence.get("scope", scope_identity(node)) != scope_identity(node):
        return ""
    if evidence.get("environment", environment) != environment:
        return ""
    return node.m4_feedback


def top_two(tree):
    winners = {}
    for node in sorted(tree.nodes.values(), key=lambda n: n.node_id):
        if node.reward is None:
            continue
        prev = winners.get(node.skeleton_key)
        if prev is None or node.reward > prev.reward:
            winners[node.skeleton_key] = node
    return sorted(winners.values(), key=lambda n: (-n.reward, n.node_id))[:2]


def distill(tree, node, cap, token_count=None, required_input=""):
    count = token_count or (lambda x: len(x.encode("utf-8")))
    sections = [
        ["Active Schedule", [canonical(node.active_schedule)]],
        ["Ancestor path", [canonical({"lineage": node.iterator_lineage,
                                      "scope": node.computation_scope})]],
        ["Global Top-2 skeletons", []],
        ["Scoped failed prefixes", []],
        ["Latest M4 evidence", []],
        ["Recent attempts at this parent", []],
    ]
    def render():
        return "\n".join(([required_input] if required_input else []) +
                         [heading + "\n" + "\n".join(rows) for heading, rows in sections])
    def offer(i, value, prepend=False):
        rows = sections[i][1]
        index = 1 if prepend else len(rows)
        rows.insert(index, value)
        if count(render()) > cap:
            rows.pop(index)
    winners = top_two(tree)
    for winner in winners:
        sections[2][1].append(canonical({"id": winner.node_id, "skeleton": winner.skeleton_key,
                                        "reward": winner.reward}))
    feedback = current_feedback(node, tree.prefix_environment)
    if feedback:
        sections[4][1].append(feedback)
    matches = [a.blacklist for a in reversed(tree.attempts) if a.blacklist
               and a.blacklist["scope"] == scope_identity(node)
               and a.blacklist.get("environment") == tree.prefix_environment
               and a.blacklist.get("first_occurrence")]
    if matches:
        latest = matches[0]
        fact = {"workload": node.workload_key, "prerequisites": node.preconditions,
                "prefix": latest["prefix"]}
        if latest.get("first_occurrence"):
            fact.update(first_occurrence=latest["first_occurrence"], repeat=latest["repeat"])
        sections[3][1].append(canonical(fact))
    if count(render()) > cap:
        raise ContextOverflow("mandatory schedule, lineage, scope and current evidence exceed token cap")
    if tree.attempts and tree.attempts[-1].stages.get("CACHE") == "DUPLICATE_ARTIFACT":
        offer(4, "Last compiled binary was byte-identical to a prior schedule; try a different "
                 "loop order, tiling factor, vectorization, or parallel loop.")
    for attempt in reversed(tree.attempts):
        if (attempt.parent_id != node.node_id or
                attempt.stages.get("PARENT_SCOPE", scope_identity(node)) != scope_identity(node)):
            continue
        row = {"id": attempt.attempt_id, "outcome": attempt.status}
        diff = attempt.stages.get("MACRO_DIFF")
        if diff:
            row["edit_count"] = diff["edit_count"]
            if diff["reason"]:
                row["reason"] = diff["reason"]
        if "ERROR" in attempt.stages:
            row["reason"] = attempt.stages["ERROR"]["message"]
        if not row.get("reason"):
            for stage in ("BIND", "LEGALITY", "COMPILE", "VALIDATION", "RESULT"):
                evidence = attempt.stages.get(stage, {})
                if isinstance(evidence, dict) and evidence.get("reason"):
                    row["reason"] = evidence["reason"]
                    break
        offer(5, canonical(row))
        if len(sections[5][1]) == 0:
            offer(5, canonical({"id": attempt.attempt_id, "outcome": attempt.status}))
        if diff and sections[5][1]:
            offer(5, canonical({"edits": diff["edit_ops"]}))
        break
    for item in matches[1:]:
        offer(3, canonical(item["prefix"]))
    for winner in winners:
        offer(2, canonical([winner.node_id, winner.active_schedule]))
    for current in tree.ancestors(node):
        if current.action_history:
            offer(1, canonical(current.action_history[-1]), prepend=True)
    return render()

