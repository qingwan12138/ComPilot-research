"""Offline numbering durability and physical certification accounting."""
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import pytest

from m3_search.state import checkpoint, recover
from phase2_g.controller import GroundedController
from phase2_g.transition import Engine, FrozenBinder
from phase2_stage1a.lexical import protocol
from test_stage1bc_controller import driver, FixtureState, Engine as FixtureEngine
from test_stage1bc_transition import data, base, parallel, prefix, submit


PHYSICAL = ("g3_binder_calls", "native_legality_calls", "native_prefix_replay_steps", "state_cert_seconds")


def test_explicit_allocator_restores_continuously_and_migrates_legacy(driver):
    make, run, _ = driver
    ctl = make("A+G")
    run(ctl, "APPLY_DELTA")
    snap = recover(ctl.directory)
    assert snap["state_serials"] == {"s0": 0, "s1": 1}
    assert snap["serial_states"] == {"0": "s0", "1": "s1"}
    assert snap["next_state_serial"] == 2
    resumed = GroundedController.resume(ctl.directory, state_loader=FixtureState.from_dict)
    run(resumed, "APPLY_DELTA")
    assert resumed.request()["state_id"] == "S2"
    resumed.step({"control": "RESET_ROOT"}, engine=None, build=None, verify=None, measure=None)
    assert resumed.request()["state_id"] == "S0"
    old = recover(resumed.directory)
    for key in ("state_serials", "serial_states", "next_state_serial"):
        old.pop(key)
    old["version"] = 1
    checkpoint(resumed.directory, old)
    migrated = GroundedController.resume(resumed.directory, state_loader=FixtureState.from_dict)
    assert migrated._state_numbers() == {"s0": 0, "s1": 1, "s2": 2}
    assert migrated.next_state_serial == 3


@pytest.mark.parametrize("corrupt", ["reverse", "duplicate", "next", "missing", "extra"])
def test_resume_rejects_allocator_inconsistency(driver, corrupt):
    make, run, _ = driver
    ctl = make("A+G")
    run(ctl, "APPLY_DELTA")
    snap = recover(ctl.directory)
    assert "state_serials" in snap
    if corrupt == "reverse":
        snap["serial_states"]["1"] = "s0"
    elif corrupt == "duplicate":
        snap["state_serials"]["s1"] = 0
    elif corrupt == "next":
        snap["next_state_serial"] = 1
    elif corrupt == "missing":
        snap.pop("serial_states")
    else:
        snap["state_serials"]["temporary"] = 2
        snap["serial_states"]["2"] = "temporary"
        snap["next_state_serial"] = 3
    checkpoint(ctl.directory, snap)
    with pytest.raises(ValueError, match="state.*(number|serial|allocator|mapping)"):
        GroundedController.resume(ctl.directory, state_loader=FixtureState.from_dict)


def test_failed_batch_never_allocates_temporary_state(driver):
    make, _, _ = driver
    ctl = make("A+G")
    class Rollback(FixtureEngine):
        def apply(self, state, submission):
            return SimpleNamespace(status="TRANSITION_REJECTED", state=state, actions_attempted=2,
                receipt={"rolled_back": True, "steps": [{"input_state_id": "temporary"}, {}]})
    before = deepcopy(recover(ctl.directory))
    request = ctl.request()
    ctl.step(dict(control="APPLY_DELTA", base_state_id="S0", state_version=0,
                  deltas=[f"comp00.Parallelize({request['SCOPE_GROUPS'][0]['roles'][0]})"] * 3),
             engine=Rollback(), build=None, verify=None, measure=None)
    after = recover(ctl.directory)
    assert "state_serials" in after
    for key in ("state_serials", "serial_states", "next_state_serial"):
        assert after[key] == before[key]


class BindingFailure(Exception):
    def __init__(self, steps, calls):
        self.outcome, self.state, self.steps, self.calls = "illegal", {}, steps, calls


def test_binder_counts_root_success_failed_replay_and_elapsed_boundary(data):
    record = data[0]
    responses = [([], [{"operation": "legality"}]),
                 ([{}, {}], [{"operation": "legality"}, {"operation": "skewing_solver"},
                              {"operation": "materialized_parallel_legality"}])]
    def bind(program, ids, proposal):
        steps, calls = responses.pop(0)
        if steps:
            raise BindingFailure(steps, calls)
        return "", base(record, 0).tree, steps, calls, []
    ticks = iter([1.0, 1.25, 2.0, 2.75])
    binder = FrozenBinder(SimpleNamespace(bind=bind, BindingError=BindingFailure), None, {}, "p", clock=lambda: next(ticks))
    binder.bind(protocol.Proposal(None, (), "root"))
    with pytest.raises(BindingFailure):
        binder.bind(protocol.parse_reply("comp00.Reverse(L0)+comp00.Reverse(L1)+comp00.Reverse(L2)"))
    assert binder.cost_snapshot() == dict(g3_binder_calls=0, native_legality_calls=4,
                                         native_prefix_replay_steps=2, state_cert_seconds=1.0)


def test_failure_before_first_prefix_step_counts_only_recorded_native_call():
    def bind(*_):
        raise BindingFailure([], [{"operation": "legality", "exception": "root failed"}])
    binder = FrozenBinder(SimpleNamespace(bind=bind, BindingError=BindingFailure), None, {}, "p")
    with pytest.raises(BindingFailure):
        binder.bind(protocol.parse_reply("comp00.Reverse(L0)+comp00.Reverse(L1)"))
    costs = binder.cost_snapshot()
    assert costs["native_legality_calls"] == 1
    assert costs["native_prefix_replay_steps"] == costs["g3_binder_calls"] == 0


@pytest.mark.parametrize("failed", [False, True])
def test_engine_accounts_each_full_replay_in_batch_including_rollback(data, failed):
    record = data[0]
    original = base(record, 3)
    receipts = []
    def bind(program, ids, proposal):
        receipt = prefix(record, len(proposal.actions))
        receipts.append(receipt)
        if failed and len(receipts) == 2:
            raise BindingFailure(receipt["steps"], receipt["calls"])
        return receipt["canonical"], receipt["steps"][-1]["after"], receipt["steps"], receipt["calls"], []
    binder = FrozenBinder(SimpleNamespace(bind=bind, BindingError=BindingFailure), None, {}, original.program)
    engine = Engine(binder)
    outcome = engine.apply(original, submit(original, [parallel(original, c) for c in ("comp00", "comp02", "comp04")]))
    assert outcome.status == ("CERTIFICATION_REJECTED" if failed else "CERTIFIED")
    assert hasattr(engine, "cost_snapshot"), "Engine must expose physical counters independently of action slots"
    costs = engine.cost_snapshot()
    assert costs["g3_binder_calls"] == (2 if failed else 3)
    assert costs["native_legality_calls"] == sum(len(r["calls"]) for r in receipts)
    assert costs["native_prefix_replay_steps"] == (9 if failed else 15)
    assert costs["state_cert_seconds"] >= 0
    assert outcome.receipt["physical_cost"] == costs


def test_controller_records_physical_deltas_and_cache_hit_zero(driver):
    make, _, fixture = driver
    ctl = make("A+G")
    class MeteredEngine(FixtureEngine):
        def __init__(self):
            self.totals = dict(zip(PHYSICAL, (10, 30, 50, 3.0)))
        def cost_snapshot(self):
            return dict(self.totals)
        def apply(self, state, submission):
            for key, amount in zip(PHYSICAL, (1, 7, 4, 0.5)):
                self.totals[key] += amount
            return super().apply(state, submission)
    engine = MeteredEngine()
    def run():
        req = ctl.request()
        return ctl.step(dict(control="APPLY_DELTA", base_state_id=req["state_id"], state_version=req["state_version"],
                             deltas=[f"comp00.Parallelize({req['SCOPE_GROUPS'][0]['roles'][0]})"]),
            engine=engine, build=lambda _: fixture.art, verify=lambda _: fixture.valid,
            measure=lambda *_: fixture.confirmed,
            bind_node=lambda parent, state: replace(parent, active_schedule=list(state.prefix),
                raw_schedule=list(state.prefix), skeleton_key="family"))
    first = run()
    assert {key: first["ledger_delta"].get(key) for key in PHYSICAL} == dict(zip(PHYSICAL, (1, 7, 4, 0.5)))
    ctl.step({"control": "RESET_ROOT"}, engine=engine, build=None, verify=None, measure=None)
    second = run()
    assert second["certificate_source"] == first["round_id"]
    assert all(second["ledger_delta"][key] == 0 for key in PHYSICAL)
    restored = GroundedController.resume(ctl.directory, state_loader=FixtureState.from_dict)
    assert restored.ledger == ctl.ledger


def test_controller_preserves_physical_cost_when_certifier_raises(driver):
    make, _, _ = driver
    ctl = make("A+G")
    class RaisingEngine(FixtureEngine):
        calls = 0
        def cost_snapshot(self):
            return dict(zip(PHYSICAL, (self.calls, 2 * self.calls, self.calls, 0.25 * self.calls)))
        def apply(self, *args):
            self.calls += 1
            raise OSError("native worker failed after a recorded call")
    req = ctl.request()
    row = ctl.step(dict(control="APPLY_DELTA", base_state_id="S0", state_version=0,
                        deltas=[f"comp00.Parallelize({req['SCOPE_GROUPS'][0]['roles'][0]})"]),
                   engine=RaisingEngine(), build=None, verify=None, measure=None)
    assert row["status"] == "HOOK_ERROR"
    assert {key: row["ledger_delta"][key] for key in PHYSICAL} == dict(zip(PHYSICAL, (1, 2, 1, 0.25)))
    assert ctl.state_serials == {"s0": 0}
    assert ctl.next_state_serial == 1
