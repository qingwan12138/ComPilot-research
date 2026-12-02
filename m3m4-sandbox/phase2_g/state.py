"""Compiler-owned state and structural choices over a recorded VG prefix."""
from base64 import urlsafe_b64encode
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from itertools import permutations
import json
from types import SimpleNamespace

from .vg import binding


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _id(kind, *parts):
    return kind + "-" + sha256(_json(parts).encode()).hexdigest()


@dataclass(frozen=True)
class Action:
    state_id: str
    state_version: int
    action_id: str
    comp: str
    op: str
    levels: tuple
    loop_ids: tuple
    roles: tuple
    affected: tuple
    other: str | None
    flags: tuple
    lineage: tuple
    factor_count: int
    unroll_extent: int | None

    def to_dict(self):
        slots = []
        for idx in range(self.factor_count):
            limit = 2147483647 if self.unroll_extent is None else min(self.unroll_extent, 2147483647)
            slots.append({"name": "unroll_factor" if self.op == "Unroll" else f"tile_size_{idx + 1}",
                          "axis": self.loop_ids[idx], "type": "integer", "minimum": 2 if self.op == "Unroll" else 1,
                          "maximum": limit})
        return dict(affordance_id=self.action_id, state_id=self.state_id, state_version=self.state_version,
                    operation=self.op, receiver=self.comp, counterpart=self.other, axes=list(self.loop_ids),
                    affected_computations=list(self.affected), parameter_slots=slots, qualifications=list(self.flags))

    def render(self, factors=()):
        if len(factors) != self.factor_count or any(
                type(f) is not int or not 1 <= f <= 2147483647 for f in factors):
            raise ValueError(f"{self.op} requires {self.factor_count} positive native integer factors")
        if self.op == "Unroll" and factors[0] == 1:
            raise ValueError("reference unroll factor must be at least 2")
        if self.unroll_extent is not None and factors[0] > self.unroll_extent:
            raise ValueError("unroll factor exceeds current static loop extent")
        args = ([self.other] if self.other else []) + [f"L{i}" for i in self.levels]
        return f"{self.comp}.{self.op}({','.join(args + list(map(str, factors)))})"


@dataclass(frozen=True, slots=True)
class State:
    program: str
    version: int
    state_id: str
    base_state_id: str | None
    prefix: tuple
    _tree: str
    _receipt: str

    @classmethod
    def issued(cls, program, version, tree, receipt, *, prefix=(), base_state_id=None):
        """Trusted compiler adapter entry point. Proposal processing uses lookup only."""
        if not isinstance(program, str) or not program or type(version) is not int or version < 0:
            raise ValueError("missing compiler program identity or invalid version")
        if not isinstance(receipt, dict):
            raise ValueError("missing compiler receipt")
        if "status" in receipt:
            calls = receipt.get("calls")
            if (receipt["status"] != "CERTIFIED" or not isinstance(calls, list) or not calls
                    or any(c.get("legality") is False or c.get("exception") for c in calls)):
                raise ValueError("missing or rejected compiler witness")
            legals = [c for c in calls if c.get("operation") == "legality"]
            native = legals[-1] if legals else {}
            steps = receipt.get("steps")
            if (not isinstance(steps, list) or [s.get("action") for s in steps] != list(prefix)
                    or (steps and steps[-1].get("after") != tree)
                    or receipt.get("canonical") != native.get("schedule")):
                raise ValueError("receipt and certified state disagree")
        else:
            native = receipt
        if (native.get("operation") != "legality" or native.get("legality") is not True
                or not native.get("isl_ast") or not isinstance(native.get("schedule"), str)):
            raise ValueError("missing accepted native legality witness")
        if not isinstance(tree, dict) or not tree or not all(isinstance(c, str) for c in prefix):
            raise ValueError("invalid compiler state")
        # JSON ownership prevents aliasing with mutable receipt or model-side dictionaries.
        tree_data, receipt_data = _json(tree), _json(receipt)
        tree = json.loads(tree_data)
        for block in tree.values():
            for name, spec in block.items():
                if "schedule_members" in spec and "pieces" not in spec:
                    binding.verify_ownership({"block": {name: spec}},
                                             {name: list(map(set, spec["schedule_members"]))}, {}, [])
        identity = _id("state", program, version, base_state_id, prefix, tree_data, receipt_data)
        return cls(program, version, identity, base_state_id, tuple(prefix), tree_data, receipt_data)

    @property
    def tree(self):
        return json.loads(self._tree)

    @property
    def receipt(self):
        return json.loads(self._receipt)

    def to_dict(self):
        return dict(program=self.program, version=self.version, state_id=self.state_id,
                    base_state_id=self.base_state_id, prefix=list(self.prefix),
                    tree=self.tree, receipt=self.receipt)

    @classmethod
    def from_dict(cls, payload):
        result = cls.issued(payload["program"], payload["version"], payload["tree"], payload["receipt"],
                            prefix=payload["prefix"], base_state_id=payload["base_state_id"])
        if payload["state_id"] != result.state_id:
            raise ValueError("checkpoint state identity mismatch")
        return result

    @lru_cache(maxsize=8)
    def enumerate_actions(self):
        return tuple(_enumerate(self.state_id, self.version, self.tree, self._history_constraints()))

    def _history_constraints(self):
        # compilot_utils.is_new_optim_valid consults historical native comps and
        # original parallel iterator IDs. Raw AST-only receipts omit this history.
        events = []
        steps = self.receipt.get("steps", [])
        for index, dsl in enumerate(self.prefix):
            _, _, operation = dsl.partition(".")
            op, _, arguments = operation.partition("(")
            if op not in ("Parallelize", "Unroll"):
                continue
            step = steps[index] if index < len(steps) else {}
            owners = step.get("affected_computations")
            level = None
            if op == "Parallelize":
                if step.get("bindings"):
                    level = step["bindings"][0]["level"]
                elif arguments.startswith("L") and arguments[1:-1].isdigit():
                    level = int(arguments[1:-1])
            events.append((op, set(owners) if owners else None, level))
        return events

    @lru_cache(maxsize=8)
    def _addresses(self):
        # 96-bit abbreviations of the state-bound action hash are short enough
        # to copy. In the event of a collision use the full hash for that ID.
        result = {a.action_id: a for a in self.enumerate_actions()}
        compact = {}
        for action in self.enumerate_actions():
            digest = bytes.fromhex(action.action_id.removeprefix("action-"))
            handle = urlsafe_b64encode(digest[:12]).decode("ascii")
            if handle in compact:
                compact[handle] = None
            else:
                compact[handle] = action
        result.update({k: v for k, v in compact.items() if v is not None})
        return result

    def lookup(self, action_id):
        if not isinstance(action_id, str) or action_id not in self._addresses():
            raise ValueError("unknown or stale action_id")
        return self._addresses()[action_id]

    def role_mapping(self):
        result = {}
        for cid, block in self.tree.items():
            result[cid] = {}
            for name, spec in block.items():
                records = []
                for i, node in enumerate(spec["levels"]):
                    _, identity = _identity(self.state_id, cid, name, spec["levels"], i)
                    records.append(dict(role_id=identity, role=node["role"], level=i,
                                        schedule_level=node.get("schedule_level", i),
                                        ancestor_role_ids=[item["role_id"] for item in records],
                                        affected_computations=sorted(node["members"])))
                result[cid][name] = records
        return result

    def contract(self):
        return dict(state_id=self.state_id, state_version=self.version,
                    base_state_id=self.base_state_id, active_prefix=list(self.prefix),
                    program=self.program, role_mapping=self.role_mapping())

    def certified_contract(self):
        roles = self.role_mapping()
        rows = [role for group in roles.values() for path in group.values() for role in path]
        return dict(program=self.program, state_id=self.state_id, state_version=self.version,
                    base_state_id=self.base_state_id, active_prefix=list(self.prefix),
                    computation_tree=self.tree, role_mapping=roles, compiler_receipt=self.receipt,
                    iterator_lineage={r["role_id"]: r["ancestor_role_ids"] for r in rows},
                    scope_ownership={r["role_id"]: r["affected_computations"] for r in rows})

    def prompt_contract(self):
        """Lossless menu rows use indices into dictionaries local to this request."""
        addresses = {a.action_id: key for key, a in self._addresses().items()}
        scopes, roles, role_indices = {}, [], {}
        operations, qualifications, menu = {}, {}, []
        for cid, group in self.role_mapping().items():
            for name, path in group.items():
                for record in path:
                    scope = tuple(record["affected_computations"])
                    role_indices[record["role_id"]] = len(roles)
                    roles.append([cid, name, record["role"], record["level"], record["schedule_level"],
                                  scopes.setdefault(scope, len(scopes)),
                                  [role_indices[ancestor] for ancestor in record["ancestor_role_ids"]]])
        for action in self.enumerate_actions():
            op = operations.setdefault(action.op, len(operations))
            scope = scopes.setdefault(action.affected, len(scopes))
            flags = qualifications.setdefault(action.flags, len(qualifications))
            menu.append([addresses[action.action_id], op, [role_indices[k] for k in action.loop_ids],
                         scope, flags, action.unroll_extent])
        return dict(state_id=self.state_id, state_version=self.version, base_state_id=self.base_state_id,
                    active_prefix=list(self.prefix), program=self.program,
                    role_columns=["receiver", "computation", "role", "level", "schedule_level", "scope", "ancestors"],
                    roles=roles, scopes=[list(s) for s in scopes],
                    operations=list(operations), qualifications=[list(q) for q in qualifications],
                    menu_columns=["affordance_id", "operation", "axes", "scope", "qualifications", "unroll_max"],
                    menu=menu, parameters="Tile2D/3D: one tile size per ordered axis. Unroll: one factor, "
                    "minimum 2, bounded by unroll_max when present. Others: []. Integers in [1,2147483647].",
                    response={"apply": {"control": "APPLY_DELTA", "state_id": "<copy state_id>",
                                        "state_version": "<copy integer state_version>",
                                        "actions": [{"affordance_id": "<copy menu handle>", "parameters": []}]},
                              "other_controls": {"control": "<one of the offered controls>"},
                              "limits": "1 action, or 2–3 independent Parallelize actions in order. "
                                        "Menu indices start at 0. Fuse uses receiver of second axis as counterpart."})

    def menu(self):
        return [action.to_dict() for action in self.enumerate_actions()]

    def resolve(self, op, comp, refs, *, other=None):
        tree = self.tree
        levels = []
        for ref in refs:
            try:
                _, node = binding.level_of(tree, comp, ref)
                levels.append(node["level"])
            except ValueError:
                if not ref.startswith("L") or not ref[1:].isdigit():
                    raise
                levels.append(int(ref[1:]))
        for action in self.enumerate_actions():
            if (action.comp, action.op, action.other, action.levels) == (comp, op, other, tuple(levels)):
                return action
        raise ValueError("requested operation is outside the certified structural menu")

    def rebind(self, original):
        hits = [a for a in self.enumerate_actions() if
                (a.comp, a.op, a.other, a.lineage, a.affected) ==
                (original.comp, original.op, original.other, original.lineage, original.affected)]
        if len(hits) != 1:
            raise ValueError("lineage no longer binds uniquely")
        return hits[0]


def _shapes(tree, comp, rank):
    for i in range(rank):
        yield "Reverse", (i,), None
        yield "Unroll", (i,), None
        if i < 2:
            yield "Parallelize", (i,), None
        if len(tree[comp]) == 1:
            for other, block in tree.items():
                if comp != other and len(block) == 1 and len(next(iter(block.values()))["levels"]) > i:
                    yield "Fuse", (i,), other
        for width in (2, 3):
            if i + width <= rank:
                yield f"Tile{width}D", tuple(range(i, i + width)), None
    for i, j in permutations(range(rank), 2):
        yield "Interchange", (i, j), None
        if j == i + 1:
            yield "Skew", (i, j), None


def _identity(state_id, cid, name, path, i):
    ancestors = tuple((entry.get("role"), tuple(sorted(entry["members"]))) for entry in path[:i + 1])
    return (cid, name, ancestors), _id("loop", state_id, cid, name, path[i]["node_id"], ancestors)


def _enumerate(state_id, version, tree, history):
    # Reconstruct subtree membership independently by traversing certified computation paths.
    subtrees = {}
    for group in tree.values():
        for name, spec in group.items():
            for entry in spec["levels"]:
                subtrees.setdefault(tuple(entry["node_id"]), set()).add(name)
    for comp, block in tree.items():
        if not block:
            continue
        rank = min(len(spec["levels"]) for spec in block.values())
        for op, levels, other in _shapes(tree, comp, rank):
            action = _candidate(state_id, version, tree, subtrees, comp, op, levels, other, history)
            if action:
                yield action


def _candidate(state_id, version, tree, subtrees, comp, op, levels, other, history):
    locations = [(comp, i) for i in levels]
    if other:
        locations.append((other, levels[0]))
    nodes, lineage, loop_ids, roles = [], [], [], []
    uncertain = False
    for cid, i in locations:
        block = tree[cid]
        try:
            name, node = binding.level_of(tree, cid, f"L{i}")
        except ValueError:
            # Preserve a structurally possible but unresolved operand as UNKNOWN.
            # In a multi-computation block different concrete nodes are ambiguous.
            name, spec = next(iter(block.items()))
            node = spec["levels"][i]
            uncertain = True
        if op != "Parallelize" and node.get("schedule_level", i) != i:
            return None
        nodes.append(dict(node, comp=name))
        role = node.get("role")
        roles.append(role)
        axis_lineage, identity = _identity(state_id, cid, name, block[name]["levels"], i)
        lineage.append(axis_lineage)
        loop_ids.append(identity)
        uncertain |= role is None or bool(block[name].get("pieces"))
    if other:
        if nodes[0]["comp"] == nodes[1]["comp"]:
            return None
        affected = subtrees[tuple(nodes[0]["node_id"])] | subtrees[tuple(nodes[1]["node_id"])]
        # Distinct single-computation receivers can have additional shared ancestors.
        # The exact native fusion scope then requires constructor evidence.
        uncertain |= affected != {nodes[0]["comp"], nodes[1]["comp"]}
    else:
        # Pinned Interchange initializes from its innermost operand. Tiling
        # initializes from the outermost operand, including padded branches.
        idx = levels.index(max(levels) if op == "Interchange" else min(levels))
        affected = subtrees[tuple(nodes[idx]["node_id"])]
    try:
        binding.ensure_scope(tree, SimpleNamespace(comps=sorted(affected)), op, list(levels), nodes)
    except (KeyError, ValueError):
        return None
    if op in ("Interchange", "Skew"):
        outer, inner = sorted(nodes, key=lambda n: n["level"])
        # An archived direct-child edge and empty statement list witness the
        # frozen two-operand nesting predicate. Other pairs go back to VG.
        uncertain |= outer.get("children") != [inner["node_id"]] or outer.get("direct") != []
    for previous, owners, parallel_level in history:
        if owners is not None and affected.isdisjoint(owners):
            continue
        potential_conflict = (previous == "Unroll"
                              or (op == "Interchange" and (parallel_level is None or parallel_level in levels))
                              or (op.startswith("Tile") and (parallel_level is None or levels[0] < parallel_level)))
        if potential_conflict:
            if owners is not None and (previous == "Unroll" or parallel_level is not None):
                return None
            uncertain = True
    flags = ("UNKNOWN", "REQUIRES_NATIVE_CHECK") if uncertain else (
        "SCOPE_COMPATIBLE", "STRUCTURALLY_ELIGIBLE", "REQUIRES_NATIVE_CHECK")
    factor_count = len(levels) if op.startswith("Tile") else int(op == "Unroll")
    lo, hi = nodes[0].get("lower"), nodes[0].get("upper")
    extent = hi - lo if op == "Unroll" and type(lo) is int and type(hi) is int else None
    if extent is not None and extent < 2:
        return None
    return Action(state_id, version, _id("action", state_id, comp, op, loop_ids, other),
                  comp, op, levels, tuple(loop_ids), tuple(roles), tuple(sorted(affected)),
                  other, flags, tuple(lineage), factor_count, extent)
