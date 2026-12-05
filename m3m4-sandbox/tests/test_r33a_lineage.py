import json
from pathlib import Path

from phase2_g.state import State
from r3.cse import build_cse
from r3.pipeline import Foundations
from r33a.session import OfflineMenuArm


def load_gemm():
    raw = (Path(__file__).parent / "test_r3_1b_data/gemm.json").read_bytes()
    return State.from_dict(json.loads(raw)["state"])


def test_frozen_parameter_cohort_preserves_lineage_and_budget():
    root = load_gemm()
    events = []
    f = Foundations(root, http_limit=15, candidate_limit=30, event_sink=events.append)
    arm = OfflineMenuArm(f, "gemm", run_seed=501, sink=events.append)
    request, ticket = arm.prepare()
    assert request["action_menu"]["menu_id"] == ticket
    assert arm.protocol.current["menu_id"] == ticket
    chosen = next(item for item in arm.protocol.current["actions"] if item["family"] == "Tile")
    arm.reserve_http(ticket)

    normalized = []
    def certify(parent, response):
        assert parent is root
        normalized.append(response)
        # Offline archived shape of an explicit native negative, no native call.
        return dict(status="CERTIFICATION_REJECTED",
                    transition=dict(steps=[dict(compiler_receipt=dict(calls=[
                        dict(operation="legality", legality=False)]))]),
                    physical_cost=dict(g3_binder_calls=0, native_legality_calls=0))

    def unexpected(*args):
        raise AssertionError("negative certification cannot build or measure")

    selected = arm.apply('{"action_id":"'+chosen["action_id"]+'"}', request_menu_id=ticket,
                         certify=certify, build=unexpected, evaluate=unexpected, contract=unexpected)
    assert selected["status"] == "ACTION_SELECTED"
    assert 1 < len(normalized) <= 4
    assert f.budget.http == 1 and f.budget.candidates == len(normalized)
    assert all(f.budget.costs[k] == 0 for k in "BVE")
    assert f.manager.active_state == root.state_id
    lineage = {"menu_id": ticket, "action_id": chosen["action_id"]}
    indexed = [e for e in events if e.get("status") == "CANDIDATE_FINISHED"]
    assert len(indexed) == len(normalized)
    for event in indexed:
        assert event["lineage"] == lineage
        assert event["result"]["lineage"] == lineage
    assert len([e for e in events if e.get("status") == "NATIVE_REJECTED"]) == len(normalized)


def test_invalid_reply_does_not_charge_candidate_or_touch_frozen_processor():
    root = load_gemm()
    events = []
    f = Foundations(root, http_limit=15, candidate_limit=30, event_sink=events.append)
    arm = OfflineMenuArm(f, "gemm", run_seed=501, sink=events.append)
    _, ticket = arm.prepare()
    arm.reserve_http(ticket)
    def unexpected(*args):
        raise AssertionError("invalid response must not start an execution phase")
    result = arm.apply('{"action_id":"A0","control":"STOP"}', request_menu_id=ticket,
                       certify=unexpected, build=unexpected, evaluate=unexpected, contract=unexpected)
    assert result["status"] == "INVALID_ACTION_ID"
    assert (f.budget.http, f.budget.candidates) == (1, 0)
    assert [row["status"] for row in events if row["status"] == "INVALID_ACTION_ID"] == ["INVALID_ACTION_ID"]
