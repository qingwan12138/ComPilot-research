"""Offline request and journal adapter around the frozen Foundations processor.

The boundary never sends HTTP or supplies an execution backend. Replay/test
callers inject archived callbacks; charges use the same frozen Budget.
"""
from copy import deepcopy

from r3.cse import augment_request, build_cse

from .compact import render_messages, request_sections
from .menu import resolve_structural
from .protocol import MenuProtocol, menu_request, menu_system_prompt

_CANDIDATE_EVENTS = {"CANDIDATE_RESERVED", "CANDIDATE_FINISHED", "PHASE_RESERVED", "PHASE_RECEIPT"}


def current_cse(foundations, base_request, *, program_id, size, record=None):
    identity = foundations.manager.active_state
    state = foundations.manager.states[identity]
    serial = foundations.serials[identity]
    if base_request["state_id"] != f"S{serial}" or base_request["state_version"] != serial:
        raise ValueError("request does not bind the active certified state")
    if record is not None:
        record = {key: deepcopy(record[key]) for key in ("semantics", "certified_identity") if key in record}
    cse = build_cse(state, serial=serial, program_id=program_id, workload_size=size,
                    feedback=base_request["feedback"], record=record)
    cse["history"].update(deepcopy(base_request["history"]))
    return state, cse


class OfflineMenuArm:
    def __init__(self, foundations, program_id, *, run_seed, size="MEDIUM", sink=None, access_record=None):
        self.f = foundations
        self.program_id = program_id
        self.size = size
        self.sink = sink if sink is not None else foundations.event_sink
        self.access_record = access_record
        self.protocol = MenuProtocol(run_seed=run_seed)
        self._reserved = None
        self._cse = None

    def prepare(self):
        if self._reserved is not None:
            raise RuntimeError("resolve the reserved menu first")
        request = self.f.request()
        if request is None:
            return None, None
        active = self.f.manager.states[self.f.manager.active_state]
        record = self.access_record(active) if self.access_record is not None else None
        state, cse = current_cse(self.f, request, program_id=self.program_id,
                                 size=self.size, record=record)
        menu = self.offer(state, cse)
        if menu is None:
            return None, None
        return menu_request(augment_request(request, cse_enabled=True, cse=cse), menu), menu["menu_id"]

    def offer(self, state, cse):
        """Issue a ticket for the canonical CSE already built by the caller."""
        if self._reserved is not None or self.protocol.current is not None:
            raise RuntimeError("resolve the current menu before issuing another")
        self._cse = cse
        menu = self.protocol.issue(state, cse)
        self.sink(dict(status="ACTION_MENU", menu=deepcopy(menu)))
        if not menu["actions"]:
            self.protocol.current = None
            self.f.stopped = True
            self.sink(dict(status="MENU_EMPTY", menu_id=menu["menu_id"]))
            return None
        return menu

    def prepare_messages(self, system, program):
        """Prepare the compact Menu arm model input without opening a client."""
        request, ticket = self.prepare()
        if request is None:
            return None, None
        return render_messages(menu_system_prompt(system), program, request_sections(request)), ticket

    def reserve_http(self, request_menu_id):
        menu = self.protocol.current
        if self._reserved is not None or menu is None or request_menu_id != menu["menu_id"]:
            raise ValueError("only the current unreserved menu can be dispatched")
        self.f.budget.request()
        self._reserved = request_menu_id
        self.sink(dict(status="MENU_HTTP_RESERVED", menu_id=request_menu_id, http=self.f.budget.http))

    def apply(self, raw_reply, *, request_menu_id, certify, build, evaluate, contract):
        if self._reserved is None or self._reserved != request_menu_id:
            result = dict(status="INVALID_ACTION_ID", reason="reply lacks current reserved request identity")
            self.sink(result)
            return result
        self._reserved = None
        mgr = self.f.manager
        parent = mgr.states[mgr.active_state]
        result = self.protocol.resolve(raw_reply, request_menu_id=request_menu_id, state=parent, full_cse=self._cse)
        self.sink(deepcopy(result))
        tag = result["status"]
        if tag not in {"ACTION_SELECTED", "MODEL_STOP"}:
            return result

        lineage = result.get("lineage")
        sink = self.f.event_sink

        def marked(event):
            if lineage is not None and event["status"] in _CANDIDATE_EVENTS:
                event = deepcopy(event)
                event["lineage"] = dict(lineage)
                if event["status"] == "CANDIDATE_FINISHED":
                    event["result"]["lineage"] = dict(lineage)
            sink(event)

        self.f.event_sink = marked
        try:
            rows = self.f.process(result["response"], certify=certify, build=build, evaluate=evaluate,
                                  contract=contract)
        finally:
            self.f.event_sink = sink

        if lineage is not None:
            for row in rows:
                row["lineage"] = dict(lineage)
                proposal = row.get("proposal")
                if proposal is None or len(proposal["deltas"]) != 1:
                    continue
                action, values, _wire = resolve_structural(parent, self.f.serials[parent.state_id],
                                                            proposal["deltas"][0])
                entry = self.protocol.history.observe(parent.state_id, action.render(values), row,
                                                       parent_speedup=mgr.scores[parent.state_id])
                if "NATIVE_REJECTED" in entry["reasons"]:
                    self.sink(dict(status="NATIVE_REJECTED", candidate_ordinal=row["candidate_ordinal"],
                                   lineage=dict(lineage), parent_state_id=parent.state_id,
                                   canonical_action=action.render(values)))
        return dict(**result, candidates=rows)
