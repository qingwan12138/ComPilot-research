"""Offline-injectable stage interfaces. No default model, compiler, validator, or timer runner."""
import copy
import math
import json
import time
from dataclasses import asdict, dataclass

from .cache import ArtifactMemo
from .keys import ArtifactCacheKey, MeasurementCacheKey, BoundAction, make_skeleton
from m4_static.frontend_diag import LegalityAdapter, VGScopeConflictAdapter
from m4_static.formatter import append_feedback
from .diff_step import diff_step, action_parts, PARAMS
from .distiller import distill, format_m4, scope_identity
from .selector import backpropagate, choose, paired_reward
from .state import ExpansionAttempt, SearchEdge, SearchNode, Tree, canonical, checkpoint, fingerprint, recover


@dataclass(frozen=True)
class Config:
    budget_axis: str = "T"
    budget_limit: float = 30
    max_expand: int = 4
    exploration: float = 1.
    seed: int = 0
    context_cap: int = 4096

    def __post_init__(self):
        if (self.budget_axis not in {"T", "E", "H"} or not math.isfinite(self.budget_limit)
                or self.budget_limit <= 0 or self.max_expand < 1 or self.exploration < 0
                or not math.isfinite(self.exploration) or self.context_cap <= 0):
            raise ValueError("invalid search configuration")


def derive_skeleton(parent, bound, proposal):
    """Require JSON skeleton_witness with all actions in effective-schedule order.

    targets maps DSL group names to bound computation names when those differ.
    lineage contains all stable iterator identities referenced by this complete schedule.
    Skew params come from the native binding witness, including solved factors.
    """
    witness = bound["skeleton_witness"]
    if witness["workload"] != parent.workload_key:
        raise ValueError("bound witness workload mismatch")
    def sequence(row, field):
        values = row[field]
        if not isinstance(values, list):
            raise ValueError("expected JSON array for " + field)
        return tuple(values)
    computations = sequence(witness, "computations")
    lineage = sequence(witness, "lineage")
    targets = witness.get("targets", {})
    schedule = bound["active_schedule"]
    if list(map(action_parts, schedule)) != list(map(action_parts, proposal)):
        raise ValueError("bound schedule differs from proposed full schedule")
    rows = sequence(witness, "actions")
    if len(rows) != len(schedule):
        raise ValueError("incomplete bound action list")
    actions = []
    for text, row in zip(schedule, rows):
        target, op, args = action_parts(text)
        action = BoundAction(row["op"], sequence(row, "computations"), sequence(row, "iterators"),
                             row["scope"], sequence(row, "params"), sequence(row, "structure"))
        expected = targets.get(target, [target])
        if action.op != op or not isinstance(expected, list) or set(action.computations) != set(expected):
            raise ValueError("bound action transform or computation target mismatch")
        if not set(action.iterators).issubset(lineage):
            raise ValueError("bound action iterator missing from stable lineage")
        arity = PARAMS.get(op)
        if arity and tuple(map(int, args[-arity:])) != action.params:
            raise ValueError("bound parameter instance differs from proposal")
        actions.append(action)
    key = make_skeleton(witness["workload"], witness["source"], sequence(witness,"shape"),
                        computations, lineage, actions)
    family = json.loads(canonical(key.canonical_skeleton))
    if bound.get("skeleton_key", key.digest) != key.digest or bound.get("canonical_skeleton", family) != family:
        raise ValueError("supplied skeleton identity mismatches bound witness")
    bound["skeleton_key"] = key.digest
    bound["canonical_skeleton"] = family


class Controller:
    def __init__(self, root, config=None, clock=time.monotonic):
        self.config = config or Config()
        self.tree = Tree.rooted(root)
        self.tree.global_best = None
        baseline = self.tree.nodes[root.node_id]
        baseline.reward = paired_reward(asdict(baseline))
        if baseline.reward is not None and baseline.artifact_key and baseline.measurement_key:
            self.tree.global_best = asdict(baseline)
        else:
            baseline.reward = None
        self.memo = ArtifactMemo()
        self.ledger = {k: 0 for k in "TASBVEH"}
        self.clock = clock

    def save(self, directory):
        checkpoint(directory, {"version": 1, "config": asdict(self.config), "ledger": self.ledger,
                               "tree": asdict(self.tree), "cache": self.memo.to_dict()})

    @classmethod
    def load(cls, directory, clock=time.monotonic):
        snapshot = recover(directory)
        if snapshot["version"] != 1:
            raise ValueError("unknown M3 checkpoint version")
        tree = Tree.from_dict(snapshot["tree"])
        obj = cls(next(n for n in tree.nodes.values() if n.parent_id is None),
                  Config(**snapshot["config"]), clock)
        obj.tree, obj.ledger = tree, snapshot["ledger"]
        obj.memo = ArtifactMemo.from_dict(snapshot["cache"])
        return obj

    def step(self, hooks, *, required_input="", token_count=None):
        """One request at most. Caller supplies all stage hooks, native results and raw evidence."""
        start = self.clock()
        ledger_before = self.ledger.copy()
        cfg = self.config
        def exhausted():
            used = self.ledger[cfg.budget_axis]
            if cfg.budget_axis == "H":
                used += self.clock() - start
            return used >= cfg.budget_limit
        if exhausted():
            return None
        tree = self.tree
        parent = choose(tree, cfg.exploration, cfg.max_expand, cfg.seed)
        if parent is None:
            return None
        attempt = None
        stage = "CONTEXT"
        def run(name, counter, hook, *args):
            nonlocal stage
            stage = name
            if exhausted() and cfg.budget_axis == "H":
                raise TimeoutError("wall-clock budget reached before " + name)
            if counter:
                self.ledger[counter] += 1
            try:
                result = hook(*args)
            except Exception as exc:
                if name in {"BIND", "LEGALITY"} and hasattr(exc, "native_checks"):
                    charge_native(exc.native_checks, counter)
                raise
            if name in {"BIND", "LEGALITY"} and "native_checks" in result:
                charge_native(result["native_checks"], counter)
            return result

        def charge_native(actual, counter):
            if type(actual) is not int or actual < 0:
                raise ValueError("native_checks must be a nonnegative actual native-call count")
            self.ledger["S"] += actual - int(counter == "S")

        def finish(status):
            attempt.status = status
            return attempt

        def frontend_failure(receipt, adapter):
            if receipt is None:
                return
            try:
                record = receipt["record"]
                if record["proposal"] != "+".join(attempt.proposal):
                    raise ValueError("receipt proposal differs from selected expansion")
                if receipt.get("parent_id", parent.node_id) != parent.node_id:
                    raise ValueError("receipt parent differs from selected expansion")
                event = adapter.from_receipt(receipt)
                if event is None:
                    raise ValueError("receipt outcome differs from failed stage")
                feedback = append_feedback("", event, token_count=token_count).strip()
                evidence = {"attempt_id": attempt.attempt_id, "stage": stage,
                            "proposal": attempt.proposal, "event": asdict(event)}
                canonical(evidence)
                attempt.stages["M4_FRONTEND"] = evidence
                parent.m4_evidence = copy.deepcopy(evidence)
                parent.m4_feedback, parent.m4_delivered = feedback, False
            except Exception as exc:
                attempt.stages["STATIC_DIAGNOSTIC"] = {"stage": stage, "message": str(exc)}

        try:
            context = distill(tree, parent, cfg.context_cap, token_count, required_input)
            request, req_ref = hooks.request(context)
            if not req_ref:
                raise ValueError("raw request reference required")
            if exhausted():
                return None
            aid = f"a{len(tree.attempts)+1:06d}"
            attempt = ExpansionAttempt(aid, parent.node_id, request_ref=req_ref,
                                       raw_request=copy.deepcopy(request))
            tree.attempts.append(attempt)
            parent.N_expand += 1
            if parent.N_expand >= cfg.max_expand:
                parent.status = "EXPANSION_LIMIT"
            if parent.m4_feedback and parent.m4_feedback in context:
                parent.m4_delivered = True
            stage = "REQUEST"
            self.ledger["T"] += 1
            raw, ref = hooks.propose(request)
            attempt.response_ref, attempt.raw_response = ref, copy.deepcopy(raw)
            if not ref:
                raise ValueError("raw response reference required")
            parsed = run("PARSE", None, hooks.parse, raw)
            if parsed.get("decision") == "STOP":
                parent.status = "TERMINAL"
                return finish("STOP")
            self.ledger["A"] += 1
            proposal = parsed["schedule"]
            if not isinstance(proposal, list) or not all(isinstance(v, str) for v in proposal):
                raise ValueError("expected complete schedule action list")
            attempt.proposal = copy.deepcopy(proposal)
            parent.tried_actions.append(copy.deepcopy(proposal))
            edit = diff_step(parent.active_schedule, proposal)
            attempt.stages["DIFF"] = edit.kind
            if not edit.single:
                return finish(edit.kind)
            bound = run("BIND", None, hooks.bind, parent, proposal, edit)
            bound = json.loads(canonical(bound))
            attempt.stages["BIND"] = bound
            if not bound.get("ok"):
                frontend_failure(bound.get("planner_receipt"), VGScopeConflictAdapter)
                return finish("BIND_FAILED")
            derive_skeleton(parent, bound, proposal)
            legality = run("LEGALITY", "S", hooks.legal, bound)
            attempt.stages["LEGALITY"] = copy.deepcopy(legality)
            if not legality["ok"]:
                frontend_failure(legality.get("planner_receipt"), LegalityAdapter)
                if legality.get("proven_prefix"):
                    attempt.blacklist = {"scope": scope_identity(parent),
                                         "prefix": legality["proven_prefix"]}
                return finish("NATIVE_ILLEGAL")
            built = run("COMPILE", "B", hooks.build, bound)
            attempt.stages["COMPILE"] = {"ok": built["ok"], "ref": built.get("ref")}
            if not built["ok"]:
                return finish("COMPILE_FAILED")
            key = built.get("measurement_key")
            if not isinstance(key, MeasurementCacheKey):
                key = None
                attempt.stages["CACHE"] = "INCOMPLETE_IDENTITY"
            artifact = key.artifact if key else built.get("artifact_key")
            artifact_digest = artifact.digest if isinstance(artifact, ArtifactCacheKey) else None
            kernel = key.kernel if key else None
            stage = "STATIC"
            m4_record, feedback = None, ""
            try:
                static = self.memo.static_get(kernel) if key else None
                if static is None:
                    static = run("STATIC", None, hooks.static, built)
                    if key and static is not None:
                        self.memo.static_put(kernel, static)
                # Intrinsic kernel facts are reusable. Format comparisons against this parent.
                m4_record = run("M4_EVENT", None, hooks.m4_event, parent, built, static)
                canonical(m4_record)
                if m4_record is not None:
                    for name, expected in (("parent_id", parent.node_id), ("attempt_id", aid),
                                           ("artifact_key", artifact_digest)):
                        if name in m4_record and m4_record[name] != expected:
                            raise ValueError("M4 record mismatches " + name)
                feedback = format_m4(m4_record, token_count)
                attempt.stages["M4_EVENT"] = copy.deepcopy(m4_record)
            except Exception as exc:
                m4_record, feedback = None, ""
                # Missing optional static diagnostics must not gate independent V/E.
                attempt.stages["STATIC_DIAGNOSTIC"] = {"stage": stage, "message": str(exc)}
            hit = self.memo.lookup(key)
            if hit is not None:
                result = copy.deepcopy(hit.result)
                attempt.cache_source = hit.source
                attempt.stages["CACHE"] = "DUPLICATE_ARTIFACT"
            else:
                validation = run("VALIDATION", "V", hooks.validate, built)
                attempt.stages["VALIDATION"] = copy.deepcopy(validation)
                if validation.get("validation_status") != "VALID" or not validation.get("validation_ref"):
                    return finish("VALIDATION_FAILED")
                timing = run("MEASUREMENT", "E", hooks.measure, built)
                result = {**timing, **validation}
                if key and paired_reward(result) is not None:
                    self.memo.remember(key, aid, result)
            attempt.stages["RESULT"] = copy.deepcopy(result)
            if result.get("measurement_status") not in {"CONFIRMED", "UNCONFIRMED"}:
                return finish("MEASUREMENT_FAILED")
            reward = paired_reward(result)
            stage = "STATE"
            nid = f"n{len(tree.nodes):06d}"
            bound_state = {name: copy.deepcopy(bound[name]) for name in (
                "active_schedule", "iterator_lineage", "computation_scope", "parameter_instance",
                "preconditions", "skeleton_key")}
            action = copy.deepcopy(bound["action"])
            child = SearchNode(nid, parent.node_id, parent.depth + 1, parent.workload_key,
                               copy.deepcopy(proposal), **bound_state,
                               canonical_skeleton=copy.deepcopy(bound["canonical_skeleton"]),
                               m4_evidence=copy.deepcopy(m4_record),
                               action_history=copy.deepcopy(parent.action_history) + [action],
                               artifact_key=artifact_digest, measurement_key=key.digest if key else None,
                               legality_status="LEGAL", validation_status=result["validation_status"],
                               validation_ref=result["validation_ref"], measurement_ref=result.get("measurement_ref"),
                               measurement_status=result.get("measurement_status"),
                               paired_blocks=copy.deepcopy(result.get("paired_blocks", [])), reward=reward,
                               m4_feedback=feedback)
            def scope_hash(n):
                return fingerprint([n.computation_scope, n.iterator_lineage])
            edge = SearchEdge(parent.node_id, nid, edit.kind, action["transform"],
                              action["target_computations"], action["stable_iterators"],
                              action["parameter_change"], scope_hash(parent), scope_hash(child),
                              "LEGAL", req_ref, ref)
            tree.edges.append(edge)
            tree.nodes[nid] = child
            parent.children.append(nid)
            attempt.child_id = nid
            backpropagate(tree, child)
            return finish("CONFIRMED" if reward is not None else "UNCONFIRMED")
        except Exception as exc:
            if attempt is None:
                raise
            attempt.stages["ERROR"] = {"stage": stage, "type": type(exc).__name__, "message": str(exc)}
            return finish(stage + "_FAILED")
        finally:
            self.ledger["H"] += self.clock() - start
            if attempt is not None:
                attempt.ledger_after = self.ledger.copy()
                attempt.ledger_delta = {k: v - ledger_before[k] for k, v in self.ledger.items()}

