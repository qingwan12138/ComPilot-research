"""Offline controller integration with fully synthetic stage receipts."""
from dataclasses import replace

import pytest

from m3_search.controller import Controller
from m3_search.distiller import scope_identity
from test_m3_0 import Hooks, OP, engine


class IllegalHooks(Hooks):
    def legal(self, bound):
        return {"ok": False, "planner_receipt": {
            "record": {"outcome": "illegal", "proposal": OP},
            "bindings": [{"step": 1, "error": "illegal"}],
            "prefix_calls": [{"operation": "legality", "legality": False, "schedule": "native(P)"}]}}


def setup():
    return engine(max_expand=10, run_id="r", source="fixture-source", compiler="cc", target="cpu"), IllegalHooks()


def test_real_prefix_resume_and_distill(tmp_path):
    ctl, hooks = setup()
    first = ctl.step(hooks)
    assert first.blacklist["prefix"] == "native(P)" and not first.blacklist["repeat"]
    assert not first.m4_evidence_delivered
    ctl.save(tmp_path)
    ctl = Controller.load(tmp_path, clock=lambda: 0)
    second = ctl.step(hooks)
    assert second.blacklist["first_occurrence"] == first.attempt_id
    assert second.stages["M4_FRONTEND"]["event"]["repeat"]
    assert not second.m4_evidence_delivered
    ctl.save(tmp_path)
    assert second.m4_evidence_delivered and "native(P)" in hooks.context
    third = ctl.step(hooks)
    assert not third.m4_evidence_delivered
    ctl.save(tmp_path)
    assert third.m4_evidence_delivered and "REPEAT_ILLEGAL_PREFIX" in hooks.context
    assert all(ctl.ledger[k] == 0 for k in "BVE")


@pytest.mark.parametrize("key", ["run_id", "target", "compiler", "workload_key", "preconditions",
                                 "iterator_lineage", "computation_scope"])
def test_cross_context_never_repeats(key):
    ctl, hooks = setup()
    ctl.step(hooks)
    if hasattr(ctl.config, key):
        ctl.config = replace(ctl.config, **{key: "different"})
    else:
        setattr(ctl.tree.nodes["root"], key, "different" if key == "workload_key" else {"new": [1]})
    next_attempt = ctl.step(hooks)
    assert not next_attempt.blacklist["repeat"]
    assert "native(P)" not in hooks.context and not next_attempt.m4_evidence_delivered


@pytest.mark.parametrize("failure", ["exception", "missing_ref", "truncated", "malformed", "stripped"])
def test_delivery_retry_persistence(tmp_path, failure):
    ctl, hooks = setup()
    ctl.step(hooks)
    parent = ctl.tree.nodes["root"]
    feedback, evidence = parent.m4_feedback, parent.m4_evidence
    if failure == "exception":
        def fail(_):
            raise OSError("offline request failure")
        hooks.propose = fail
    elif failure == "missing_ref":
        hooks.propose = lambda _: ({"full": [OP], "stop": False}, None)
    elif failure == "truncated":
        hooks.propose = lambda _: ({"choices": [{"finish_reason":"length"}], "stop": True}, "raw")
    elif failure == "malformed":
        hooks.propose = lambda _: ({}, "raw")
    else:
        hooks.request = lambda _: ({"content": "stripped"}, "req")
        hooks.bind = lambda *args: {"ok": False}
    failed = ctl.step(hooks)
    assert not failed.m4_evidence_delivered and parent.m4_evidence == evidence
    assert parent.m4_feedback == feedback
    ctl.save(tmp_path)
    loaded = Controller.load(tmp_path, clock=lambda: 0)
    retry = Hooks()
    retry.bind = lambda *args: {"ok": False}
    for _ in range(2):
        subsequent = loaded.step(retry)
        assert not subsequent.m4_evidence_delivered
        loaded.save(tmp_path)
        assert subsequent.m4_evidence_delivered
        assert feedback in retry.context
    assert not loaded.tree.attempts[1].m4_evidence_delivered


@pytest.mark.parametrize("field,value", [("source", ""), ("source", "other-source"), ("compiler", "UNKNOWN"),
                                         ("target", ""), ("run_id", "")])
def test_missing_identity_quarantines_prefix(field, value):
    ctl, hooks = setup()
    ctl.config = replace(ctl.config, **{field: value})
    for _ in range(2):
        attempt = ctl.step(hooks)
        assert attempt.blacklist is None and not attempt.stages["M4_FRONTEND"]["event"]["repeat"]
        assert "native(P)" not in hooks.context
    assert ctl.prefix_memory.to_rows() == []


def test_unstructured_legality_hint_cannot_enter_memory():
    ctl, hooks = setup()
    hooks.legal = lambda bound: {"ok": False, "proven_prefix": "UNATTESTED"}
    attempt = ctl.step(hooks)
    assert attempt.status == "NATIVE_ILLEGAL" and attempt.blacklist is None
    assert ctl.prefix_memory.to_rows() == []

    # Legacy checkpoints may contain an unscoped hook-supplied blacklist.
    attempt.blacklist = {"scope": scope_identity(ctl.tree.nodes[attempt.parent_id]), "prefix": "UNATTESTED"}
    ctl.step(hooks)
    assert "UNATTESTED" not in hooks.context

@pytest.mark.parametrize("kind", ["absent", "wrong_file", "opaque", "mutated_response", "mutated_request"])
def test_checkpoint_archives_exchange_without_trusting_reference(kind, tmp_path):
    ctl, hooks = setup()
    ctl.step(hooks)
    path = tmp_path / "response.json"
    if kind == "wrong_file":
        path.write_text("unrelated")
    ref = "archive:opaque" if kind == "opaque" else str(path)
    hooks.propose = lambda _: ({"stop": True}, ref)
    attempt = ctl.step(hooks)
    assert not attempt.m4_evidence_delivered
    if kind == "mutated_response":
        attempt.raw_response = {"stop": False}
    if kind == "mutated_request":
        attempt.raw_request = {}
    directory = tmp_path / "checkpoint"
    ctl.save(directory)
    restored = Controller.load(directory)
    archived = restored.tree.attempts[-1]
    expected = kind not in {"mutated_response", "mutated_request"}
    assert attempt.m4_evidence_delivered == archived.m4_evidence_delivered == expected
    if expected:
        assert archived.raw_response == {"stop": True}
        assert archived.stages["M4_DELIVERY_RECEIPT"]["parsed"] == {"decision": "STOP"}


def test_fsync_failure_does_not_publish_delivery(tmp_path, monkeypatch):
    import os
    ctl, hooks = setup()
    ctl.step(hooks)
    ctl.save(tmp_path)
    attempt = ctl.step(hooks)
    def fail(_):
        raise OSError("fsync failed")
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", fail)
        with pytest.raises(OSError, match="fsync failed"):
            ctl.save(tmp_path)
    assert not attempt.m4_evidence_delivered
    assert len(Controller.load(tmp_path).tree.attempts) == 1
    ctl.save(tmp_path)
    assert attempt.m4_evidence_delivered


@pytest.mark.parametrize("defect", ["", "workload", "source", "proposal", "action",
                                     "baseline", "negative", "status", "identity",
                                     "failed_action", "native_results", "completed_prefix", "parent_id"])
def test_raw_binding_error_is_scoped_and_proven(defect):
    ctl, hooks = setup()
    receipt = dict(ok=False, outcome="illegal", status="illegal", reason="raw native rejection",
                   failed_action=1, native_results=[True, False], completed_prefix=[],
                   source=ctl.config.source, workload=ctl.tree.nodes["root"].workload_key,
                   proposal=OP, state={}, steps=[dict(step=1, action=OP, error="native rejected")],
                   calls=[dict(operation="legality", schedule="", legality=True),
                          dict(operation="legality", schedule="native(P)", legality=False)])
    if defect in {"workload", "source", "proposal", "status", "failed_action", "native_results", "completed_prefix", "parent_id"}:
        receipt[defect] = "different"
    elif defect == "action":
        receipt["steps"][0]["action"] = "different"
    elif defect == "baseline":
        receipt["calls"].pop(0)
    elif defect == "negative":
        receipt["calls"][-1]["legality"] = None
    elif defect == "identity":
        ctl.config = replace(ctl.config, compiler="UNKNOWN")
    hooks.bind = lambda parent, proposal: receipt
    attempt = ctl.step(hooks)
    assert attempt.stages["BIND"] == receipt
    assert bool(attempt.blacklist) == (not defect)
    assert ("M4_FRONTEND" in attempt.stages) == (not defect)
    assert bool(ctl.prefix_memory.to_rows()) == (not defect)
    assert all(ctl.ledger[k] == 0 for k in "SBVE")


def test_raw_rebind_whitespace_and_incomplete_prefix_namespace():
    ctl, hooks = setup()
    ctl.config = replace(ctl.config, source="", compiler="")
    hooks.schedule = ["C.Unroll(L0, 4)"]
    def bind(parent, proposal):
        return dict(ok=False, outcome="rebind_required", status="rebind_required",
                    reason="unbound", source="fixture-source", workload=parent.workload_key,
                    state={}, proposal="+".join(proposal), failed_action=1, completed_prefix=[],
                    steps=[dict(step=1, action=OP, before={}, error="ValueError: C/foo cannot bind L0 unambiguously")],
                    calls=[dict(operation="legality", schedule="", legality=True)], native_results=[True])
    hooks.bind = bind
    attempt = ctl.step(hooks)
    assert attempt.status == "BIND_FAILED"
    assert attempt.stages["M4_FRONTEND"]["event"]["requested"] == "L0"
    assert ctl.prefix_memory.to_rows() == []


@pytest.mark.parametrize("defect", ["", "indices", "prior_schedule", "stale_negative"])
def test_raw_multistep_failure_owns_negative_call(defect):
    ctl, hooks = setup()
    hooks.schedule = [OP, "C.Reverse(L0)"]
    def bind(parent, proposal):
        steps = [dict(step=1, action=OP, after={}, canonical_prefix="native(P)", native_call_indices=[1]),
                 dict(step=2, action=proposal[1], error="native rejected")]
        calls = [dict(operation="legality", schedule=text, legality=value) for text, value in
                 [("", True), ("native(P)", True), ("native(P,R)", False)]]
        if defect == "indices":
            steps[0]["native_call_indices"] = [-1]
        elif defect == "prior_schedule":
            steps[0]["canonical_prefix"] = "stale"
        elif defect == "stale_negative":
            calls[-1]["schedule"] = "native(P)"
        return dict(ok=False, outcome="illegal", status="illegal", reason="native rejected",
                    state={}, source=ctl.config.source, workload=parent.workload_key,
                    proposal="+".join(proposal), failed_action=2, completed_prefix=[OP],
                    steps=steps, calls=calls, native_results=[True, True, False])
    hooks.bind = bind
    attempt = ctl.step(hooks)
    assert ("M4_FRONTEND" in attempt.stages) == (not defect)
    assert bool(ctl.prefix_memory.to_rows()) == (not defect)
