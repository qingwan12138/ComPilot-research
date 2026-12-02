import json
import pytest
from phase2_g.state import State


NATIVE = {"operation": "legality", "legality": True, "isl_ast": "synthetic tree", "schedule": ""}


def issued(version=0):
    names = ["a", "b"]
    trees = {}
    for cid, comp, rank in [("comp00", "a", 3), ("comp01", "b", 2)]:
        nodes = [dict(level=i, role="ijk"[i], node_id=["a", i],
                      members=names if i < 2 else ["a"], lower=0, upper=32)
                 for i in range(rank)]
        trees[cid] = {comp: dict(levels=nodes, uncertainty=None)}
    return State.issued("example:source-hash", version, trees, NATIVE)


def test_menu_and_state_integrity():
    state = issued()
    menu = state.enumerate_actions()
    assert any(a.op == "Tile3D" and a.affected == ("a", "b") and
               a.render((2, 4, 8)) == "comp00.Tile3D(L0,L1,L2,2,4,8)" for a in menu)
    assert any(a.op == "Interchange" and a.levels == (0, 1) for a in menu)
    assert all(a.levels in ((0,), (1,)) for a in menu if a.op == "Parallelize")
    assert all(len(a.affected) == 2 for a in menu if a.op == "Parallelize")
    assert all(a.comp != a.other for a in menu if a.op == "Fuse")
    assert state.lookup(menu[0].action_id) == menu[0]
    assert State.from_dict(json.loads(json.dumps(state.to_dict()))) == state
    restored = state.tree
    restored.clear()
    assert state.tree
    obj = state.to_dict()
    obj["tree"] = {}
    with pytest.raises(ValueError):
        State.from_dict(obj)
    assert issued(1).enumerate_actions()[0].loop_ids != menu[0].loop_ids


def test_parallel_rejection_reports_actual_and_supported_levels_without_native_call():
    from phase2_g.transition import Engine
    state = issued()
    role = state.role_handle("comp00", "a", 2)
    result = Engine(lambda *args: pytest.fail("unsupported axis must not reach native binder")).apply(
        state, dict(base_state_id=state.state_id, state_version=state.version,
                    deltas=[f"comp00.Parallelize({role})"]))
    assert result.status == "STRUCTURE_CONFLICT"
    assert "L2" in result.receipt["reason"] and "L0 or L1" in result.receipt["reason"]
    assert result.state == state and result.actions_attempted == 0


def test_unknown_is_reachable_and_nonadjacent_order_is_preserved():
    tree = issued().tree
    tree.pop("comp01")
    for node in tree["comp00"]["a"]["levels"]:
        node["members"] = ["a"]
    state = State.issued("p", 0, tree, NATIVE)
    assert any(a.op == "Interchange" and a.levels == (0, 2) for a in state.enumerate_actions())
    tree["comp00"]["a"]["uncertainty"] = "partition of loop members unresolved"
    state = State.issued("p", 0, tree, NATIVE)
    assert any("UNKNOWN" in a.flags for a in state.enumerate_actions())



def test_wire_contract_and_parameter_slots():
    s = issued()
    offer = next(a for a in s.menu() if a["operation"] == "Tile3D")
    assert offer["state_id"] == s.state_id and offer["state_version"] == s.version
    assert len(offer["parameter_slots"]) == 3
    mapping = s.contract()["role_mapping"][offer["receiver"]]["a"]
    assert [n["role_id"] for n in mapping] == offer["axes"]
    assert mapping[0]["affected_computations"] == ["a", "b"]
    assert mapping[-1]["ancestor_role_ids"] == offer["axes"][:-1]
    assert set(offer["qualifications"]) == {"SCOPE_COMPATIBLE", "STRUCTURALLY_ELIGIBLE", "REQUIRES_NATIVE_CHECK"}


def test_frozen_scope_rejects_tampered_member_claim_and_distinct_inner_scope():
    tree = issued().tree
    tree["comp00"]["a"]["levels"][0]["members"] = ["a"]
    s = State.issued("p", 0, tree, NATIVE)
    assert not any(a.comp == "comp00" and a.op == "Parallelize" and a.levels == (0,)
                   for a in s.enumerate_actions())
    assert not any(a.comp == "comp00" and a.op == "Interchange" and a.levels == (0, 2)
                   for a in issued().enumerate_actions())



@pytest.mark.parametrize("invalid", [{"source": "user text"}, {"legality": False},
                                    {"legality": True, "isl_ast": "", "schedule": ""}])
def test_issuance_needs_compiler_evidence(invalid):
    with pytest.raises(ValueError):
        State.issued("trusted-program", 0, issued().tree, invalid)


def test_native_vg_accepted_cases_round_trip():
    from pathlib import Path
    from phase2_stage1a.lexical import protocol
    from phase2_g.transition import resolve_delta
    from scripts.verify_phase2_stage1bc import archived_delta
    cases = json.loads((Path(__file__).resolve().parents[2] / "P0.6-final/vg/native-test-raw.json").read_bytes())
    seen = set()
    for case in cases:
        if case["outcome"] != "accepted":
            continue
        for i, step in enumerate(case["steps"]):
            receipt = case["calls"][case["steps"][i - 1]["native_call_indices"][-1] if i else 0]
            state = State.issued(case["kernel"], i, step["before"], receipt)
            cmd = protocol.commands(step["action"])[0]
            types = protocol.OPS[cmd.op.lower()][1]
            refs = [arg for arg, typ in zip(cmd.args, types) if typ == "L"]
            other = cmd.args[0] if cmd.op == "Fuse" else None
            choice = state.resolve(cmd.op, cmd.comp, refs, other=other)
            assert set(choice.affected) == set(step["affected_computations"])
            assert choice.roles == tuple(b["role"] for b in step["bindings"])
            external, factors = resolve_delta(state, archived_delta(state, step))
            assert external == choice and external.render(factors) == choice.render(factors)
            seen.add(cmd.op)
    assert seen == {"Interchange", "Parallelize", "Reverse", "Skew", "Fuse", "Tile2D", "Tile3D", "Unroll"}


def test_unknown_never_overrides_proven_scope_conflict():
    tree = issued().tree
    tree["comp00"]["a"]["uncertainty"] = "role unresolved"
    s = State.issued("p", 0, tree, NATIVE)
    assert not any(a.comp == "comp00" and a.op == "Interchange" and a.levels == (0, 2)
                   for a in s.enumerate_actions())



def test_factorized_scope_groups_roundtrip_and_size_3mm(tmp_path):
    from pathlib import Path
    from phase2_stage1a.evidence import extracted_runs
    sandbox = Path(__file__).resolve().parents[1]
    archive = sandbox / "phase1-45-20261202/phase1-45runs-evidence.tar"
    run = "3mm-MEDIUM-s11-D"
    with extracted_runs(archive, tmp_path, {run}) as (runs, _):
        trace = json.loads((runs / run / "p015/vg.json").read_bytes())
    last_handles = []
    for i in (0, 3):
        step = trace["steps"][i]
        call = trace["calls"][trace["steps"][i-1]["native_call_indices"][-1] if i else 0]
        state = State.issued(run, i, step["before"], call, prefix=[s["action"] for s in trace["steps"][:i]])
        prompt = state.prompt_contract(i)
        roles = [r for g in prompt["SCOPE_GROUPS"] for r in g["roles"]]
        assert prompt["state_version"] == i and "menu" not in prompt
        handles = [r["id"] for r in roles]
        assert len(set(handles)) == len(roles) and not set(handles).intersection(last_handles)
        last_handles = handles
        for group in prompt["SCOPE_GROUPS"]:
            for row in group["roles"]:
                spec = state.tree[row["receiver"]][row["computation"]]["levels"][row["level"]]
                assert group["members"] == sorted(spec["members"])
                assert row["bounds"] == [spec.get("lower"), spec.get("upper")]
                assert row["role"] == spec["role"]
        assert state.prompt_contract(i) == prompt
        size = lambda v: len(json.dumps(v, separators=(",", ":")).encode())
        original = size({"contract": state.contract(), "menu": state.menu()})
        condensed = size(prompt)
        assert condensed < original // 5
        print(f"3mm prefix={i} roles={len(last_handles)} expanded={original} compact={condensed}")
        audit = state.certified_contract()
        assert audit["compiler_receipt"] == call and audit["computation_tree"] == state.tree
        assert audit["role_mapping"] == state.role_mapping()
        assert len(audit["scope_ownership"]) == len(audit["iterator_lineage"]) == len(roles)



def test_reference_constraints_and_unresolved_history():
    tree = issued().tree
    for block in tree.values():
        for spec in block.values():
            for n in spec["levels"]:
                n["members"] = ["a"]
    del tree["comp01"]
    s = State.issued("p", 0, tree, NATIVE)
    assert all(a.levels[1] == a.levels[0] + 1 for a in s.enumerate_actions() if a.op == "Skew")
    assert "UNKNOWN" in s.resolve("Interchange", "comp00", ("L0", "L2")).flags
    choice = s.resolve("Unroll", "comp00", ("L1",))
    with pytest.raises(ValueError):
        choice.render((1,))
    assert choice.to_dict()["parameter_slots"][0]["minimum"] == 2
    assert choice.render((2,)) == "comp00.Unroll(L1,2)"
    for previous, op, axes in [("comp00.Unroll(L2,2)", "Reverse", ("L0",)),
                               ("comp00.Parallelize(L1)", "Tile2D", ("L0", "L1")),
                               ("comp00.Parallelize(L1)", "Interchange", ("L0", "L1"))]:
        state = State.issued("p", 1, tree, NATIVE, prefix=(previous,))
        assert "UNKNOWN" in state.resolve(op, "comp00", axes).flags

def test_factorized_prompt_and_scoped_lookup_do_not_enumerate(monkeypatch):
    from phase2_g.transition import Engine, native_submission, Rejection
    state = issued()
    monkeypatch.setattr(State, "enumerate_actions", lambda self: pytest.fail("flat action enumeration"))
    contract = state.prompt_contract(0)
    groups = contract["SCOPE_GROUPS"]
    assert {tuple(g["members"]) for g in groups} == {("a",), ("a", "b")}
    roles = [r for g in groups for r in g["roles"] if r["receiver"] == "comp00"]
    roles.sort(key=lambda r: r["level"])
    r0, _, r2 = [r["id"] for r in roles]
    engine = Engine(lambda *args: pytest.fail("unexpected native call"))
    def request(s, dsl):
        return native_submission(s, s.version, dict(base_state_id=f"S{s.version}", state_version=s.version, deltas=[dsl]))
    def outcome(s, dsl):
        try:
            return engine.apply(s, request(s, dsl)).status
        except Rejection as exc:
            return exc.status
    assert engine.preview(state, request(state, f"comp00.Reverse({r0})")) == ("comp00.Reverse(L0)",)
    assert outcome(issued(1), f"comp00.Reverse({r0})") == "STALE_ROLE"
    assert outcome(state, f"comp01.Reverse({r0})") == "STALE_ROLE"
    assert outcome(state, f"comp00.Interchange({r0},{r2})") == "SCOPE_CONFLICT"
    assert outcome(state, "comp00.Reverse(L0)") == "INVALID_SUBMISSION"


def test_roles_from_sibling_branch_fail_with_current_envelope():
    from phase2_g.transition import Engine
    root = issued()
    left, right = [State.issued(root.program, 1, root.tree, NATIVE, base_state_id=parent)
                   for parent in ("left", "right")]
    old = left.role_handle("comp00", "a", 0)
    result = Engine(lambda *_: pytest.fail("cross-branch role reached VG")).apply(right, {
        "base_state_id": right.state_id, "state_version": 1, "deltas": [f"comp00.Reverse({old})"]})
    assert result.status == "STALE_ROLE" and result.actions_attempted == 0


def test_visible_shared_role_aliases_resolve_in_a_multi_computation_receiver():
    from phase2_g.transition import resolve_delta
    tree = issued().tree
    tree["comp00"].update(tree.pop("comp01"))
    state = State.issued("shared block", 0, tree, NATIVE)
    for name in ("a", "b"):
        handle = state.role_handle("comp00", name, 0)
        action, _ = resolve_delta(state, f"comp00.Parallelize({handle})")
        assert action.affected == ("a", "b")


def test_readable_role_ids_disambiguate_and_verify_digest():
    tree = issued().tree
    for n in tree["comp00"]["a"]["levels"]:
        n["role"] = "k.inner"
    state = State.issued("private program", 1, tree, NATIVE)
    view = state.prompt_contract(3)
    roles = [r["id"] for group in view["SCOPE_GROUPS"] for r in group["roles"] if r["receiver"]=="comp00"]
    assert roles == ["@S3.comp00.k.inner","@S3.comp00.k.inner~2","@S3.comp00.k.inner~3"]
    assert view["state_id"]=="S3" and view["state_version"]==3
    assert "parent_state_id" not in view and "program" not in view
    wire = dict(base_state_id="S3",state_version=3,deltas=[f"comp00.Reverse({roles[1]})"])
    from phase2_g.transition import Rejection, native_submission
    internal = native_submission(state, 3, wire)
    assert internal == dict(base_state_id=state.state_id,state_version=1,
                            deltas=[f"comp00.Reverse({state.role_handle('comp00','a',1)})"])
    raw = state.to_dict()
    assert raw["state_digest"] == state.state_id.removeprefix("state-") and len(raw["state_digest"]) == 64
    assert State.from_dict(raw).prompt_contract(3) == view
    for level in (1, 2):
        replay = native_submission(State.from_dict(raw), 3,
            dict(wire, deltas=[f"comp00.Reverse({roles[level]})"]))
        assert replay["deltas"] == [f"comp00.Reverse({state.role_handle('comp00','a',level)})"]
    with pytest.raises(ValueError):
        State.from_dict(dict(raw,state_digest="0"*64))
    for bad in ("@S2.comp00.k.inner", "@S3.comp00.madeup", state.role_handle("comp00","a",1)):
        with pytest.raises(Rejection):
            native_submission(state,3,dict(wire,deltas=[f"comp00.Reverse({bad})"]))
    for bad in (state.state_id,"S03","S4"):
        with pytest.raises(Rejection):
            native_submission(state,3,dict(wire,base_state_id=bad))
