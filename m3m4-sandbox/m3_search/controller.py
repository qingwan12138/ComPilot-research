"""Offline-injectable stage interfaces. No default model, compiler, validator, or timer runner."""
import copy
import math
import json
import time
from dataclasses import asdict, dataclass, field
from uuid import uuid4

from .paired_retest import marginal_positive, reconcile
from .program_features import (extract_program_features, temporal_macro_hint,
                               temporal_proposal_violation, temporal_parallel_violation)
from .cache import ArtifactMemo, ArtifactSymbolKey
from .keys import ArtifactCacheKey, MeasurementCacheKey, BoundAction, SkeletonKey, make_skeleton
from m4_static.frontend_diag import IllegalPrefixMemory, LegalityAdapter, PrefixContext, VGScopeConflictAdapter, binding_result_receipt, consistent_rebind_state
from m4_static.formatter import append_feedback
from .diff_step import edit_witnesses, macro_diff, action_parts, PARAMS
from .distiller import current_feedback, distill, format_m4, scope_identity
from .selector import (backpropagate, best_snapshot, choose, paired_reward, record_expansion, record_incumbent,
                       DEFAULT_DUPLICATE_ELF_PENALTY, DEFAULT_MIN_PAIRED_BLOCKS, DEFAULT_MAX_SKELETON_EXPANSIONS,
                       DEFAULT_MAX_SKELETON_NO_IMPROVE)
from .state import ExpansionAttempt, SearchEdge, SearchNode, Tree, canonical, checkpoint, fingerprint, recover


@dataclass(frozen=True)
class Config:
    """run_id is unique by default and checkpointed. Source, compiler and target
    identify the execution contract. Absent or unknown identity quarantines
    illegal prefixes from repeat memory and the scoped blacklist. The source
    must match the source in the bound skeleton witness.
    """
    budget_axis: str = "T"
    budget_limit: float = 30
    max_expand: int = 4
    exploration: float = 1.
    seed: int = 0
    context_cap: int = 4096
    run_id: str = field(default_factory=lambda: uuid4().hex)
    source: str = ""
    compiler: str = ""
    target: str = ""

    min_paired_blocks: int = DEFAULT_MIN_PAIRED_BLOCKS
    max_skeleton_expansions: int = DEFAULT_MAX_SKELETON_EXPANSIONS
    max_skeleton_no_improve: int = DEFAULT_MAX_SKELETON_NO_IMPROVE

    duplicate_elf_penalty: float = DEFAULT_DUPLICATE_ELF_PENALTY

    policy_version: str = "v1.1"
    m4_mode: str = "auto"

    def __post_init__(self):
        if self.policy_version not in {"v1.1", "v1.2"} or self.m4_mode not in {"auto", "off"}:
            raise ValueError("expected policy_version v1.1/v1.2 and m4_mode auto/off")
        if any(type(v) is not int or v < 1 for v in (self.min_paired_blocks,
                self.max_skeleton_expansions, self.max_skeleton_no_improve)):
            raise ValueError("skeleton limits and min_paired_blocks must be positive integers")
        if (self.budget_axis not in {"T", "E", "H"} or not math.isfinite(self.budget_limit)
                or self.budget_limit <= 0 or self.max_expand < 1 or self.exploration < 0
                or not math.isfinite(self.duplicate_elf_penalty) or self.duplicate_elf_penalty < 0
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
    for index, (text, row) in enumerate(zip(schedule, rows)):
        target, op, args = action_parts(text)
        canonical_dsl = f"{target}.{op}({','.join(args)})"
        if type(row.get("index")) is not int or row["index"] != index or row.get("dsl") != canonical_dsl:
            raise ValueError("bound action row index or canonical DSL mismatch")
        action = BoundAction(row["op"], sequence(row, "computations"), sequence(row, "iterators"),
                             row["scope"], sequence(row, "params"), sequence(row, "structure"))
        expected = targets.get(target, [target])
        if op == "Fuse":
            if len(args) != 2:
                raise ValueError("fusion requires a partner and iterator")
            partner = targets.get(args[0], [args[0]])
            if len(expected) != 1 or len(partner) != 1:
                raise ValueError("fusion targets must identify unique concrete computations")
            expected = expected + partner
        if action.op != op or not isinstance(expected, list) or action.computations != tuple(expected):
            raise ValueError("bound action transform or computation target mismatch")
        if op == "Fuse":
            if (target == args[0] or len(expected) != 2 or len(set(expected)) != 2
                    or len(action.iterators) != 2):
                raise ValueError("fusion requires two distinct concrete operands")
        if len(expected) > 1 or "operand_bindings" in row:
            # A single DSL group may contain several concrete computations.
            # VG resolves a shared level to the first concrete member of that group.
            operands = (target, args[0]) if op == "Fuse" else (target,) * len(action.iterators)
            concrete_names = expected if op == "Fuse" else [expected[0]] * len(action.iterators)
            bindings = sequence(row, "operand_bindings")
            if len(bindings) != len(operands):
                raise ValueError("missing ordered native operand bindings")
            scopes = []
            for binding, operand, concrete, iterator in zip(bindings, operands, concrete_names, action.iterators):
                members = sequence(binding, "scope")
                if (binding.get("target") != operand or binding.get("computation") != concrete
                        or binding.get("iterator") != iterator or not iterator.startswith(concrete + "/")
                        or concrete not in members or not set(members).issubset(computations)
                        or len(members) != len(set(members))):
                    raise ValueError("bound operand disagrees with concrete iterator or scope")
                scopes.append(set(members))
            if op == "Fuse":
                affected = scopes[0] | scopes[1]
            elif len(scopes) == 1:
                affected = scopes[0]
            else:
                levels = [binding["level"] for binding in bindings]
                if any(type(level) is not int or level < 0 for level in levels):
                    raise ValueError("expected native materialized iterator levels")
                affected = scopes[levels.index(min(levels))]
            if (set(sequence(row, "affected_computations")) != affected
                    or action.scope != canonical(sorted(affected))):
                raise ValueError("bound operand scopes disagree with native action scope")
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
    def __init__(self, root, config=None, clock=time.monotonic, *, baseline_key=None, program=None):
        self.config = config or Config()
        self.program_features = extract_program_features(program or {})
        self.tree = Tree.rooted(root)
        self.tree.global_best = None
        baseline = self.tree.nodes[root.node_id]
        baseline.reward = paired_reward(asdict(baseline), self.config.min_paired_blocks)
        if baseline.reward is not None and baseline.artifact_key and baseline.measurement_key:
            self.tree.global_best = best_snapshot(baseline)
            record_incumbent(self.tree, baseline)
        else:
            baseline.reward = None
        self.memo = ArtifactMemo(self.config.min_paired_blocks)
        if baseline_key is not None:
            self._declare_baseline_contract(baseline, baseline_key)
        self.execution_contract_fingerprint = baseline.execution_contract_fingerprint
        self.prefix_memory = IllegalPrefixMemory()
        self.ledger = {k: 0 for k in "TASBVEH"}
        self.clock = clock

    @property
    def m4_enabled(self):
        return self.config.m4_mode == "auto" and (
            self.config.policy_version == "v1.1" or self.program_features["m4_enabled"])

    def _declare_baseline_contract(self, baseline, key):
        if not isinstance(key, MeasurementCacheKey):
            raise ValueError("baseline requires a complete MeasurementCacheKey")
        identities = ((baseline.artifact_key, key.artifact.digest),
                      (baseline.measurement_key, key.digest),
                      (baseline.execution_contract_fingerprint, key.execution_contract_fingerprint))
        if any(stored is not None and stored != supplied for stored, supplied in identities):
            raise ValueError("baseline identity mismatch")
        if baseline.artifact_key is not None and baseline.measurement_key is not None:
            self._seed_baseline(baseline, key)
        baseline.execution_contract_fingerprint = key.execution_contract_fingerprint

    def _seed_baseline(self, baseline, key):
        if not isinstance(key, MeasurementCacheKey) or (
                key.digest != baseline.measurement_key or key.artifact.digest != baseline.artifact_key):
            raise ValueError("baseline measurement contract does not match root identities")
        if baseline.reward is not None:
            receipt = {name: copy.deepcopy(getattr(baseline, name)) for name in
                       ("measurement_status", "validation_status", "measurement_ref",
                        "validation_ref", "noise_flagged", "paired_blocks")}
            self.memo.remember(key, baseline.node_id, receipt)

    def _upgrade_measurement(self, node, attempt):
        contract = attempt.stages["COMPILE"].get("execution_contract_fingerprint")
        if not contract or contract != self.execution_contract_fingerprint or contract != node.execution_contract_fingerprint:
            raise ValueError("upgrade execution contract mismatch")
        if not node.measurement_key or node.measurement_key != attempt.stages["COMPILE"].get("measurement_key"):
            raise ValueError("upgrade measurement key mismatch")
        result = attempt.stages["RESULT"]
        for name in ("measurement_status", "measurement_ref", "validation_ref", "validation_status",
                     "noise_flagged", "paired_blocks"):
            setattr(node, name, copy.deepcopy(result[name]))
        node.reward = paired_reward(result, self.config.min_paired_blocks)
        if node.parent_id is not None:
            backpropagate(self.tree, node)

    def save(self, directory):
        tree = asdict(self.tree)
        for row in tree["attempts"]:
            receipt = row["stages"].get("M4_DELIVERY_RECEIPT")
            row["m4_evidence_delivered"] = bool(receipt and receipt["exchange_sha256"] ==
                fingerprint([row["request_ref"], row["raw_request"], row["response_ref"],
                             row["raw_response"], receipt["parsed"], receipt["feedback"]]))
        checkpoint(directory, {"version": 1, "skeleton_key_schema_version": SkeletonKey.schema_version,
                               "execution_contract_fingerprint": self.execution_contract_fingerprint,
                               "program_features": self.program_features,
                               "config": asdict(self.config), "ledger": self.ledger,
                               "tree": tree, "cache": self.memo.to_dict(),
                               "illegal_prefixes": self.prefix_memory.to_rows()})
        # Publish delivery only after the raw exchange and decision are committed.
        for attempt, row in zip(self.tree.attempts, tree["attempts"]):
            attempt.m4_evidence_delivered = row["m4_evidence_delivered"]

    @classmethod
    def load(cls, directory, clock=time.monotonic):
        snapshot = recover(directory)
        if snapshot["version"] != 1:
            raise ValueError("unknown M3 checkpoint version")
        schema = snapshot.get("skeleton_key_schema_version")
        if schema != SkeletonKey.schema_version:
            raise ValueError(f"incompatible skeleton_key_schema_version {schema!r}, "
                             f"expected {SkeletonKey.schema_version!r}")
        tree = Tree.from_dict(snapshot["tree"])
        obj = cls(next(n for n in tree.nodes.values() if n.parent_id is None),
                  Config(**snapshot["config"]), clock)
        if obj.config.policy_version == "v1.2" and "program_features" not in snapshot:
            raise ValueError("v1.2 checkpoint missing program features")
        obj.program_features = snapshot.get("program_features", obj.program_features)
        obj.tree, obj.ledger = tree, snapshot["ledger"]
        obj.memo = ArtifactMemo.from_dict(snapshot["cache"], obj.config.min_paired_blocks)
        # Rebuild every derived score from qualified receipts, including legacy snapshots.
        baseline = next(n for n in tree.nodes.values() if n.parent_id is None)
        if snapshot.get("execution_contract_fingerprint") != obj.execution_contract_fingerprint:
            raise ValueError("checkpoint execution contract differs from root")
        if "execution_contract_fingerprint" not in snapshot and tree.attempts:
            raise ValueError("legacy checkpoint lacks frozen execution contract")
        tree.artifact_hits = {baseline.artifact_key: 1} if baseline.artifact_key else {}
        tree.global_best = None
        for node in tree.nodes.values():
            node.Q_stats.clear()
            node.duplicate_hits = node.consecutive_no_gain = 0
            node.reward = None
            if node.parent_id is None and node.artifact_key and node.measurement_key:
                node.reward = paired_reward(asdict(node), obj.config.min_paired_blocks)
                if node.reward is not None:
                    tree.global_best = best_snapshot(node)
                    record_incumbent(tree, node)
        for attempt in tree.attempts:
            child = tree.nodes.get(attempt.child_id)
            if child is not None:
                receipt = attempt.stages.get("RESULT", {})
                child.duplicate_artifact = bool(attempt.stages.get("COMPILE", {}).get("representative_node"))
                if child.measurement_key != attempt.stages.get("COMPILE", {}).get("measurement_key"):
                    raise ValueError("checkpoint child measurement key mismatch")
                child.noise_flagged = receipt.get("noise_flagged")
                if child.measurement_key and child.artifact_key:
                    contract = attempt.stages["COMPILE"].get("execution_contract_fingerprint")
                    if not contract or contract != obj.execution_contract_fingerprint or contract != child.execution_contract_fingerprint:
                        raise ValueError("checkpoint child execution contract mismatch")
                    child.reward = paired_reward(receipt, obj.config.min_paired_blocks)
                else:
                    attempt.stages["REWARD"] = "MISSING_MEASUREMENT_KEY"
                    attempt.status = "MISSING_MEASUREMENT_KEY"
                backpropagate(tree, child)
            if attempt.stages.get("UPGRADED_NODE"):
                obj._upgrade_measurement(tree.nodes[attempt.stages["UPGRADED_NODE"]], attempt)
            record_expansion(tree, attempt)
        obj.prefix_memory = IllegalPrefixMemory.from_rows(snapshot.get("illegal_prefixes", []))
        return obj

    def step(self, hooks, *, required_input="", token_count=None, remeasure=None):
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
        tree.prefix_environment = {"run": cfg.run_id, "source": cfg.source,
                                   "compiler": cfg.compiler, "target": cfg.target}
        parent = choose(tree, cfg.exploration, cfg.max_expand, cfg.seed,
                        cfg.max_skeleton_expansions, cfg.max_skeleton_no_improve,
                        duplicate_elf_penalty=cfg.duplicate_elf_penalty,
                        selector_version=cfg.policy_version, statement_count=self.program_features.get("statement_count"),
                        request_budget=cfg.budget_limit if cfg.budget_axis == "T" else None)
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
                return event
            except Exception as exc:
                attempt.stages["STATIC_DIAGNOSTIC"] = {"stage": stage, "message": str(exc)}

        def record_frontend_failure(receipt, adapter, *, source_matches=True):
            if not self.m4_enabled:
                return
            event = frontend_failure(receipt, adapter)
            if isinstance(event, str):  # A classification only; no scope fact to deliver.
                return event
            if event is None:
                return
            try:
                scope = scope_identity(parent)
                if adapter is LegalityAdapter and event.canonical_prefix:
                    context = PrefixContext(cfg.run_id, parent.workload_key,
                                            cfg.source if source_matches else "",
                                            cfg.compiler, cfg.target, scope)
                    event = self.prefix_memory.observe(context, event, attempt.attempt_id)
                    if event.first_occurrence:
                        attempt.blacklist = {"scope": scope, "prefix": event.canonical_prefix,
                                             "environment": tree.prefix_environment.copy(),
                                             "first_occurrence": event.first_occurrence,
                                             "repeat": event.repeat}
                feedback = append_feedback("", event, token_count=token_count).strip()
                evidence = {"attempt_id": attempt.attempt_id, "stage": stage,
                            "proposal": attempt.proposal, "scope": scope, "event": asdict(event),
                            "environment": tree.prefix_environment.copy()}
                canonical(evidence)
                attempt.stages["M4_FRONTEND"] = evidence
                parent.m4_evidence = copy.deepcopy(evidence)
                parent.m4_feedback = feedback
            except Exception as exc:
                attempt.stages["STATIC_DIAGNOSTIC"] = {"stage": stage, "message": str(exc)}

        try:
            adaptive = cfg.policy_version == "v1.2"
            hint = temporal_macro_hint(self.program_features) if adaptive else ""
            context = distill(tree, parent, cfg.context_cap, token_count, required_input,
                              include_m4=self.m4_enabled, guidance=hint)
            request, req_ref = hooks.request(context)
            if not req_ref:
                raise ValueError("raw request reference required")
            if exhausted():
                return None
            aid = f"a{len(tree.attempts)+1:06d}"
            attempt = ExpansionAttempt(aid, parent.node_id, request_ref=req_ref,
                                       raw_request=copy.deepcopy(request))
            attempt.stages["PARENT_SCOPE"] = scope_identity(parent)
            tree.attempts.append(attempt)
            parent.N_expand += 1
            if parent.N_expand >= cfg.max_expand:
                parent.status = "EXPANSION_LIMIT"
            feedback_sent = current_feedback(parent, tree.prefix_environment) if self.m4_enabled else ""
            def contains_feedback(value):
                if isinstance(value, str):
                    return feedback_sent in value
                if isinstance(value, dict):
                    return any(contains_feedback(part) for part in value.values())
                if isinstance(value, (list, tuple)):
                    return any(contains_feedback(part) for part in value)
                return False
            offered = bool(feedback_sent and contains_feedback(request))
            stage = "REQUEST"
            self.ledger["T"] += 1
            raw, ref = hooks.propose(request)
            attempt.response_ref, attempt.raw_response = ref, copy.deepcopy(raw)
            if not ref:
                raise ValueError("raw response reference required")
            if isinstance(raw, dict):
                choices = raw.get("choices") or []
                if (raw.get("truncated") or raw.get("finish_reason") in {"length", "max_tokens"}
                        or any(isinstance(c, dict) and c.get("finish_reason") in {"length", "max_tokens"}
                               for c in choices)):
                    raise ValueError("truncated model response")
            stage = "PARSE"
            if raw is None or raw == "" or raw == {} or raw == []:
                raise ValueError("empty model response")
            parsed = run("PARSE", None, hooks.parse, raw)
            def stage_delivery():
                if offered:
                    receipt = {"parsed": copy.deepcopy(parsed), "feedback": feedback_sent}
                    receipt["exchange_sha256"] = fingerprint([
                        req_ref, attempt.raw_request, ref, attempt.raw_response, parsed, feedback_sent])
                    attempt.stages["M4_DELIVERY_RECEIPT"] = receipt

            if parsed.get("decision") == "STOP":
                stage_delivery()
                parent.status = "TERMINAL"
                return finish("STOP")
            self.ledger["A"] += 1
            proposal = parsed["schedule"]
            if not isinstance(proposal, list) or not all(isinstance(v, str) for v in proposal):
                raise ValueError("expected complete schedule action list")
            stage_delivery()
            attempt.proposal = copy.deepcopy(proposal)
            parent.tried_actions.append(copy.deepcopy(proposal))
            macro = macro_diff(parent.active_schedule, proposal)
            attempt.stages["DIFF"] = macro.kind
            script = [asdict(edit) for edit in macro.edits]
            attempt.stages["MACRO_DIFF"] = {"edit_ops": script, "edge_kind": macro.kind, "edit_count": len(script),
                                            "reason": macro.reason}
            if not macro.edits:
                return finish(macro.kind)
            if adaptive and (reason := temporal_proposal_violation(self.program_features, proposal)):
                attempt.stages["TEMPORAL_GUARD"] = {"reason": reason, "source": "identity_prefix"}
                return finish(reason)
            bound = run("BIND", None, hooks.bind, parent, proposal)
            bound = json.loads(canonical(bound))
            attempt.stages["BIND"] = bound
            if not bound.get("ok"):
                adapters = {"illegal": LegalityAdapter, "rebind_required": VGScopeConflictAdapter}
                raw_failure = bound
                legacy = bound.get("planner_receipt") or {}
                if "outcome" not in bound and legacy:
                    record = legacy.get("record", {})
                    raw_failure = dict(bound, outcome=record.get("outcome"), status=record.get("outcome"),
                                       proposal=record.get("proposal"), steps=legacy.get("bindings"),
                                       calls=legacy.get("prefix_calls"),
                                       parent_id=legacy.get("parent_id", bound.get("parent_id", parent.node_id)))
                adapter = adapters.get(raw_failure.get("outcome"))
                if raw_failure is not bound and adapter is VGScopeConflictAdapter:
                    # Historical planner receipts store the final snapshot in the
                    # failed step's before field, not in a separate state field.
                    steps = raw_failure.get("steps") or []
                    calls = raw_failure.get("calls")
                    last = steps[-1] if steps and isinstance(steps[-1], dict) else {}
                    snapshot = bound.get("state", {} if raw_failure.get("steps") == [] else last.get("before"))
                    if (not isinstance(calls, list)
                            or any(not isinstance(c, dict) or c.get("legality") is not True for c in calls)
                            or not consistent_rebind_state(snapshot, steps,
                                                           bound.get("native_results", []))):
                        return finish("RECEIPT_REJECTED")
                    status = record_frontend_failure(legacy, adapter)
                    if status:
                        return finish(status)
                elif adapter:
                    rendered = [f"{target}.{op}({','.join(args)})"
                                for target, op, args in map(action_parts, proposal)]
                    receipt = binding_result_receipt(raw_failure, proposal, rendered)
                    if adapter is VGScopeConflictAdapter:
                        if receipt is None:
                            return finish("RECEIPT_REJECTED")
                        if not receipt["bindings"]:  # VG setup failed before the first action.
                            return finish("UNKNOWN_BINDING_FAILURE")
                    identity = (cfg.run_id, cfg.source, cfg.compiler, cfg.target, parent.workload_key)
                    complete = all(isinstance(v, str) and v.strip() and v.strip().upper() not in
                                   {"UNKNOWN", "UNAVAILABLE", "NONE"} for v in identity)
                    if (raw_failure.get("parent_id", parent.node_id) == parent.node_id
                            and bound.get("source") and (not cfg.source or bound["source"] == cfg.source)
                            and bound.get("workload") == parent.workload_key
                            and (adapter is VGScopeConflictAdapter or complete)):
                        status = record_frontend_failure(receipt, adapter)
                        if status:
                            return finish(status)
                if adapter is LegalityAdapter:
                    return finish("NATIVE_ILLEGAL")
                return finish("BIND_FAILED")
            derive_skeleton(parent, bound, proposal)
            if adaptive and (reason := temporal_parallel_violation(self.program_features, bound)):
                attempt.stages["TEMPORAL_GUARD"] = {"reason": reason, "source": "bound_witness"}
                return finish(reason)
            witnesses = edit_witnesses(parent, bound, macro.edits)
            attempt.stages["MACRO_DIFF"]["edit_witnesses"] = witnesses
            legality = run("LEGALITY", "S", hooks.legal, bound)
            attempt.stages["LEGALITY"] = copy.deepcopy(legality)
            if not legality["ok"]:
                record_frontend_failure(legality.get("planner_receipt"), LegalityAdapter,
                                        source_matches=bound.get("skeleton_witness", {}).get("source") == cfg.source)
                return finish("NATIVE_ILLEGAL")
            built = run("COMPILE", "B", hooks.build, bound)
            attempt.stages["COMPILE"] = {"ok": built["ok"], "ref": built.get("ref")}
            if not built["ok"]:
                return finish("COMPILE_FAILED")
            key = built.get("measurement_key")
            if not isinstance(key, MeasurementCacheKey):
                key = None
                attempt.stages["CACHE"] = "INCOMPLETE_IDENTITY"
            baseline = next(n for n in tree.nodes.values() if n.parent_id is None)
            if key:
                contract = key.execution_contract_fingerprint
                attempt.stages["COMPILE"].update(measurement_key=key.digest, execution_contract_fingerprint=contract)
                if self.execution_contract_fingerprint is None and key.digest == baseline.measurement_key:
                    self._declare_baseline_contract(baseline, key)
                    self.execution_contract_fingerprint = contract
                if contract != self.execution_contract_fingerprint:
                    attempt.stages["REWARD"] = "EXECUTION_CONTRACT_MISMATCH"
                    return finish("EXECUTION_CONTRACT_MISMATCH")
            artifact = key.artifact if key else built.get("artifact_key")
            if artifact is None and built.get("so_sha256"):
                artifact = ArtifactCacheKey(built["so_sha256"])
            artifact_digest = artifact.digest if isinstance(artifact, ArtifactCacheKey) else None
            representative = None
            if artifact_digest:
                representative = next((n for n in tree.nodes.values() if n.artifact_key == artifact_digest), None)
                if representative is not None:
                    attempt.stages["COMPILE"]["representative_node"] = representative.node_id
                attempt.stages["COMPILE"]["artifact_key"] = artifact_digest
                attempt.stages["COMPILE"]["identical_to_prior"] = (
                    representative is not None or
                    any(a.stages.get("COMPILE", {}).get("artifact_key") == artifact_digest
                        for a in tree.attempts[:-1]))
            bound_state = {name: copy.deepcopy(bound[name]) for name in (
                "active_schedule", "iterator_lineage", "computation_scope", "parameter_instance",
                "preconditions", "skeleton_key")}
            existing = None
            if representative is not None:
                existing = next((n for n in tree.nodes.values() if n.parent_id == parent.node_id
                                 and n.artifact_key == artifact_digest
                                 and all(getattr(n, field) == value for field, value in bound_state.items())
                                 and n.bound_actions == bound["skeleton_witness"]["actions"]), None)
                if existing is not None and key and existing.execution_contract_fingerprint != key.execution_contract_fingerprint:
                    attempt.stages["REWARD"] = "EXECUTION_CONTRACT_MISMATCH"
                    return finish("EXECUTION_CONTRACT_MISMATCH")
                if existing is not None and key and existing.measurement_key != key.digest:
                    attempt.stages["REWARD"] = "MEASUREMENT_KEY_MISMATCH"
                    return finish("MEASUREMENT_KEY_MISMATCH")
            stage = "STATIC"
            m4_record, feedback = None, ""
            if self.m4_enabled:
                try:
                    symbol = key.kernel.symbol if key else built.get("kernel_symbol")
                    elf_symbol = ArtifactSymbolKey(artifact.so_sha256, symbol) if artifact_digest and symbol else None
                    static_key = key.kernel if key else elf_symbol
                    static = self.memo.static_get(static_key) if static_key else None
                    if static is None:
                        static = run("STATIC", None, hooks.static, built)
                        if static_key and static is not None:
                            self.memo.static_put(static_key, static)
                    if elf_symbol and static is not None and static_key != elf_symbol:
                        self.memo.static_put(elf_symbol, static)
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
            # Older callers supply only root digests. The first exact contract
            # from a build can authenticate and materialize that baseline entry.
            hit = self.memo.lookup(key)
            if hit is None and key and baseline.artifact_key is not None and key.digest == baseline.measurement_key:
                self._seed_baseline(baseline, key)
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
                if adaptive and key and marginal_positive(timing, cfg.min_paired_blocks):
                    audit = {"initial": copy.deepcopy(timing), "measurement_key": key.digest}
                    attempt.stages["TIE_BREAKER"] = audit
                    retry = remeasure if remeasure is not None else getattr(hooks, "remeasure", None)
                    if cfg.budget_axis in {"E", "H"} and exhausted():
                        audit["decision"] = "BUDGET_EXHAUSTED"
                    elif not callable(retry):
                        audit["decision"] = "RETEST_UNAVAILABLE"
                    else:
                        try:
                            repeat = run("REMEASUREMENT", "E", retry, built, copy.deepcopy(timing))
                            audit["repeat"] = copy.deepcopy(repeat)
                            timing, audit["decision"] = reconcile(timing, repeat, key, cfg.min_paired_blocks)
                        except Exception as exc:
                            audit.update(decision="RETEST_FAILED", error=str(exc))
                result = {**timing, "validation_status": validation["validation_status"],
                          "validation_ref": validation["validation_ref"]}
                if key and paired_reward(result, cfg.min_paired_blocks) is not None:
                    self.memo.remember(key, aid, result)
            attempt.stages["RESULT"] = copy.deepcopy(result)
            if result.get("measurement_status") not in {"CONFIRMED", "UNCONFIRMED"}:
                return finish("MEASUREMENT_FAILED")
            reward = paired_reward(result, cfg.min_paired_blocks) if key else None
            if key is None:
                attempt.stages["REWARD"] = "MISSING_MEASUREMENT_KEY"

            stage = "STATE"
            nid = f"n{len(tree.nodes):06d}"
            if existing is not None:
                if reward is not None and (existing.reward is None or reward > existing.reward):
                    attempt.stages["UPGRADED_NODE"] = existing.node_id
                    self._upgrade_measurement(existing, attempt)
                return finish("DUPLICATE_ARTIFACT")
            witness_rows = bound["skeleton_witness"]["actions"]
            sides = [side for pair in witnesses for side in pair.values() if side]
            transform = action_parts(macro.edits[0].after or macro.edits[0].before)[1] if len(script) == 1 else "MACRO"
            action = {"transform": transform, "edit_count": len(script),
                      "target_computations": list(dict.fromkeys(c for side in sides for c in side.get("computations", []))),
                      "stable_iterators": list(dict.fromkeys(i for side in sides for i in side.get("iterators", []))),
                      "parameter_change": {"before": copy.deepcopy(parent.parameter_instance),
                                           "after": copy.deepcopy(bound["parameter_instance"])}}
            child = SearchNode(nid, parent.node_id, parent.depth + 1, parent.workload_key,
                               copy.deepcopy(proposal), **bound_state,
                               bound_actions=copy.deepcopy(witness_rows),
                               canonical_skeleton=copy.deepcopy(bound["canonical_skeleton"]),
                               m4_evidence=copy.deepcopy(m4_record),
                               action_history=copy.deepcopy(parent.action_history) + [action],
                               execution_contract_fingerprint=key.execution_contract_fingerprint if key else None,
                               duplicate_artifact=representative is not None,
                               artifact_key=artifact_digest, measurement_key=key.digest if key else None,
                               legality_status="LEGAL", validation_status=result["validation_status"],
                               validation_ref=result["validation_ref"], measurement_ref=result.get("measurement_ref"),
                               measurement_status=result.get("measurement_status"), noise_flagged=result.get("noise_flagged"),
                               paired_blocks=copy.deepcopy(result.get("paired_blocks", [])), reward=reward,
                               m4_feedback=feedback)
            def scope_hash(n):
                return fingerprint([n.computation_scope, n.iterator_lineage])
            edge = SearchEdge(parent.node_id, nid, macro.edits[0].kind if len(script) == 1 else "MACRO", action["transform"],
                              action["target_computations"], action["stable_iterators"],
                              action["parameter_change"], scope_hash(parent), scope_hash(child),
                              "LEGAL", req_ref, ref, edge_kind=macro.kind, edit_ops=copy.deepcopy(script),
                              edit_count=len(script), edit_witnesses=witnesses)
            tree.edges.append(edge)
            tree.nodes[nid] = child
            parent.children.append(nid)
            attempt.child_id = nid
            backpropagate(tree, child)
            if key is None:
                return finish("MISSING_MEASUREMENT_KEY")
            return finish("CONFIRMED" if reward is not None else "UNCONFIRMED")
        except Exception as exc:
            if attempt is None:
                raise
            attempt.stages["ERROR"] = {"stage": stage, "type": type(exc).__name__, "message": str(exc)}
            return finish(stage + "_FAILED")
        finally:
            self.ledger["H"] += self.clock() - start
            if attempt is not None:
                record_expansion(tree, attempt)
                attempt.ledger_after = self.ledger.copy()
                attempt.ledger_delta = {k: v - ledger_before[k] for k, v in self.ledger.items()}

