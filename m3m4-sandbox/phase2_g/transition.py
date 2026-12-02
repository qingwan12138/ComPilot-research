"""Atomic application of compiler-scoped selections. No transport or search policy."""
from __future__ import annotations

import re
import math
import time
from copy import deepcopy
from dataclasses import dataclass
from typing import Callable
from types import SimpleNamespace

from phase2_stage1a.lexical import _bound_final, protocol
from .state import Action, CandidateConflict, State
from .vg import binding


PHYSICAL_COUNTERS = ("g3_binder_calls", "native_legality_calls", "native_prefix_replay_steps", "state_cert_seconds")


def physical_cost_snapshot(provider):
    """Read cumulative physical costs; offline adapters without instrumentation report zero."""
    reader = getattr(provider, "cost_snapshot", None)
    if reader is None:
        return dict.fromkeys(PHYSICAL_COUNTERS, 0)
    result = reader()
    if (not isinstance(result, dict) or not set(PHYSICAL_COUNTERS) <= result.keys()
            or any(type(result[k]) not in (int, float) or not math.isfinite(result[k]) or result[k] < 0
                   for k in PHYSICAL_COUNTERS)
            or any(type(result[k]) is not int for k in PHYSICAL_COUNTERS[:-1])):
        raise ValueError("invalid physical certification cost snapshot")
    return {key: result[key] for key in PHYSICAL_COUNTERS}


def physical_cost_delta(before, after):
    result = {key: after[key] - before[key] for key in PHYSICAL_COUNTERS}
    if any(value < 0 for value in result.values()):
        raise ValueError("physical certification counters moved backwards")
    return result


class Rejection(ValueError):
    def __init__(self, status: str, reason: str):
        super().__init__(reason)
        self.status = status


@dataclass(frozen=True)
class Transition:
    status: str
    state: State
    actions_attempted: int
    receipt: dict


class FrozenBinder:
    """Adapt the provisioned P0.6 binder. Only a trusted driver supplies the module and program."""
    def __init__(self, native_module, program, computation_ids, program_identity: str, *, clock=time.monotonic):
        self.native = native_module
        self.program = program
        self.ids = computation_ids
        self.program_identity = program_identity
        self.clock = clock
        self._costs = dict.fromkeys(PHYSICAL_COUNTERS, 0)

    def cost_snapshot(self):
        return dict(self._costs)

    def bind(self, proposal):
        """Account the unchanged frozen binder result, including partial BindingError evidence.

        Calls count native invocation records (legality, solver, and auxiliary witnesses).
        Replay steps count traces actually entered, including a failed step, not requested
        schedule length. Empty-schedule certification has zero replay steps. Root costs
        remain in this cumulative snapshot so drivers can separate setup from rounds.
        """
        start = self.clock()
        steps, calls = (), ()
        observed_before = getattr(self.native, "native_call_count", None)
        try:
            result = self.native.bind(self.program, self.ids, proposal)
            _, _, steps, calls, _ = result
            return result
        except self.native.BindingError as error:
            steps, calls = error.steps, error.calls
            raise
        finally:
            # The live adapter observes server and coordinate-witness boundaries.
            # Legacy/offline modules expose only archived native call receipts.
            observed_after = getattr(self.native, "native_call_count", None)
            self._costs["native_legality_calls"] += (observed_after-observed_before
                if observed_before is not None and observed_after is not None else len(calls))
            self._costs["native_prefix_replay_steps"] += len(steps)
            self._costs["state_cert_seconds"] += max(0, self.clock() - start)

    def root(self) -> State:
        """Issue the initial state from the frozen binder's own empty-schedule verdict."""
        proposal = protocol.Proposal(None, (), "root")
        schedule, tree, steps, calls, _ = self.bind(proposal)
        receipt = dict(status="CERTIFIED", canonical=str(schedule), steps=steps, calls=calls, state=tree)
        return State.issued(self.program_identity, 0, tree, receipt)

    def __call__(self, state: State, dsl: str) -> dict:
        if state.program != self.program_identity:
            raise ValueError("compiler workload or execution contract mismatch")
        proposal = protocol.parse_reply("+".join((*state.prefix, dsl)))
        try:
            schedule, tree, steps, calls, _ = self.bind(proposal)
        except self.native.BindingError as exc:
            return dict(status=exc.outcome, reason=str(exc), state=exc.state, steps=exc.steps, calls=exc.calls)
        return dict(status="CERTIFIED", canonical=str(schedule), state=tree, steps=steps, calls=calls)


def _scope_footprint(state: State, action: Action):
    """Certify disjoint Parallelize subtrees from the actual path of every native owner."""
    if action.op != "Parallelize" or "SCOPE_COMPATIBLE" not in action.flags:
        raise Rejection("BATCH_NOT_INDEPENDENT", "batch needs proven native parallel scopes")
    tree = state.tree
    owner, axis = binding.level_of(tree, action.comp, f"L{action.levels[0]}")
    affected = frozenset(axis["members"])
    if not affected or owner not in affected or affected != frozenset(action.affected):
        raise Rejection("BATCH_NOT_INDEPENDENT", "parallel ownership mismatch")
    specs = {name: spec for block in tree.values() for name, spec in block.items()}
    path = set()
    for name in affected:
        nodes = specs[name]["levels"][:axis["level"] + 1]
        if (not nodes or nodes[-1]["node_id"] != axis["node_id"]
                or frozenset(nodes[-1]["members"]) != affected):
            raise Rejection("BATCH_NOT_INDEPENDENT", "parallel target is not common to its certified owners")
        path.update(tuple(n["node_id"]) for n in nodes)
    return affected, frozenset(path)


def _independent(footprints):
    occupied_comps, occupied_nodes = set(), set()
    for owners, path in footprints:
        if occupied_comps.intersection(owners) or occupied_nodes.intersection(path):
            raise Rejection("BATCH_NOT_INDEPENDENT", "parallel actions overlap in computations or native loop ancestry")
        occupied_comps.update(owners)
        occupied_nodes.update(path)


# External grammar is deliberately closed. Resolve one requested tuple, never an action catalog.
_SIGNATURES = {"Parallelize": (1, 0), "Reverse": (1, 0), "Unroll": (1, 1),
               "Interchange": (2, 0), "Skew": (2, 0), "Tile2D": (2, 2),
               "Tile3D": (3, 3), "Fuse": (1, 0)}


def resolve_delta(base, dsl):
    match = re.fullmatch(r"(comp[0-9]+)\.([A-Za-z0-9]+)\(([^()]*)\)", dsl) if isinstance(dsl, str) else None
    if not match or match[2] not in _SIGNATURES:
        raise Rejection("INVALID_SUBMISSION", "expected receiver.Op(@role,...[,integer factors])")
    comp, op, body = match.groups()
    args = [token.strip() for token in body.split(",")]
    other = args.pop(0) if op == "Fuse" else None
    tree = base.tree
    if comp not in tree or (op == "Fuse" and (other == comp or other not in tree
            or len(tree[comp]) != 1 or len(tree[other]) != 1)):
        raise Rejection("INVALID_SUBMISSION", "invalid computation or Fuse counterpart")
    axes, integers = _SIGNATURES[op]
    if len(args) != axes + integers:
        raise Rejection("INVALID_SUBMISSION", "incorrect number of roles or factors")
    levels, names = [], []
    index = base._role_index()
    for handle in args[:axes]:
        if not re.fullmatch(r"@[A-Za-z0-9_-]+", handle):
            raise Rejection("INVALID_SUBMISSION", "expected a compiler-issued @role")
        entry = index.get(handle)
        if entry is None:
            raise Rejection("STALE_ROLE", "role is absent from this state")
        if entry[0] != comp:
            raise Rejection("STALE_ROLE", f"role belongs to receiver {entry[0]}, but the action receiver is {comp}; "
                            "copy a role from the selected receiver's SCOPE_GROUPS entry")
        names.append(entry[1])
        levels.append(entry[2])
    rank = min(len(spec["levels"]) for spec in tree[comp].values())
    if (max(levels) >= rank or len(set(levels)) != axes
            or (op == "Parallelize" and levels[0] > 1)
            or (other and levels[0] >= len(next(iter(tree[other].values()))["levels"]))):
        if op == "Parallelize" and levels[0] > 1:
            raise Rejection("STRUCTURE_CONFLICT",
                            f"{comp}.Parallelize selected L{levels[0]}; Parallelize supports only L0 or L1. "
                            "The role's level is shown in SCOPE_GROUPS; the state is unchanged.")
        raise Rejection("STRUCTURE_CONFLICT", "operation does not support the requested levels")
    try:
        action = base.candidate(comp, op, tuple(levels), other)
    except CandidateConflict as error:
        raise Rejection(error.status, str(error)) from error
    if (op.startswith("Tile") or op == "Skew") and levels != list(range(levels[0], levels[0]+axes)):
        raise Rejection("STRUCTURE_CONFLICT", "operation requires consecutive axes in outer-to-inner order")
    for level, name, lineage in zip(levels, names, action.lineage):
        selected = tree[comp][name]["levels"][level]
        bound = tree[comp][lineage[1]]["levels"][level]
        if selected["node_id"] != bound["node_id"]:
            raise Rejection("SCOPE_CONFLICT", "role differs from the compiler-bound iterator")
    if any(not re.fullmatch(r"[1-9][0-9]{0,9}", token) for token in args[axes:]):
        raise Rejection("INVALID_SUBMISSION", "factor must be a positive native integer")
    factors = tuple(int(token) for token in args[axes:])
    try:
        action.render(factors)
    except ValueError as error:
        raise Rejection("INVALID_SUBMISSION", str(error)) from error
    return action, factors


def native_submission(base, serial, request):
    """Resolve only issued wire identifiers. Delegate all DSL/ownership checks to G2."""
    if (request["base_state_id"] != f"S{serial}" or type(request["state_version"]) is not int
            or request["state_version"] != serial):
        raise Rejection("STALE_STATE", "state identity or version differs from selected base")
    deltas = request["deltas"]
    if not isinstance(deltas, list) or not 1 <= len(deltas) <= 3 or not all(isinstance(d, str) for d in deltas):
        raise Rejection("INVALID_SUBMISSION", "expected 1 to 3 ordered delta strings")
    roles = base.wire_roles(serial)

    def lookup(match):
        handle = roles.get(match.group())
        if handle is None:
            wire = match.group()
            receiver = re.match(r"@S\d+\.(comp\d+)(?:\.|$)", wire)
            issued = [name for name in roles if receiver and name.startswith(f"@S{serial}.{receiver[1]}.")]
            raise Rejection("STALE_ROLE", f"role {wire!r} was not issued for selected state S{serial}; "
                            f"exact current receiver role IDs: {issued}. Copy the full ID including suffixes.")
        return handle

    return dict(base_state_id=base.state_id, state_version=base.version,
                deltas=[re.sub(r"@[^,()\s]*", lookup, d) for d in deltas])


def _resolve_external(base, request):
    if set(request) != {"base_state_id", "state_version", "deltas"}:
        raise Rejection("INVALID_SUBMISSION", "expected base_state_id, state_version and deltas")
    if (request["base_state_id"] != base.state_id or type(request["state_version"]) is not int
            or request["state_version"] != base.version):
        raise Rejection("STALE_STATE", "state identity or version differs from selected base")
    deltas = request["deltas"]
    if not isinstance(deltas, list) or not 1 <= len(deltas) <= 3:
        raise Rejection("INVALID_SUBMISSION", "expected 1 to 3 ordered delta strings")
    selected = [resolve_delta(base, dsl) for dsl in deltas]
    if len(selected) > 1:
        _independent([_scope_footprint(base, action) for action, _ in selected])
    return selected


def _resolve(base, request):
    if isinstance(request, dict) and ("deltas" in request or "base_state_id" in request):
        return _resolve_external(base, request)
    if not isinstance(request, dict) or set(request) != {"state_id", "state_version", "actions"}:
        raise Rejection("INVALID_SUBMISSION", "expected state_id, state_version and ordered actions")
    if (request["state_id"] != base.state_id or type(request["state_version"]) is not int
            or request["state_version"] != base.version):
        raise Rejection("STALE_STATE", "state identity or version differs from selected base")
    actions = request["actions"]
    if not isinstance(actions, list) or not 1 <= len(actions) <= 3:
        raise Rejection("INVALID_SUBMISSION", "a delta contains 1 to 3 actions")
    selected = []
    for row in actions:
        if (not isinstance(row, dict) or "affordance_id" not in row
                or not row.keys() <= {"affordance_id", "parameters", "axes"}):
            raise Rejection("INVALID_SUBMISSION", "expected a compiler-issued affordance reference")
        action = base.lookup(row["affordance_id"])
        if "axes" in row and row["axes"] != list(action.loop_ids):
            raise Rejection("STALE_ROLE", "axis references differ from the selected state's role mapping")
        factors = row.get("parameters", [])
        if not isinstance(factors, list):
            raise Rejection("INVALID_SUBMISSION", "parameters must be an ordered list")
        action.render(factors)
        selected.append((action, tuple(factors)))
    if len(selected) > 1:
        _independent([_scope_footprint(base, action) for action, _ in selected])
    return selected


def _certified_tree(current, action, dsl, raw):
    if not isinstance(raw, dict) or raw.get("status") != "CERTIFIED":
        reason = raw.get("reason", "native binder rejected the delta") if isinstance(raw, dict) else "no native receipt"
        raise Rejection("CERTIFICATION_REJECTED", reason)
    full = (*current.prefix, dsl)
    proposal = protocol.parse_reply("+".join(full))
    proof = dict(raw, proposal_dsl=proposal.dsl)
    if (any(c.get("legality") is False or c.get("exception") for c in proof["calls"])
            or not _bound_final(SimpleNamespace(proposal=proposal), proof)):
        raise Rejection("INVALID_COMPILER_RECEIPT", "incomplete or rejected native prefix witness")
    step = proof["steps"][-1]
    before, after = step["before"], step["after"]
    if before != current.tree or raw.get("state", after) != after:
        raise Rejection("INVALID_COMPILER_RECEIPT", "native receipt does not extend the selected state")
    proofs = step["coordinate_proofs"]
    if (not step["native_maps"] or set(proofs) != set(step["native_maps"])
            or any(p.get("verified") is not True for p in proofs.values())):
        raise Rejection("INVALID_COMPILER_RECEIPT", "missing native coordinate proof")
    affected = step["affected_computations"]
    levels = list(action.levels)
    bindings = step["bindings"]
    if "UNKNOWN" not in action.flags and set(affected) != set(action.affected):
        raise Rejection("INVALID_COMPILER_RECEIPT", "native computations differ from the selected scope")
    locations = [(action.comp, level) for level in levels]
    if action.other:
        locations.append((action.other, levels[0]))
    if len(locations) != len(bindings):
        raise Rejection("INVALID_COMPILER_RECEIPT", "native operand count differs")
    for (comp, level), witnessed in zip(locations, bindings):
        name, node = binding.level_of(before, comp, f"L{level}")
        if (witnessed["comp"] != name or witnessed["role"] != node["role"]
                or witnessed["node_id"] != node["node_id"]
                or set(witnessed["members"]) != set(node["members"])):
            raise Rejection("INVALID_COMPILER_RECEIPT", "native binding differs from issued axis")
    binding.ensure_scope(before, SimpleNamespace(comps=affected), action.op, levels, bindings)
    old_roles = binding.role_table(before)
    roles = binding.projected_roles(before, action.op, levels, affected, len(full))
    # Match the guarded padding projection in frozen binding.bind (used by ownership).
    if action.op.startswith("Tile"):
        for comp in affected:
            prior = old_roles[comp]
            if len(prior) == levels[-1]:
                tail = prior[levels[0]:]
                roles[comp] = (prior[:levels[0]] + [r+".outer" for r in tail]
                               + [bindings[-1]["role"]+".outer.guard0"] + [r+".inner" for r in tail])
    expected = binding.expected_ownership(before, action.op, levels, affected, bindings, roles, len(full))
    binding.verify_ownership(after, expected, old_roles, levels)
    return after


class Engine:
    """No durable mutation occurs before the caller receives a certified whole transition."""
    def __init__(self, certify: Callable[[State, str], dict]):
        self.certify = certify
        self._binder_calls = 0

    def cost_snapshot(self):
        costs = physical_cost_snapshot(self.certify)
        costs["g3_binder_calls"] = self._binder_calls
        return costs

    def preview(self, base: State, submission: dict) -> tuple[str, ...]:
        selected = _resolve(base, submission)
        return (*base.prefix, *(action.render(factors) for action, factors in selected))

    def apply(self, base: State, submission: dict) -> Transition:
        before = self.cost_snapshot()
        log = dict(base_state_id=base.state_id, state_version=base.version,
                   submission=deepcopy(submission), steps=[], rolled_back=False)
        current = base
        try:
            selected = _resolve(base, submission)
            batch = len(selected) > 1
            previous = []
            for index, (original, factors) in enumerate(selected):
                action = current.rebind(original) if index else original
                if batch:
                    current_scopes = [_scope_footprint(current, current.rebind(a) if index else a)
                                      for a, _ in selected[index:]]
                    _independent([*previous, *current_scopes])
                    previous.append(current_scopes[0])
                dsl = action.render(factors)
                fact = dict(action=dsl, requested_id=original.action_id, bound_id=action.action_id,
                            input_state_id=current.state_id,
                            scope_status="UNKNOWN" if "UNKNOWN" in action.flags else "SCOPE_COMPATIBLE")
                log["steps"].append(fact)
                self._binder_calls += 1
                raw = self.certify(current, dsl)
                fact["compiler_receipt"] = deepcopy(raw)
                tree = _certified_tree(current, action, dsl, raw)
                current = State.issued(base.program, base.version + 1, tree, raw,
                                       prefix=(*current.prefix, dsl), base_state_id=base.state_id)
            status = "CERTIFIED"
            log["new_state_id"] = current.state_id
        except (ValueError, KeyError, TypeError, IndexError, OSError, RuntimeError) as error:
            status = error.status if isinstance(error, Rejection) else "TRANSITION_REJECTED"
            log.update(rolled_back=True, reason=str(error))
            current = base
        log["transition_status"] = status
        log["physical_cost"] = physical_cost_delta(before, self.cost_snapshot())
        return Transition(status, current, len(log["steps"]), log)
