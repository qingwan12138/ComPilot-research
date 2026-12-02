"""Transaction integration against recorded frozen V-G before/after trees."""
import copy
from pathlib import Path

import pytest

from phase2_stage1a.evidence import extracted_runs
from phase2_g.state import State
from phase2_g.transition import Engine, FrozenBinder


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    import json
    archive = Path(__file__).resolve().parents[1] / "phase1-45-20261202/phase1-45runs-evidence.tar"
    with extracted_runs(archive, tmp_path_factory.mktemp("batch"), {"3mm-MEDIUM-s11-D", "gemm-MEDIUM-s11-A"}) as (runs, _):
        triple = json.loads((runs / "3mm-MEDIUM-s11-D/p015/vg.json").read_bytes())
        shared = json.loads((runs / "gemm-MEDIUM-s11-A/p002/planner.json").read_bytes())
        return triple, {"steps": shared["bindings"], "calls": shared["prefix_calls"]}


def prefix(record, count):
    steps = copy.deepcopy(record["steps"][:count])
    last = steps[-1]["native_call_indices"][-1] if steps else 0
    return {"status": "CERTIFIED", "steps": steps, "calls": copy.deepcopy(record["calls"][:last+1]),
            "canonical": steps[-1]["canonical_prefix"] if steps else ""}


def base(record, count):
    receipt = prefix(record, count)
    tree = receipt["steps"][-1]["after"] if count else record["steps"][0]["before"]
    return State.issued("offline-test-contract", count, tree, receipt,
                        prefix=tuple(s["action"] for s in receipt["steps"]),
                        base_state_id="previous" if count else None)


def submit(state, actions):
    return {"state_id": state.state_id, "state_version": state.version,
            "actions": [{"affordance_id": action.action_id, "axes": list(action.loop_ids), "parameters": []}
                        for action in actions]}


def parallel(state, comp):
    return next(a for a in state.enumerate_actions() if a.op == "Parallelize" and a.comp == comp and tuple(a.levels) == (0,))


def test_real_three_stage_parallel_batch(data):
    record = data[0]
    original = base(record, 3)
    before = original.to_dict()
    actions = [parallel(original, c) for c in ("comp00","comp02","comp04")]
    seen = []
    def certify(current, dsl):
        seen.append(dsl)
        return prefix(record, len(current.prefix)+1)
    outcome = Engine(certify).apply(original, submit(original, actions))
    assert outcome.status == "CERTIFIED", outcome.receipt
    assert tuple(outcome.state.prefix) == tuple(s["action"] for s in record["steps"])
    assert outcome.state.tree == record["steps"][-1]["after"]
    assert outcome.state.version == original.version+1
    assert outcome.state.base_state_id == original.state_id
    assert seen == [s["action"] for s in record["steps"][-3:]]
    assert outcome.actions_attempted == 3
    assert original.to_dict() == before
    assert len(outcome.receipt["steps"]) == 3


def test_shared_native_owner_is_not_an_independent_batch(data):
    original = base(data[1], 0)
    a, b = [parallel(original, c) for c in ("comp00","comp01")]
    assert a.comp != b.comp and set(a.affected) == set(b.affected)
    result = Engine(lambda *_: pytest.fail("conflicting batch reached native")).apply(original, submit(original,[a,b]))
    assert result.status == "BATCH_NOT_INDEPENDENT" and result.state is original
    assert result.actions_attempted == 0


@pytest.mark.parametrize("fault", ["negative", "scope", "wrong_before", "unproved", "wrong_dsl"])
def test_second_action_rolls_back_original_state(data, fault):
    record = data[0]
    original = base(record, 3)
    actions = [parallel(original,c) for c in ("comp00","comp02","comp04")]
    def certify(current, dsl):
        receipt = prefix(record, len(current.prefix)+1)
        if len(current.prefix) == 4:
            s = receipt["steps"][-1]
            if fault == "negative":
                receipt["calls"][-1]["legality"] = False
            elif fault == "wrong_before":
                s["before"] = {}
            elif fault == "scope":
                s["affected_computations"] = ["AB_init"]
            elif fault == "unproved":
                s["coordinate_proofs"]["CD"]["verified"] = False
            else:
                s["action"] = "comp00.Reverse(L0)"
        return receipt
    before = original.to_dict()
    result = Engine(certify).apply(original, submit(original, actions))
    assert result.status != "CERTIFIED"
    assert result.state is original and result.state.to_dict() == before
    assert result.actions_attempted == 2
    assert len(result.receipt["steps"]) == 2
    assert result.receipt["rolled_back"] is True


@pytest.mark.parametrize("mutate", ["id","version","version_bool","role","affordance","params","four","mix","repeated","extra","raw"])
def test_strict_transaction_wire(data, mutate):
    s = base(data[0], 3)
    a = parallel(s, "comp00")
    req = submit(s, [a])
    if mutate == "id": req["state_id"] = "unknown"
    elif mutate == "version": req["state_version"] -= 1
    elif mutate == "version_bool": req["state_version"] = True
    elif mutate == "role": req["actions"][0]["axes"] = ["wrong-version-role"]
    elif mutate == "affordance": req["actions"][0]["affordance_id"] = "A-forged"
    elif mutate == "params": req["actions"][0]["parameters"] = [True]
    elif mutate == "four": req["actions"] *= 4
    elif mutate == "mix":
        other = next(a for a in s.enumerate_actions() if a.op == "Reverse")
        req["actions"] += submit(s, [other])["actions"]
    elif mutate == "repeated": req["actions"] *= 2
    elif mutate == "raw": req["actions"][0]["dsl"] = "comp00.Reverse(L0)"
    else: req["compiler_receipt"] = {}
    result = Engine(lambda *_: pytest.fail("bad request reached certification")).apply(s, req)
    assert result.status != "CERTIFIED" and result.actions_attempted == 0 and result.state is s

@pytest.mark.parametrize("mode,count", [("A+G", 4), ("D+G", 1)])
def test_real_controller_from_root_with_compiler_owned_menu(data, tmp_path, mode, count):
    from dataclasses import replace
    import hashlib
    from m3_search.controller import Config
    from m3_search.state import SearchNode
    from phase2_g.controller import GroundedController
    from phase2_stage1a.cache import Build, Scope
    from m3_search.keys import ArtifactCacheKey
    from test_m3_0 import contract

    record = data[0]
    original = base(record, 0)
    fixture_key = contract()
    scope = Scope("grounded-test",11,fixture_key.workload,"fixture-machine",fixture_key.execution_contract_fingerprint)
    root = SearchNode("root",None,0,fixture_key.workload,[],[],{},{},{},"root-family")
    ctl = GroundedController(mode, root, original, scope, Config(run_id=scope.run,seed=11), tmp_path/"ctl")
    def certify(state, dsl):
        next_idx = len(state.prefix)
        assert record["steps"][next_idx]["action"] == dsl
        return prefix(record, next_idx+1)
    def build(state):
        blob = "\n".join(state.prefix).encode()
        sha = hashlib.sha256(blob).hexdigest()
        path = tmp_path / sha
        path.write_bytes(blob)
        return Build(path, replace(fixture_key, artifact=ArtifactCacheKey(sha)))
    engine = Engine(certify)
    for i in range(count):
        req = ctl.request()
        from scripts.verify_phase2_stage1bc import archived_wire_delta
        steps = record["steps"][i:i+1] if i < 3 else record["steps"][3:]
        deltas = [archived_wire_delta(req, step) for step in steps]
        chosen = dict(base_state_id=req["state_id"], state_version=req["state_version"], deltas=deltas)
        result = ctl.step(dict(control="APPLY_DELTA", **chosen), engine=engine, build=build,
                          verify=lambda obj: {"validation_status":"VALID","validation_ref":"test/verified"},
                          measure=lambda obj,v: {"measurement_status":"CONFIRMED","noise_flagged":False,
                              "measurement_ref":"test/times","paired_blocks":[[4,3]]*3},
                          http=1,input_tokens=10,output_tokens=3)
        assert result["status"] == "CONFIRMED", (result["status"],result.get("error"),result.get("transition",{}).get("reason"))
        restored = GroundedController.resume(ctl.directory)
        assert restored.request() == ctl.request()
        assert restored.tree == ctl.tree and restored.ledger == ctl.ledger
        assert restored.next_state_serial == i + 2
        assert restored.serial_states == {str(serial): identity for identity, serial in restored.state_serials.items()}
        # The three-action batch commits only its final state; temporary per-action
        # State.issued identities remain in the receipt, never the wire allocator.
        if len(steps) > 1:
            assert len(restored.state_serials) == count + 1
            assert all(step["input_state_id"] not in restored.state_serials
                       for step in result["transition"]["steps"][1:])
    assert ctl.ledger["independent_schedule_attempt"] == count
    assert ctl.ledger["atomic_action_attempt"] == (6 if mode=="A+G" else 1)
    assert ctl.ledger["certified_transition"] == count

def test_prior_affordance_and_explicit_axes_cannot_be_spliced_into_new_envelope(data):
    record = data[0]
    original, later = base(record, 3), base(record, 4)
    old, new = parallel(original, "comp02"), parallel(later, "comp02")
    engine = Engine(lambda *_: pytest.fail("stale selection reached native"))
    request = submit(later, [new])
    request["actions"][0]["affordance_id"] = old.action_id
    assert engine.apply(later, request).state is later
    request = submit(later, [new])
    request["actions"][0]["axes"] = list(old.loop_ids)
    rejected = engine.apply(later, request)
    assert rejected.status == "STALE_ROLE" and rejected.actions_attempted == 0


def test_batch_revalidates_unchosen_roles_before_second_call(data):
    record = data[0]
    original = base(record, 3)
    actions = [parallel(original,c) for c in ("comp00","comp02","comp04")]
    def changed_role(current, dsl):
        assert current is original
        receipt = prefix(record, 4)
        leaf = receipt["steps"][-1]["after"]["comp02"]["CD_init"]
        leaf["levels"][0]["role"] = "different-compiler-role"
        return receipt
    result = Engine(changed_role).apply(original, submit(original, actions))
    assert result.actions_attempted == 1 and result.state is original
    assert result.receipt["rolled_back"] and result.status != "CERTIFIED"


def test_frozen_binder_adapter_consumes_full_schedule_and_keeps_failure(data):
    from types import SimpleNamespace
    record = data[0]
    current = base(record, 3)
    dsl = record["steps"][3]["action"]
    receipt = prefix(record, 4)
    class Error(Exception):
        outcome, state = "illegal", current.tree
        steps, calls = record["steps"][:4], record["calls"][:5]
    def bind(program, ids, proposal):
        assert program == "program" and ids == ["ids"]
        assert tuple(a.render() for a in proposal.actions) == (*current.prefix, dsl)
        return receipt["canonical"], receipt["steps"][-1]["after"], receipt["steps"], receipt["calls"], []
    module = SimpleNamespace(bind=bind, BindingError=Error)
    native = FrozenBinder(module, "program", ["ids"], current.program)
    result = native(current, dsl)
    assert result["status"] == "CERTIFIED" and result["steps"] == receipt["steps"]
    def illegal(*args):
        raise Error("native dependence rejected")
    module.bind = illegal
    assert native(current, dsl) == dict(status="illegal", reason="native dependence rejected", state=current.tree,
                                        steps=Error.steps, calls=Error.calls)


def test_root_is_issued_from_full_empty_schedule_binder_output(data):
    from types import SimpleNamespace
    record = data[0]
    tree = record["steps"][0]["before"]
    def bind(program, ids, proposal):
        assert proposal.actions == () and program == "native" and ids == ["ids"]
        return "", tree, [], record["calls"][:1], []
    native = FrozenBinder(SimpleNamespace(bind=bind), "native", ["ids"], "run-contract")
    root = native.root()
    assert root.version == 0 and root.base_state_id is None and root.prefix == ()
    assert root.tree == tree and root.receipt["calls"] == record["calls"][:1]


@pytest.mark.parametrize("fault", ["foreign_receiver", "bad_factor", "too_large", "extra_axis",
                                   "four", "duplicate", "mixed", "extra_key", "version_bool"])
def test_bad_external_delta_rejects_before_native(data, fault):
    state = base(data[0], 3)
    axis = state.role_handle("comp00", "AB_init", 0)
    parallel = f"comp00.Parallelize({axis})"
    submission = dict(base_state_id=state.state_id, state_version=state.version, deltas=[parallel])
    if fault == "foreign_receiver":
        submission["deltas"] = [f"comp02.Parallelize({axis})"]
    elif fault in {"bad_factor", "too_large"}:
        factor = "true" if fault == "bad_factor" else "2147483648"
        submission["deltas"] = [f"comp00.Unroll({axis},{factor})"]
    elif fault == "extra_axis":
        submission["deltas"] = [f"comp00.Parallelize({axis},{axis})"]
    elif fault in {"four", "duplicate"}:
        submission["deltas"] *= 4 if fault == "four" else 2
    elif fault == "mixed":
        submission["deltas"].append(f"comp00.Reverse({axis})")
    elif fault == "extra_key":
        submission["actions"] = []
    else:
        submission["state_version"] = True
    result = Engine(lambda *_: pytest.fail("invalid delta reached VG")).apply(state, submission)
    assert result.status != "CERTIFIED" and result.state is state and result.actions_attempted == 0
