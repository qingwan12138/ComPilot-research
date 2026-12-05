"""Experimental STOP gate installed only on an explicitly selected R3.3 session."""
from collections import defaultdict
from copy import deepcopy
from itertools import zip_longest
import re


STOP = {"control": "STOP"}
MAX_REJECTIONS = 2
MAX_PROBES_PER_STOP = 3
HTTP_THRESHOLD = 8
CANDIDATE_THRESHOLD = 10
OPERATIONS = re.compile(r"^comp\d+\.([A-Za-z0-9]+)\(")


def family(operation):
    return "Tile" if operation in ("Tile2D", "Tile3D") else operation


class StopGate:
    """Retain frozen transport, accounting, certification, and accepted-STOP behavior."""

    def __init__(self, session, *, legal_families=None):
        self.session = session
        self.f = session.f
        self._request = session.request
        self._process = self.f.process
        self._legal_families = legal_families or self.legal_families
        self._attempted = defaultdict(set)
        self._probes = {}
        self._feedback = None
        self.rejections = 0
        self.probe_count = 0
        session.request = self.request
        self.f.process = self.process

    def request(self):
        request = self._request()
        if request is not None and self._feedback is not None:
            request["stop_gate_feedback"] = self._feedback
            self._feedback = None
        return request

    def process(self, response, **callbacks):
        if response != STOP:
            before = self.f.budget.candidates
            result = self._process(response, **callbacks)
            self.record_model_attempt(response, before)
            return result

        manager, budget = self.f.manager, self.f.budget
        if (self.rejections >= MAX_REJECTIONS or budget.http >= HTTP_THRESHOLD
                or budget.candidates >= CANDIDATE_THRESHOLD):
            return self._process(response, **callbacks)

        allowance = min(MAX_PROBES_PER_STOP, CANDIDATE_THRESHOLD - 1 - budget.candidates)
        origin, initial = manager.active_state, budget.candidates
        states = tuple(dict.fromkeys((origin, manager.incumbent_state, manager.base_state)))
        for index, identity in enumerate(states):
            remaining = allowance - (budget.candidates - initial)
            # Leave a probe for each fallback when the budget allows it.
            available = max(0, remaining - (len(states) - index - 1))
            unexplored = self._legal_families(identity, available)
            if not unexplored or budget.candidates >= CANDIDATE_THRESHOLD:
                continue
            if identity != origin:
                control = "REVERT_INCUMBENT" if identity == manager.incumbent_state else "RESET_ROOT"
                self._process({"control": control}, **callbacks)
            self.rejections += 1
            if getattr(self.session, "stop_reason", None) == "MODEL_STOP":
                del self.session.stop_reason
            speedup = manager.scores[manager.incumbent_state]
            self._feedback = (
                f"STOP rejected by CSE: current confirmed speedup is {speedup:.4f}x. "
                f"Unexplored primitive families with a legal target: {', '.join(unexplored)}. "
                "Continue searching from the active state."
            )
            self.session.sink(dict(status="STOP_GATE_REJECTED", rejection=self.rejections,
                                   http=budget.http, candidates=budget.candidates, previous_active=origin,
                                   active=identity, incumbent=manager.incumbent_state,
                                   legal_families=list(unexplored), feedback=self._feedback))
            return []
        return self._process(response, **callbacks)

    def record_model_attempt(self, response, before):
        if self.f.budget.candidates == before or not isinstance(response, dict):
            return
        if response.get("control") != "APPLY_DELTA":
            return
        inverse = {f"S{value}": identity for identity, value in self.f.serials.items()}
        identity = inverse.get(response.get("base_state_id"))
        if identity is None or response.get("state_version") != self.f.serials[identity]:
            return
        for delta in response.get("deltas", []):
            match = OPERATIONS.match(delta) if isinstance(delta, str) else None
            if match:
                self._attempted[identity].add(family(match[1]))

    def legal_families(self, identity, allowance):
        from r3.cse import build_cse
        from r3.grounding import normalize

        state = self.f.manager.states[identity]
        serial = self.f.serials[identity]
        record = self.session.root_access.record_for(state) if self.session.root_access is not None else None
        cse = build_cse(state, serial=serial, program_id=self.session.program_id,
                        workload_size=self.session.size, record=record)
        verified = set()
        pending = defaultdict(list)
        for primitive in cse["primitives"]:
            group = family(primitive["operation"])
            if group in self._attempted[identity]:
                continue
            for target in primitive["targets"]:
                dsl = target["dsl"]
                interface = target["current_interface"]
                if interface.get("status", interface.get("structural_status")) != "PASS":
                    continue
                previous = self._probes.get((identity, dsl))
                status = target["feasibility"]
                if previous is True or status == "PROVEN_FEASIBLE":
                    verified.add(group)
                elif previous is None and status == "NOT_PROBED":
                    pending[group].append(dsl)
        if verified or not allowance:
            return tuple(sorted(verified))

        # Probe one target per family before a second target in any family.
        for choices in zip_longest(*pending.values()):
            for group, dsl in zip(pending, choices, strict=True):
                if not dsl:
                    continue
                proposal = dict(control="APPLY_DELTA", base_state_id=f"S{serial}", state_version=serial,
                                deltas=[dsl])
                normalized, _ = normalize(state, serial, proposal, enabled=True, expected_base_id=identity)
                legal = self.probe(state, normalized, group, dsl)
                self._probes[identity, dsl] = legal
                if legal:
                    return (group,)
                allowance -= 1
                if allowance == 0:
                    return ()
        return ()

    def probe(self, state, normalized, group, dsl):
        from phase2_g.state import State
        from r2.execution import ensure_safe_outcome

        self.f.reserve_candidate()
        self.probe_count += 1
        row = dict(candidate_ordinal=self.f.budget.candidates, parent_state_id=state.state_id,
                   proposal=deepcopy(normalized), probe_only=True, family=group, dsl=dsl, B=0, V=0, E=0)
        original = state.to_dict()
        try:
            receipt = self.f._callback(row, "certify", self.session.backend.certify, state, normalized)
            ensure_safe_outcome(row)
            child = receipt.get("state")
            legal = receipt["status"] == "CERTIFIED"
            if legal:
                if not isinstance(child, State) or child.base_state_id != state.state_id:
                    raise RuntimeError("StopGate certification does not identify the probed parent")
                State.from_dict(child.to_dict())
            row["probe_certified"] = legal
            return legal
        finally:
            row["probe_status"] = row.get("status")
            row["status"] = "STOP_GATE_PROBE"
            row.pop("state", None)
            self.f.budget.record_cost(row)
            self.f.log.append(row)
            self.session.sink(dict(status="CANDIDATE_FINISHED", result=deepcopy(row)))
            if state.to_dict() != original:
                raise RuntimeError("StopGate legality probe mutated the active state")
