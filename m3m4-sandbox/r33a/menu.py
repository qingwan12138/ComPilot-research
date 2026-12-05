"""Offline Structurally Admissible Action Menu over the frozen G2 boundary."""
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
import json
import math

from phase2_g import transition as transition
from r2.core import extents, factors
from r2.execution import ensure_safe_outcome
from r3.feedback import rejection_class
from r3.grounding import normalize
from r3.state import SEVERE_RATIO

MENU_NAME = "Structurally Admissible Action Menu"
MENU_VERSION = "r3.3a-structural-menu-v1"
LIMIT = 12
SELECTION_POLICY = "per-family round-robin, least-used native nodes, seeded ties and independent display shuffle"
PARAMETRIC = {"Tile2D", "Tile3D", "Unroll"}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode("utf-8")).hexdigest()


def delta_request(serial, action):
    return dict(control="APPLY_DELTA", base_state_id=f"S{serial}", state_version=serial, deltas=[action])


def resolve_structural(state, serial, dsl):
    """Pure G1.1/G2, using issued aliases and compiler-owned coordinates."""
    reply, _audit = normalize(state, serial, delta_request(serial, dsl), enabled=True,
                              expected_base_id=state.state_id)
    request = {key: value for key, value in reply.items() if key != "control"}
    native_input = transition.native_submission(state, serial, request)
    (action, params), = transition._resolve_external(state, native_input)
    return action, params, reply["deltas"][0]


class History:
    """Exact full-parent and canonical-action ledger, with append-only evidence references."""
    def __init__(self):
        self.records = {}

    def observe(self, parent_id, action, row, *, parent_speedup=None):
        entry = self.records.setdefault((parent_id, action), dict(attempts=0, reasons=[], measurements=[]))
        entry["attempts"] += 1
        try:
            ensure_safe_outcome(row)
        except RuntimeError:
            # A failure at an infrastructure/validation boundary cannot be evidence of illegality.
            return entry
        status = row.get("status")
        why = None
        if status not in {"EXECUTION_ERROR", "UNCONFIRMED"} and rejection_class(row) == "NATIVE_LEGALITY":
            why = "NATIVE_REJECTED"
        if (row.get("validation_status") == "VALID" and row.get("measurement_status") == "CONFIRMED"
                and type(row.get("speedup")) in (int, float)
                and math.isfinite(row["speedup"]) and row["speedup"] > 0):
            measurement = row.get("measurement") or {}
            ref = {k: measurement[k] for k in ("measurement_ref", "paired_raw_sha256",
                   "measurement_record_ref", "measurement_record_sha256") if measurement.get(k)}
            if ref and ref not in entry["measurements"]:
                entry["measurements"].append(ref)
            if (ref and type(parent_speedup) in (int, float) and math.isfinite(parent_speedup)
                    and parent_speedup > 0 and row["speedup"] < parent_speedup * SEVERE_RATIO):
                why = "CONFIRMED_SEVERE_DEGRADATION"
        if why is not None and why not in entry["reasons"]:
            entry["reasons"].append(why)
        return entry

    def excluded(self, parent_id, action):
        return bool(self.records.get((parent_id, action), {}).get("reasons"))


def geometry(state, cse):
    for primitive in cse["primitives"]:
        for target in primitive["targets"]:
            scope = target["current_interface"]
            if scope.get("structural_status", scope.get("status")) == "PASS":
                if target.get("base_state_id", state.state_id) == state.state_id:
                    yield primitive["operation"], target["dsl"]


def parameter_variants(state, serial, action, original, wire_dsl):
    if action.op not in PARAMETRIC:
        yield action, original, wire_dsl, "not_parameterized"
        return
    bounds = extents(state, action)
    axes = tuple(factors(bound) for bound in bounds)
    if not all(value in domain for value, domain in zip(original, axes, strict=True)):
        raise ValueError("CSE seed parameters outside the known static domain")
    # Linear neighborhood of the structural seed. P v2 still owns expansion on execution.
    seeds = dict.fromkeys([original])
    for i, domain in enumerate(axes):
        for value in domain:
            seeds.setdefault(original[:i] + (value,) + original[i+1:], None)
    for values in seeds:
        resolved, params, issued = resolve_structural(state, serial, action.render(values))
        yield resolved, params, issued, "frozen_static_divisors_and_powers"


def candidate_pool(state, full_cse, history=None):
    identity = full_cse["identity"]
    serial = identity["state_version"]
    if type(serial) is not int or serial < 0 or identity["state_id"] != f"S{serial}":
        raise ValueError("CSE does not identify a current wire state")
    declared_axes = {canonical(axis["native_node_id"]): axis for axis in full_cse["axes"]}
    seen = set()
    pool = []
    rejected = filtered = duplicates = 0
    for op, dsl in geometry(state, full_cse):
        try:
            action, params, issued = resolve_structural(state, serial, dsl)
            if (action.op != op or not action.loop_ids
                    or "STRUCTURALLY_ELIGIBLE" not in action.flags or "UNKNOWN" in action.flags):
                raise ValueError("CSE target lacks a complete structural proof")
            # When extents cannot be established the action is not certified structurally here.
            variants = tuple(parameter_variants(state, serial, action, params, issued))
        except ValueError:
            rejected += 1
            continue
        for action, params, issued, source in variants:
            key = action.render(params)
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            if history is not None and history.excluded(state.state_id, key):
                filtered += 1
                continue
            levels = (*action.levels, action.levels[0]) if action.other else action.levels
            owners = action.lineage
            nodes = [deepcopy(state.tree[owner[0]][owner[1]]["levels"][level]["node_id"])
                     for level, owner in zip(levels, owners, strict=True)]
            if not all(any(alias["receiver"] == owner[0] and alias["level"] == level
                           for alias in declared_axes.get(canonical(node), {}).get("aliases", []))
                       for node, level, owner in zip(nodes, levels, owners, strict=True)):
                rejected += 1
                continue
            pool.append(dict(family="Tile" if op in ("Tile2D", "Tile3D") else op,
                             action=issued, canonical_action=key,
                             target=dict(receiver=action.comp, counterpart=action.other,
                                         native_node_id=nodes[0], native_node_ids=nodes),
                             parameter_source=source, structural_status="PASS",
                             native_feasibility="NOT_PROBED"))
    return pool, dict(structural_rejections=rejected, duplicates=duplicates, history_filtered=filtered)


def select_actions(pool, selection_seed):
    from random import Random

    rng = Random(selection_seed)
    unique = {}
    for row in sorted(pool, key=canonical):
        unique.setdefault(row["canonical_action"], row)
    by_family = defaultdict(list)
    for row in unique.values():
        by_family[row["family"]].append(row)
    groups = sorted(by_family)
    rng.shuffle(groups)
    for name in groups:
        rng.shuffle(by_family[name])

    def nodes(row):
        return tuple(sorted({canonical(node) for node in row["target"]["native_node_ids"]}))

    use = Counter()
    selected = []
    while len(selected) < LIMIT:
        next_groups = []
        for name in groups:
            rows = by_family[name]
            if not rows:
                continue
            index = min(range(len(rows)), key=lambda i: (
                max((use[n] for n in nodes(rows[i])), default=0), sum(use[n] for n in nodes(rows[i]))))
            row = rows.pop(index)
            use.update(nodes(row))
            selected.append(deepcopy(row))
            if len(selected) == LIMIT:
                break
            if rows:
                next_groups.append(name)
        if not next_groups:
            break
        groups = next_groups
    Random(digest([selection_seed, "display"])).shuffle(selected)
    return selected


def state_hash(state):
    return digest(state.to_dict())


def menu_identity(basis, actions):
    return digest(dict(binding=basis, actions=actions))


def build_menu(state, full_cse, *, run_seed, request_ordinal, history=None):
    if type(run_seed) is not int or type(request_ordinal) is not int or request_ordinal < 0:
        raise ValueError("menu seed and nonnegative request ordinal must be integers")
    identity = full_cse["identity"]
    pool, stats = candidate_pool(state, full_cse, history)
    current_hash = state_hash(state)
    selection_seed = int(digest([run_seed, current_hash, MENU_VERSION]), 16)
    actions = [dict(action_id=f"A{idx}", **row) for idx, row in enumerate(select_actions(pool, selection_seed), 1)]
    basis = dict(program_id=identity["program_id"], state_serial=identity["state_version"],
                 state_id=state.state_id, state_hash=current_hash, cse_digest=digest(full_cse),
                 policy_version=MENU_VERSION, request_ordinal=request_ordinal)
    available = Counter(row["family"] for row in pool)
    chosen = Counter(row["family"] for row in actions)
    audit = dict(candidate_pool_size=len(pool), menu_size=len(actions),
                 omitted_by_family={family: available[family] - chosen[family] for family in sorted(available)},
                 selection_policy=SELECTION_POLICY, selection_seed=selection_seed,
                 menu_digest=digest(actions), **stats)
    return dict(name=MENU_NAME, menu_id=menu_identity(basis, actions), binding=basis, actions=actions, audit=audit)
