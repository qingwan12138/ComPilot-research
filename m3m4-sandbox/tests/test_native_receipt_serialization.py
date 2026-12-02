"""Regression from the 2026-12-02 c9i live native parallel certification."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from phase2_g.native_runner import BoundSchedules, CertifiedSchedule
from phase2_g.state import State
from phase2_g.transition import Engine, FrozenBinder


FIXTURE = Path(__file__).parent / "fixtures/stage1d-native-parallel.json"


def native_ids(value):
    """The frozen native tree emits tuple IDs; archived JSON emits lists."""
    if isinstance(value, list):
        return [native_ids(item) for item in value]
    if not isinstance(value, dict):
        return value
    result = {key: native_ids(item) for key, item in value.items()}
    for key in ("node_id", "parent"):
        if isinstance(result.get(key), list):
            result[key] = tuple(result[key])
    if "children" in result:
        result["children"] = [tuple(item) for item in result["children"]]
    return result


def setup_case(mutate=None):
    data = json.loads(FIXTURE.read_text())
    root = State.from_dict(data["root"])
    receipt = native_ids(data["certification"])
    if mutate:
        mutate(receipt)
    schedule = CertifiedSchedule(receipt["canonical"], receipt["calls"][-1]["legality_dsl"])
    original = (schedule, receipt["state"], receipt["steps"], receipt["calls"], [])
    module = SimpleNamespace(BindingError=ValueError, bind=lambda *args: original)
    adapter = BoundSchedules(module)
    binder = FrozenBinder(adapter, SimpleNamespace(), {}, root.program)
    action = root.candidate("comp00", "Parallelize", (0,))
    request = dict(state_id=root.state_id, state_version=root.version,
                   actions=[dict(affordance_id=action.action_id, axes=list(action.loop_ids), parameters=[])])
    return root, adapter, binder, request, original


def test_live_tuple_receipt_extends_json_owned_state_and_replays():
    root, adapter, binder, request, original = setup_case()
    before = deepcopy(original[1:])
    result = Engine(binder).apply(root, request)
    assert result.status == "CERTIFIED", result.receipt.get("reason")
    assert result.state.prefix == ("comp00.Parallelize(L0)",)
    assert State.from_dict(result.state.to_dict()) == result.state
    assert adapter.compiler_input(result.state) is original[0]
    assert original[1:] == before


@pytest.mark.parametrize("mutate", [
    lambda r: r["steps"][0]["before"]["comp00"]["C_init"]["levels"][0].update(upper=201),
    lambda r: r["calls"][-1].update(legality=False),
    lambda r: r["steps"][0]["coordinate_proofs"]["C_out"].update(verified=False),
])
def test_serialization_does_not_accept_changed_or_rejected_native_proof(mutate):
    root, _, binder, request, _ = setup_case(mutate)
    result = Engine(binder).apply(root, request)
    assert result.status != "CERTIFIED"
    assert result.state == root
    assert result.receipt["rolled_back"]
