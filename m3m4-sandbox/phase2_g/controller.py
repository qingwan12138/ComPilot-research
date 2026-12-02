"""Opt-in grounded linear and frozen-M3 search. No default transport or backend."""
from __future__ import annotations

import json
import math
import os
import re
import time
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from statistics import median
from .messages import WindowExceeded, allowed_controls
from .transition import PHYSICAL_COUNTERS, physical_cost_delta, physical_cost_snapshot

from m3_search.controller import Config, Controller, derive_skeleton
from m3_search.diff_step import PARAMS, action_parts
from m3_search.selector import backpropagate, choose, paired_reward, record_expansion
from m3_search.state import (ExpansionAttempt, SearchEdge, SearchNode, SkeletonStats, Tree, canonical,
                             checkpoint, fingerprint, recover)
from phase2_stage1a.cache import RunCache, Scope
from phase2_stage1a.qfix import credit_self


APPLY = "APPLY_DELTA"
REVERT = "REVERT_INCUMBENT"
RESET = "RESET_ROOT"
STOP = "STOP"
COUNTERS = ("http_post", "logical_request", "independent_schedule_attempt", "atomic_action_attempt",
            "atomic_native_check", "certified_transition", "B", "V", "E", "H", "input_tokens", "output_tokens",
            "revert_count", "reset_count", *PHYSICAL_COUNTERS)


class ResourceStop(RuntimeError):
    """The native worker reached a physical resource limit; preserve its journal and halt."""


def bounded_error(value, limit=240):
    text = str(value)
    return text if len(text) <= limit else text[:limit-1] + "…"


def performance(receipt, min_blocks=3, status=None):
    status = status or receipt.get("measurement_status") or "UNMEASURED"
    noisy = receipt.get("noise_flagged") is True or status == "UNCONFIRMED"
    confirmed = not noisy and paired_reward(receipt, min_blocks) is not None
    if not confirmed and status == "CONFIRMED":
        status = "INSUFFICIENT_EVIDENCE"
    result = {"status":"UNCONFIRMED (noise_flagged)" if noisy else status}
    blocks = receipt.get("paired_blocks", [])
    if blocks and all(isinstance(pair,(list,tuple)) and len(pair)==2 and
                      all(type(x) in (int,float) and math.isfinite(x) and x > 0 for x in pair)
                      for pair in blocks):
        result["baseline_ms"] = median(b for b,c in blocks)
        result["candidate_ms"] = median(c for b,c in blocks)
        if confirmed:
            result["speedup"] = median(b/c for b,c in blocks)
    return result


def grounded_node(parent, state, key):
    """Construct frozen M3's concrete witness from the certified native full prefix."""
    tree = state.tree
    targets = {group:list(members) for group, members in tree.items()}
    iterator_lineage = {name:[level["role"] for level in spec["levels"]]
                        for block in tree.values() for name,spec in block.items()}
    lineage = {name+"/"+role for name, roles in iterator_lineage.items() for role in roles}
    receipt = state.receipt
    rows = []
    for index, (dsl, step) in enumerate(zip(state.prefix, receipt["steps"], strict=True)):
        target, op, args = action_parts(dsl)
        if dsl != step["action"]:
            raise ValueError("native receipt disagrees with full schedule")
        groups = [target,args[0]] if op == "Fuse" else [target]
        bindings = step["bindings"]
        operands = groups if op == "Fuse" else [target]*len(bindings)
        iterators = [b["comp"]+"/"+b["role"] for b in bindings]
        lineage.update(iterators)
        affected = step["affected_computations"]
        arity = PARAMS.get(op,0)
        params = list(map(int,args[-arity:])) if arity else []
        if op == "Skew":
            params = step.get("skew_factors")
            if params is None:
                for i in step["native_call_indices"]:
                    info = str(receipt["calls"][i].get("additional_info",""))
                    match = re.search(r"skewing_factors:\s*\[?\s*(-?\d+)[,\s]+(-?\d+)",info)
                    if match:
                        params = list(map(int,match.groups()))
                        break
            if not params:
                raise ValueError("missing native solved skew factors")
        rows.append(dict(index=index, dsl=dsl, op=op, computations=[n for g in groups for n in targets[g]],
                         iterators=iterators, scope=canonical(sorted(set(affected))), params=params, structure=[],
                         affected_computations=affected, native_action=step["native_action"],
                         native_calls=step["native_call_indices"],
                         operand_bindings=[dict(target=g, computation=b["comp"], iterator=it,
                                                level=b["level"],scope=sorted(b["members"]))
                                           for g,b,it in zip(operands,bindings,iterators,strict=True)]))
    schedule = list(state.prefix)
    bound = dict(active_schedule=schedule, skeleton_witness=dict(workload=key.workload,source=key.source,
                 shape=list(key.shape),computations=[n for names in targets.values() for n in names],
                 targets=targets,lineage=sorted(lineage),actions=rows))
    derive_skeleton(parent, bound, schedule)
    return SearchNode("",parent.node_id,parent.depth+1,parent.workload_key,schedule,schedule,iterator_lineage,
                      targets,{str(i):r["params"] for i,r in enumerate(rows) if r["params"]},bound["skeleton_key"],
                      canonical_skeleton=bound["canonical_skeleton"], bound_actions=rows, legality_status="LEGAL")


class GroundedController:
    """Single-writer completed-round journal. Transport reports every POST, including retries."""

    modes = ("A+G", "D+G")

    def __init__(self, mode, root_node, root_state, scope, config, directory, *, baseline=None):
        if mode not in self.modes or not isinstance(config, Config):
            raise ValueError("expected A+G/D+G and a frozen M3 Config")
        if config.run_id != scope.run or config.seed != scope.seed:
            raise ValueError("M3 config and cache scope disagree")
        self.mode, self.scope, self.config = mode, scope, config
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        if any(self.directory.iterdir()):
            raise ValueError("existing run directory: resume instead")
        self.cache_path = self.directory / "run-cache.json"
        self.cache = RunCache(scope, state_path=self.cache_path)
        baseline_key = None
        root_node = deepcopy(root_node)
        if baseline is not None:
            product, verification, measurement = baseline
            self.cache.seed(root_node.node_id, product, verification, measurement)
            baseline_key = product.key
            for name, identity in (("measurement_key", baseline_key.digest),
                                   ("artifact_key", baseline_key.artifact.digest)):
                if getattr(root_node,name) not in (None,identity):
                    raise ValueError("baseline key differs from declared root")
                setattr(root_node,name,identity)
            root_node.validation_status = verification["validation_status"]
            root_node.validation_ref = verification["validation_ref"]
            for field in ("measurement_status","measurement_ref","noise_flagged","paired_blocks"):
                if measurement and field in measurement:
                    setattr(root_node,field,deepcopy(measurement[field]))
        self.tree = Controller(root_node, config, baseline_key=baseline_key, self_q=True).tree
        self.root = self.active = self.incumbent = root_node.node_id
        self.states = {self.root: root_state}
        self.history = []
        self.state_serials = {root_state.state_id: 0}
        self.serial_states = {"0": root_state.state_id}
        self.next_state_serial = 1
        self.certificates = {}
        self.ledger = dict.fromkeys(COUNTERS, 0)
        self.stopped = False
        self._save()

    def _save(self):
        self._state_numbers()
        checkpoint(self.directory, {
            "version": 2, "mode": self.mode, "scope": asdict(self.scope), "config": asdict(self.config),
            "tree": asdict(self.tree), "states": {k:v.to_dict() for k,v in self.states.items()},
            "run_cache": json.loads(self.cache_path.read_text(encoding="utf8")),
            "root": self.root, "active": self.active, "incumbent": self.incumbent,
            "history": self.history, "ledger": self.ledger, "stopped": self.stopped,
            "certificates": self.certificates,
            "state_serials": self.state_serials, "serial_states": self.serial_states,
            "next_state_serial": self.next_state_serial})

    @classmethod
    def resume(cls, directory, *, state_loader=None):
        if state_loader is None:
            from .state import State
            state_loader = State.from_dict
        self = cls.__new__(cls)
        self.directory = Path(directory)
        snap = recover(self.directory)
        if snap["version"] not in (1, 2):
            raise ValueError("unsupported grounded checkpoint")
        self.scope, self.config = Scope(**snap["scope"]), Config(**snap["config"])
        self.cache_path = self.directory / "run-cache.json"
        transport = self.directory / "transport.json"
        if transport.exists():
            record = json.loads(transport.read_text(encoding="utf8"))
            if snap["history"] and snap["history"][-1]["round_id"] == record["round_id"]:
                transport.unlink()
            elif record["status"] == "POST_STARTED":
                raise ValueError("ambiguous in-flight POST requires a transport receipt")
        pending = self.directory / "in-flight.json"
        if pending.exists():
            reservation = json.loads(pending.read_text(encoding="utf8"))
            if not snap["history"] or snap["history"][-1]["round_id"] != reservation["round_id"]:
                raise ValueError("in-flight round requires physical-receipt reconciliation")
            pending.unlink()
        if self.cache_path.exists():
            durable = json.loads(self.cache_path.read_text(encoding="utf8"))
            if durable != snap["run_cache"]:
                raise ValueError("divergent durable run cache requires physical-receipt reconciliation")
        temp = self.cache_path.with_suffix(".recover")
        temp.write_text(canonical(snap["run_cache"]), encoding="utf8")
        os.replace(temp, self.cache_path)
        self.cache = RunCache(self.scope, state_path=self.cache_path)
        self.tree = Tree.from_dict(snap["tree"])
        self.tree.artifact_hits = snap["tree"]["artifact_hits"]
        self.tree.skeleton_stats = {k:SkeletonStats(**v) for k,v in snap["tree"]["skeleton_stats"].items()}
        self.states = {k:state_loader(v) for k,v in snap["states"].items()}
        for field in ("mode","root","active","incumbent","history","ledger","stopped","certificates"):
            setattr(self, field, snap[field])
        for field in PHYSICAL_COUNTERS:
            self.ledger.setdefault(field, 0)
        fields = ("state_serials", "serial_states", "next_state_serial")
        if snap["version"] == 1 and not any(field in snap for field in fields):
            self.state_serials = {}
            self.serial_states = {}
            self.next_state_serial = 0
            self._state_numbers()
        else:
            if not all(field in snap for field in fields):
                raise ValueError("incomplete state serial mapping")
            for field in fields:
                setattr(self, field, snap[field])
            self._validate_state_numbers(self._committed_state_numbers())
        return self

    def remaining_http(self):
        """Maximum further POSTs for a request-budgeted transport, including its retries."""
        if self.config.budget_axis == "T":
            return max(0, int(self.config.budget_limit - self.ledger["http_post"]))
        return None

    def _parent(self):
        cfg = self.config
        axis = "http_post" if cfg.budget_axis == "T" else cfg.budget_axis
        if self.stopped or self.remaining_http() == 0 or self.ledger[axis] >= cfg.budget_limit:
            return None
        if self.mode != "D+G":
            return self.tree.nodes[self.active]
        return choose(self.tree, cfg.exploration, cfg.max_expand, cfg.seed,
                      cfg.max_skeleton_expansions, cfg.max_skeleton_no_improve,
                      request_budget=cfg.budget_limit if cfg.budget_axis == "T" else None,
                      duplicate_elf_penalty=cfg.duplicate_elf_penalty)

    def _committed_state_numbers(self):
        # Only complete transitions enter history. Batch-local intermediate states
        # and rolled-back attempts never receive run-local identities.
        digests = dict.fromkeys([self.states[self.root].state_id] + [
            row["child_state_id"] for row in self.history if row.get("child_state_id")])
        return {digest: serial for serial, digest in enumerate(digests)}

    def _validate_state_numbers(self, expected):
        if (not isinstance(self.state_serials, dict) or not isinstance(self.serial_states, dict)
                or type(self.next_state_serial) is not int
                or any(type(serial) is not int for serial in self.state_serials.values())
                or self.state_serials != expected
                or self.serial_states != {str(serial): identity for identity, serial in expected.items()}
                or self.next_state_serial != len(expected)
                or any(state.state_id not in expected for state in self.states.values())):
            raise ValueError("inconsistent state serial mapping or next allocator")

    def _state_numbers(self):
        expected = self._committed_state_numbers()
        prior = {identity: serial for identity, serial in expected.items() if serial < self.next_state_serial}
        # Validate existing identities before extending; never silently renumber.
        if (self.state_serials != prior or self.serial_states != {
                str(serial): identity for identity, serial in prior.items()}
                or len(prior) != self.next_state_serial):
            raise ValueError("inconsistent state serial allocator")
        for identity, serial in expected.items():
            if identity not in self.state_serials:
                self.state_serials[identity] = serial
                self.serial_states[str(serial)] = identity
                self.next_state_serial += 1
        self._validate_state_numbers(expected)
        return dict(self.state_serials)

    def _state_summary(self, node_id, numbers):
        node = self.tree.nodes[node_id]
        evidence = {key:getattr(node, key) for key in
                    ("measurement_status", "measurement_ref", "validation_status", "validation_ref",
                     "paired_blocks", "noise_flagged")}
        return dict(node_id=node_id, state_id=f"S{numbers[self.states[node_id].state_id]}",
                    performance=performance(evidence, self.config.min_paired_blocks))

    def request(self):
        parent = self._parent()
        if parent is None:
            return None
        base = self.states[parent.node_id]
        controls = list(allowed_controls(self.mode))
        numbers = self._state_numbers()
        request = dict(base.prompt_contract(numbers[base.state_id]), parent_id=parent.node_id, controls=controls)
        request["active_state"] = self._state_summary(parent.node_id, numbers)
        request["incumbent_state"] = self._state_summary(self.incumbent, numbers)
        if self.mode == "A+G":
            request["root_state"] = {"node_id":self.root, "state_id":"S0"}
        if self.history:
            last = self.history[-1]
            transition = last.get("transition") or {}
            outcome = dict(base_state_id=f"S{numbers[last['parent_state_id']]}", status=last["status"])
            if transition.get("new_state_id") in numbers:
                outcome["new_state_id"] = f"S{numbers[transition['new_state_id']]}"
            for name in ("transition_status","reason","rolled_back"):
                if name in transition:
                    outcome[name] = transition[name]
            # Requests are stateless. G1/G2 rejects have no native step, so retain
            # the model's rejected wire delta as feedback without repairing it.
            submitted = last.get("response")
            if transition.get("rolled_back") and isinstance(submitted, dict):
                deltas = submitted.get("deltas")
                if isinstance(deltas, list):
                    outcome["rejected_deltas"] = [bounded_error(value) for value in deltas[:3]
                                                   if isinstance(value, str)]
            # Keep the native rejection tied to its source computation and action.
            steps = transition.get("steps") or []
            if steps and transition.get("rolled_back"):
                step = steps[-1]
                native = step.get("compiler_receipt") or {}
                outcome["last_action"] = step.get("action")
                outcome["native_status"] = native.get("status")
                if "reason" in native:
                    outcome["native_reason"] = native["reason"]
            if last.get("measurement_status") is not None:
                outcome["performance"] = performance(last.get("measurement") or {},
                                                      self.config.min_paired_blocks,
                                                      last.get("measurement_status"))
            if last.get("error"):
                outcome["error"] = last["error"]
            for key in ("reason", "native_reason", "last_action", "error"):
                if key in outcome:
                    outcome[key] = bounded_error(outcome[key])
            request["last_outcome"] = outcome
        return request

    def _write_transport(self, record, *, initial=False):
        path = self.directory / "transport.json"
        target = path if initial else path.with_suffix(".tmp")
        with target.open("x" if initial else "w", encoding="utf8") as out:
            out.write(canonical(record))
            out.flush()
            os.fsync(out.fileno())
        if not initial:
            os.replace(target, path)

    def run_round(self, post, *, engine, build, verify, measure, bind_node=None, clock=time.monotonic):
        """One logical request, one POST per post(request) invocation, caller-directed retries.

        post returns {response, retry: bool, input_tokens: int, output_tokens: int}.
        A known transport failure returns response=None. An exception leaves the POST
        reservation ambiguous and blocks reissue until its receipt is reconciled.
        A READY transport journal replays its completed receipt without issuing another POST.
        """
        path = self.directory / "transport.json"
        request = self.request()
        if request is None:
            raise RuntimeError("run ended")
        if path.exists():
            record = json.loads(path.read_text(encoding="utf8"))
        else:
            record = dict(round_id=f"r{len(self.history)+1}", request=request,
                          status="RETRY", receipts=[], H=0)
            self._write_transport(record, initial=True)
        if record["request"] != request or record["round_id"] != f"r{len(self.history)+1}":
            raise ValueError("transport record differs from selected parent or logical round")
        available = self.remaining_http()
        while record["status"] == "RETRY":
            if self._parent() is None or (available is not None and len(record["receipts"]) >= available):
                raise ValueError("no budget for reserved transport retry")
            prepared = None
            if hasattr(post, "prepare"):
                try:
                    prepared = post.prepare(request, post_index=self.ledger["logical_request"])
                except WindowExceeded as exc:
                    failure = self.directory / "window_failure.json"
                    tmp = failure.with_suffix(".tmp")
                    tmp.write_text(canonical(dict(exc.evidence, round_id=record["round_id"],
                                                  status="WINDOW_EXCEEDED", http_post=0)), encoding="utf8")
                    os.replace(tmp, failure)
                    raise
                record["prepared"] = prepared
            record["status"] = "POST_STARTED"
            self._write_transport(record)
            start = clock()
            raw = post.send_prepared(prepared) if prepared is not None else post(deepcopy(request))
            elapsed = max(0, clock()-start)
            if (not isinstance(raw, dict) or not {"response","retry","input_tokens","output_tokens"} <= raw.keys()
                    or type(raw["retry"]) is not bool
                    or any(type(raw[k]) is not int or raw[k] < 0 for k in ("input_tokens","output_tokens"))):
                raise ValueError("ambiguous POST: incomplete transport receipt")
            record["receipts"].append(deepcopy(raw))
            record["H"] += elapsed
            retry = raw["retry"] and (available is None or len(record["receipts"]) < available)
            if self.config.budget_axis == "H" and self.ledger["H"] + record["H"] >= self.config.budget_limit:
                retry = False
            record["status"] = "RETRY" if retry else "READY"
            self._write_transport(record)
        if record["status"] != "READY":
            raise ValueError("ambiguous in-flight POST requires a transport receipt")
        receipts = record["receipts"]
        return self.step(receipts[-1]["response"], engine=engine, build=build, verify=verify, measure=measure,
                         bind_node=bind_node, http=len(receipts), h=record["H"], clock=clock,
                         input_tokens=sum(r["input_tokens"] for r in receipts),
                         output_tokens=sum(r["output_tokens"] for r in receipts))

    def step(self, response, *, engine, build, verify, measure, bind_node=None, http=1,
             input_tokens=0, output_tokens=0, h=0, clock=time.monotonic):
        """Consume a real response (or None on transport failure); h includes elapsed transport time.

        Each APPLY counts one independent_schedule_attempt and the number of submitted action slots
        in atomic_action_attempt. atomic_native_check counts actual G3 binder invocations; a replayed
        certificate counts zero. A committed certificate counts one certified_transition per delta.
        build(state) -> Build/BuildFailure; verify(build), measure(build, validation) use
        RunCache contracts. bind_node(parent_node, certified_state) returns a SearchNode
        carrying its bound full-schedule skeleton, lineage and instance.
        A deterministic local driver may pass http=0 only without a transport journal;
        run_round always consumes one or more actual POST receipts.
        """
        start = clock()
        req = self.request()
        if req is None:
            raise RuntimeError("run ended")
        if (any(type(i) is not int or i < 0 for i in (http, input_tokens, output_tokens))
                or not math.isfinite(h) or h < 0):
            raise ValueError("invalid transport receipt")
        if ((http == 0 and (self.directory / "transport.json").exists())
                or (self.remaining_http() is not None and http > self.remaining_http())):
            raise ValueError("transport receipt exceeds available POSTs or lacks a POST")
        parent = self.tree.nodes[req["parent_id"]]
        base = self.states[parent.node_id]
        ref = f"r{len(self.history)+1}"
        attempt = ExpansionAttempt(ref, parent.node_id, ref, ref, deepcopy(req), deepcopy(response))
        delta = dict.fromkeys(COUNTERS, 0)
        delta.update(http_post=http, logical_request=1, input_tokens=input_tokens, output_tokens=output_tokens)
        control = response.get("control") if isinstance(response,dict) else None
        row = {"round_id": ref, "parent_id": parent.node_id, "parent_state_id": base.state_id,
               "request": req, "response": deepcopy(response), "control": control,
               "candidate_origin": None, "mode": self.mode,
               "features": dict(top2=False, m4_in_prompt=False, prefix_recovery=False, stage_coverage=False), "transition": None, "child_id": None,
               "cache_source": {"L1":None,"L2":None,"L3":None}, "ledger_delta": delta}
        transport = self.directory / "transport.json"
        if transport.exists():
            journal = json.loads(transport.read_text(encoding="utf8"))
            receipts = journal["receipts"]
            if (journal["status"] != "READY" or journal["round_id"] != ref or journal["request"] != req
                    or len(receipts) != http or receipts[-1]["response"] != response or journal["H"] != h
                    or sum(r["input_tokens"] for r in receipts) != input_tokens
                    or sum(r["output_tokens"] for r in receipts) != output_tokens):
                raise ValueError("completed transport receipt required")
            row["transport_receipts"] = receipts
        pending = self.directory / "in-flight.json"
        with pending.open("x", encoding="utf8") as stream:
            stream.write(canonical({"round_id":ref, "request":req, "response":response, "http_post":http,
                                    "input_tokens":input_tokens, "output_tokens":output_tokens, "H":h}))
            stream.flush()
            os.fsync(stream.fileno())
        provider = getattr(getattr(self, "runtime", None), "binder", None) if self.mode == "A+" else engine
        physical_before = physical_cost_snapshot(provider)
        try:
            try:
                if response is None and row.get("transport_receipts"):
                    receipt = row["transport_receipts"][-1]
                    row["status"] = receipt.get("status", "TRANSPORT_FAILURE")
                    if "error" in receipt:
                        row["error"] = receipt["error"]
                else:
                    self._consume(row, attempt, base, parent, engine, build, verify, measure, bind_node)
            finally:
                delta.update(physical_cost_delta(physical_before, physical_cost_snapshot(provider)))
        except ResourceStop as exc:
            # The POST is complete. Physical callbacks may have partially finished.
            # Keep in-flight.json and transport receipts for explicit reconciliation.
            failure = self.directory / "resource-stop.json"
            tmp = failure.with_suffix(".tmp")
            tmp.write_text(canonical({"round_id":ref,"status":"RESOURCE_STOP","reason":str(exc),
                                      "ledger_delta_before_stop":delta}),encoding="utf8")
            os.replace(tmp, failure)
            raise
        except Exception as exc:
            row["status"] = "HOOK_ERROR"
            row["error"] = f"{type(exc).__name__}: {exc}"
        if self.mode == "D+G":
            parent.N_expand += 1
            if parent.status != "TERMINAL" and parent.N_expand >= self.config.max_expand:
                parent.status = "EXPANSION_LIMIT"
        attempt.status = row["status"]
        delta["H"] = h + max(0, clock()-start)
        for key, value in delta.items():
            self.ledger[key] += value
        attempt.ledger_delta, attempt.ledger_after = deepcopy(delta), dict(self.ledger)
        self.tree.attempts.append(attempt)
        if self.mode == "D+G":
            record_expansion(self.tree, attempt)
        row.update(active=self.active, incumbent=self.incumbent, ledger_after=dict(self.ledger))
        self.history.append(row)
        self._save()
        pending.unlink()
        transport.unlink(missing_ok=True)
        return deepcopy(row)

    def _consume(self, row, attempt, base, parent, engine, build, verify, measure, bind_node):
        req, response, control = row["request"], row["response"], row["control"]
        delta = row["ledger_delta"]
        if control not in req["controls"]:
            row["status"] = "TRANSPORT_FAILURE" if response is None else "CONTROL_REJECTED"
        elif control != APPLY:
            if set(response) != {"control"}:
                row["status"] = "CONTROL_SCHEMA_REJECTED"
            else:
                row["status"] = control
                if control == REVERT:
                    self.active = self.incumbent
                    delta["revert_count"] = 1
                elif control == RESET:
                    self.active = self.root
                    delta["reset_count"] = 1
                elif self.mode != "D+G":
                    self.stopped = True
                else:
                    parent.status = "TERMINAL"
        else:
            self._apply(row, attempt, base, parent, engine, build, verify, measure, bind_node)

    def _apply(self, row, attempt, base, parent, engine, build, verify, measure, bind_node):
        delta = row["ledger_delta"]
        submission = dict(row["response"])
        del submission["control"]
        delta["independent_schedule_attempt"] = 1
        actions = submission.get("deltas")
        if set(submission) != {"base_state_id","state_version","deltas"}:
            row["status"] = "CONTROL_SCHEMA_REJECTED"
            return
        delta["atomic_action_attempt"] = len(actions) if isinstance(actions, list) else 0
        if isinstance(actions, list) and actions:
            row["candidate_origin"] = "single_delta" if len(actions) == 1 else "independent_delta_batch"
        from .transition import Rejection, native_submission
        try:
            submission = native_submission(base, self._state_numbers()[base.state_id], submission)
        except Rejection as error:
            row.update(status=error.status, transition=dict(base_state_id=base.state_id,
                       state_version=base.version, submission=submission, steps=[], rolled_back=True,
                       transition_status=error.status, reason=str(error)))
            return
        try:
            schedule = list(engine.preview(base, submission))
        except (ValueError, KeyError, TypeError):
            result = engine.apply(base, submission)
            row.update(status=result.status, transition=deepcopy(result.receipt))
            delta["atomic_native_check"] = result.actions_attempted
            return
        parent.tried_actions.append(deepcopy(schedule))
        attempt.proposal = schedule
        identity = fingerprint([base.state_id, schedule])
        saved = self.certificates.get(identity)
        if saved is None:
            result = engine.apply(base, submission)
            row.update(status=result.status, transition=deepcopy(result.receipt))
            delta["atomic_native_check"] = result.actions_attempted
            if result.status != "CERTIFIED":
                return
            state = result.state
            if list(state.prefix) != schedule:
                raise ValueError("G3 certified a different full schedule")
            self.certificates[identity] = {"state":state.to_dict(), "receipt":deepcopy(result.receipt),
                                           "source":attempt.attempt_id}
        else:
            state = type(base).from_dict(saved["state"])
            row.update(transition=deepcopy(saved["receipt"]), certificate_source=saved["source"])
        delta["certified_transition"] = 1
        row["child_state_id"] = state.state_id
        def counted(counter, callback, *args):
            delta[counter] += 1
            return callback(*args)

        outcome = self.cache.attempt(attempt.attempt_id, parent.node_id, schedule,
                                     lambda:counted("B", build, state),
                                     lambda b:counted("V", verify, b),
                                     lambda b,v:counted("E", measure, b, v))
        delta.update(outcome.ledger_delta)
        row.update(status=outcome.status, cache_source=outcome.cache_source,
                   validation=outcome.validation, measurement=outcome.measurement,
                   measurement_status=outcome.measurement_status, noisy_sources=list(outcome.noisy_sources))
        if outcome.build is None:
            return
        key = outcome.build.key
        duplicate = key.artifact.digest in self.tree.artifact_hits
        attempt.stages["COMPILE"] = {"artifact_key":key.artifact.digest, "identical_to_prior":duplicate}
        row["measurement_key"] = key.digest
        if (not outcome.validation or outcome.validation.get("validation_status") != "VALID"
                or outcome.status in ("ARTIFACT_UNAVAILABLE", "INVALID_VALIDATION_RECEIPT")):
            return
        child = grounded_node(parent,state,key) if bind_node is None else deepcopy(bind_node(parent,state))
        if child.active_schedule != schedule or not child.skeleton_key:
            raise ValueError("node adapter disagrees with certified state")
        child.node_id, child.parent_id, child.depth = attempt.attempt_id, parent.node_id, parent.depth+1
        child.children, child.Q_stats, child.N_expand = [], {}, 0
        child.measurement_key, child.artifact_key = key.digest, key.artifact.digest
        child.execution_contract_fingerprint = self.scope.contract
        child.duplicate_artifact = duplicate
        child.validation_status, child.validation_ref = "VALID", outcome.validation["validation_ref"]
        observed = outcome.measurement or {}
        child.measurement_status = outcome.measurement_status
        child.noise_flagged = observed.get("noise_flagged")
        child.measurement_ref, child.paired_blocks = observed.get("measurement_ref"), observed.get("paired_blocks",[])
        child.reward = paired_reward(observed, self.config.min_paired_blocks)
        fields = ("active_schedule", "iterator_lineage", "computation_scope", "parameter_instance",
                  "preconditions", "skeleton_key", "bound_actions", "artifact_key")
        existing = next((self.tree.nodes[n] for n in parent.children
                         if all(getattr(self.tree.nodes[n],f) == getattr(child,f) for f in fields)), None)
        attempt.cache_source = outcome.cache_source["L3"]
        if existing is not None:
            if existing.measurement_key != key.digest or existing.execution_contract_fingerprint != self.scope.contract:
                row["status"] = "MEASUREMENT_KEY_MISMATCH"
                return
            row["child_id"] = existing.node_id
            if child.reward is not None and (existing.reward is None or existing.reward < child.reward):
                for name in ("reward", "validation_status", "validation_ref", "measurement_status",
                             "measurement_ref", "paired_blocks", "noise_flagged"):
                    setattr(existing, name, getattr(child,name))
                attempt.stages["UPGRADED_NODE"] = existing.node_id
                self._credit(existing,key)
            if self.mode != "D+G":
                self.active = existing.node_id
            return
        self.tree.nodes[child.node_id] = child
        self.states[child.node_id] = state
        parent.children.append(child.node_id)
        attempt.child_id = row["child_id"] = child.node_id
        attempt.cache_source = outcome.cache_source["L3"]
        self.tree.edges.append(SearchEdge(parent.node_id, child.node_id, APPLY, APPLY, [], [], {},
                               base.state_id, state.state_id, "CERTIFIED", attempt.request_ref,
                               attempt.response_ref, edit_ops=deepcopy(submission["deltas"]),
                               edge_kind="GROUNDED_DELTA", edit_count=len(submission["deltas"])))
        self._credit(child,key)
        if self.mode != "D+G":
            self.active = child.node_id

    def _credit(self, child, key):
        if self.mode == "D+G":
            credit_self(child, {key.digest:key}, self.scope.contract, self.config.min_paired_blocks)
        backpropagate(self.tree, child)
        incumbent_reward = self.tree.nodes[self.incumbent].reward
        if child.reward is not None and child.reward > (incumbent_reward or 0):
            self.incumbent = child.node_id
