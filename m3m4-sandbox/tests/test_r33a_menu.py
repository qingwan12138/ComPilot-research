import json
from copy import deepcopy
from pathlib import Path

import pytest

from phase2_g.state import State
from r3.cse import build_cse
from r33a.menu import History, build_menu, select_actions
from r33a.protocol import MenuProtocol, menu_request


@pytest.fixture
def gemm():
    path = Path(__file__).parent / "test_r3_1b_data/gemm.json"
    state = State.from_dict(json.loads(path.read_bytes())["state"])
    return state, build_cse(state, serial=0, program_id="gemm", workload_size="MEDIUM")


def test_only_pass_is_displayed_and_native_is_unprobed(gemm):
    state, cse = gemm
    menu = build_menu(state, cse, run_seed=501, request_ordinal=0)
    assert menu["actions"]
    for row in menu["actions"]:
        assert row["structural_status"] == "PASS"
        assert row["native_feasibility"] == "NOT_PROBED"
        assert row["target"]["native_node_id"] is not None
        nodes = {json.dumps(axis["native_node_id"]) for axis in cse["axes"]}
        assert all(json.dumps(node) in nodes for node in row["target"]["native_node_ids"])
        assert row["parameter_source"]
        assert not {"score", "rank", "recommendation"} & row.keys()
    for primitive in cse["primitives"]:
        for target in primitive["targets"]:
            target["current_interface"] = {"structural_status": "UNKNOWN", "native_legality": "NOT_PROBED"}
    assert build_menu(state, cse, run_seed=501, request_ordinal=0)["actions"] == []


@pytest.mark.parametrize("count", [20, 50, 100])
def test_bound_and_determinism_for_excess_pool(count):
    pool = [
        dict(family=("Tile", "Skew", "Parallelize")[i % 3], canonical_action=f"action-{i}",
             target=dict(native_node_ids=[i % 7]))
        for i in range(count)
    ]
    a = select_actions(pool, 104)
    assert len(a) == 12
    assert a == select_actions(list(reversed(pool)), 104)
    assert a != select_actions(pool, 105)
    assert len({r["family"] for r in a}) == 3


def test_no_fill_and_no_duplicate_slots():
    pool = [dict(family="Tile", canonical_action="a", target=dict(native_node_ids=[0]))]
    assert len(select_actions(pool, 104)) == 1


def test_history_scopes_native_rejection_and_preserves_uncertainty():
    history = History()
    bad = dict(status="CERTIFICATION_REJECTED", transition=dict(steps=[dict(
        compiler_receipt=dict(calls=[dict(operation="legality", legality=False)]))]))
    entry = history.observe("full-parent-a", "comp00.Reverse(L0)", bad)
    history.observe("full-parent-a", "comp00.Reverse(L0)", bad)
    assert entry["attempts"] == 2
    assert history.excluded("full-parent-a", "comp00.Reverse(L0)")
    assert not history.excluded("full-parent-b", "comp00.Reverse(L0)")
    history.observe("full-parent-b", "comp00.Reverse(L0)", dict(status="UNCONFIRMED"))
    assert not history.excluded("full-parent-b", "comp00.Reverse(L0)")
    infra = dict(status="EXECUTION_ERROR", transition=bad["transition"])
    history.observe("full-parent-b", "comp00.Skew(L0,L1)", infra)
    assert not history.excluded("full-parent-b", "comp00.Skew(L0,L1)")


def test_confirmed_degradation_keeps_measurement_reference():
    h = History()
    rec = dict(status="CONFIRMED", validation_status="VALID", measurement_status="CONFIRMED",
               speedup=0.8, measurement=dict(measurement_ref="receipt.json", paired_raw_sha256="a"*64))
    h.observe("parent", "a", rec, parent_speedup=1.0)
    assert h.excluded("parent", "a")
    assert h.records[("parent", "a")]["measurements"][0]["measurement_ref"] == "receipt.json"


def test_protocol_rejects_replays_unknown_ids_or_dsl(gemm):
    state, cse = gemm
    p = MenuProtocol(run_seed=501)
    old = p.issue(state, cse)
    menu = p.issue(state, cse)
    assert old["menu_id"] != menu["menu_id"]
    assert old["actions"] == menu["actions"]
    for text, ticket in (
        ('{"action_id":"A1"}', old["menu_id"]),
        ('{"action_id":"A999"}', menu["menu_id"]),
        ('{"action_id":"A1","deltas":["comp00.Reverse(L0)"]}', menu["menu_id"]),
        ('{"action_id":"A1","action_id":"A1"}', menu["menu_id"]),
        ('{"action_id":"S0"}', menu["menu_id"]),
    ):
        result = p.resolve(text, request_menu_id=ticket, state=state, full_cse=cse)
        assert result["status"] == "INVALID_ACTION_ID"
        if ticket == menu["menu_id"]:
            menu = p.issue(state, cse)
    resolved = p.resolve('{"action_id":"A1"}', request_menu_id=menu["menu_id"], state=state, full_cse=cse)
    assert resolved["response"]["control"] == "APPLY_DELTA"
    assert resolved["lineage"] == {"menu_id": menu["menu_id"], "action_id": "A1"}
    assert p.resolve('{"action_id":"A1"}', request_menu_id=menu["menu_id"], state=state,
                     full_cse=cse)["status"] == "INVALID_ACTION_ID"


def test_stop_and_empty_are_distinct_and_compact_request_is_untouched(gemm):
    state, cse = gemm
    p = MenuProtocol(run_seed=501)
    ticket = p.issue(state, cse)
    compact = {"state_id": "S0", "history": {"retained": []}}
    outgoing = menu_request(compact, ticket)
    assert compact == {key: outgoing[key] for key in compact}
    assert "action_menu" not in compact
    assert p.resolve('{"control":"STOP"}', request_menu_id=ticket["menu_id"], state=state,
                     full_cse=cse)["status"] == "MODEL_STOP"
    empty = deepcopy(cse)
    empty["primitives"] = []
    empty_ticket = p.issue(state, empty)
    assert p.resolve('{"control":"STOP"}', request_menu_id=empty_ticket["menu_id"], state=state,
                     full_cse=empty)["status"] == "MENU_EMPTY"
