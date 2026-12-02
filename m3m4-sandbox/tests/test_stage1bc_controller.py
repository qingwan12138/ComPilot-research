"""Offline integration with frozen Stage1A byte receipts and M3 selection."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from m3_search.controller import Config
from m3_search.state import SearchNode
from phase2_g.controller import GroundedController
from phase2_stage1a.cache import Build
import test_stage1a_cache as cache_fixtures


class FixtureState:
    def __init__(self, prefix=()):
        self.prefix = tuple(prefix)
        self.state_id = "s" + str(len(prefix))
        self.version = len(prefix)

    def to_dict(self):
        return {"prefix": list(self.prefix)}

    @classmethod
    def from_dict(cls, raw):
        return cls(raw["prefix"])

    def wire_roles(self, serial):
        return {f"@S{serial}.comp00.axis": "@axis"}

    def prompt_contract(self, serial):
        return {"state_id":f"S{serial}", "state_version":serial,
                "SCOPE_GROUPS":[{"roles":list(self.wire_roles(serial))}]}

    def menu(self):
        return [{"action_id": "a"}]


class Engine:
    def preview(self, base, submission):
        assert submission["base_state_id"] == base.state_id
        return (*base.prefix, "T")

    def apply(self, base, submission):
        state = FixtureState(self.preview(base, submission))
        return SimpleNamespace(status="CERTIFIED", state=state, actions_attempted=1,
                               receipt={"status": "CERTIFIED", "base": base.state_id})


@pytest.fixture
def driver():
    fixture = cache_fixtures.CacheTests()
    fixture.setUp()
    root = SearchNode("root", None, 0, "w", [], [], {}, {}, {}, "root-family")
    def make(mode):
        return GroundedController(mode, root, FixtureState(), fixture.scope,
                                  Config(run_id="run", seed=11), fixture.path.parent / mode)
    def bind(parent, state):
        return replace(root, skeleton_key="family", raw_schedule=list(state.prefix),
                       active_schedule=list(state.prefix))
    def run(c, control, measurement=None, verification=None, product=None):
        req = c.request()
        return c.step({"control": control, "base_state_id": req["state_id"],
                       "state_version": req["state_version"],
                       "deltas": [f"comp00.Parallelize({req['SCOPE_GROUPS'][0]['roles'][0]})"]},
                      engine=Engine(), build=lambda state: product or fixture.art,
                      verify=lambda b: verification or fixture.valid,
                      measure=lambda b,v: measurement or fixture.confirmed, bind_node=bind,
                      http=1, input_tokens=8, output_tokens=3, h=0)
    yield make, run, fixture
    fixture.doCleanups()


def test_linear_valid_noisy_advances_and_resumes(driver):
    make, run, f = driver
    c = make("A+G")
    row = run(c, "APPLY_DELTA", f.noisy)
    assert row["ledger_delta"]["E"] == 1
    assert c.active != "root" and c.incumbent == "root"
    later = GroundedController.resume(c.directory, state_loader=FixtureState.from_dict)
    assert later.request() == c.request()
    assert later.ledger == c.ledger
    assert later.tree == c.tree


def test_directed_control_rejection_is_billed(driver):
    make, run, _ = driver
    c = make("D+G")
    row = run(c, "RESET_ROOT")
    assert row["ledger_delta"]["http_post"] == 1
    assert row["ledger_delta"]["B"] == 0
    assert len(c.tree.nodes) == 1


def test_directed_child_gets_self_and_ancestor_credit(driver):
    make, run, _ = driver
    c = make("D+G")
    run(c, "APPLY_DELTA")
    child = c.tree.nodes[c.incumbent]
    assert child.parent_id == "root" and child.Q_stats == c.tree.nodes["root"].Q_stats
    assert child.Q_stats[child.measurement_key] == child.reward




def test_repeated_schedule_uses_frozen_cache_and_history(driver):
    make, run, _ = driver
    c = make("A+G")
    first = run(c, "APPLY_DELTA")
    callbacks = dict(engine=Engine(), build=None, verify=None, measure=None, bind_node=None)
    reset = c.step({"control": "RESET_ROOT"}, **callbacks)
    again = run(c, "APPLY_DELTA")
    assert reset["active"] == "root"
    assert again["parent_id"] == "root" and c.tree.nodes[again["child_id"]].parent_id == "root"
    assert again["child_id"] == first["child_id"] and len(c.tree.nodes) == 2
    assert again["ledger_delta"]["atomic_native_check"] == 0
    assert list(again["cache_source"].values()) == [first["round_id"]]*3
    assert all(again["ledger_delta"][key] == 0 for key in "BVE")
    assert again["candidate_origin"] == "single_delta"
    assert c.ledger["http_post"] == c.ledger["logical_request"] == 3
    assert c.incumbent == first["child_id"]
    assert all(flag is False for flag in again["features"].values())


def test_resume_never_rolls_back_cache_ahead_of_committed_round(driver):
    make, run, f = driver
    c = make("A+G")
    run(c, "APPLY_DELTA", f.noisy)
    c.cache.attempt("in-flight","root",["T"],lambda:f.art,lambda b:f.valid, lambda b,v:f.noisy)
    with pytest.raises(ValueError, match="diverg|in.flight"):
        GroundedController.resume(c.directory, state_loader=FixtureState.from_dict)


def test_http_budget_and_negative_post_rejected_before_action(driver):
    make, _, _ = driver
    c = make("D+G")
    kwargs = dict(engine=None, build=None, verify=None, measure=None, bind_node=None)
    assert c.remaining_http() == 30
    with pytest.raises(ValueError):
        c.step({"control":"STOP"}, http=-1, **kwargs)
    with pytest.raises(ValueError):
        c.step({"control":"STOP"}, http=31, **kwargs)
    assert c.request() is not None and c.history == []


def test_deterministic_direct_step_has_zero_real_posts(driver):
    make, _, _ = driver
    c = make("A+G")
    row = c.step({"control":"RESET_ROOT"}, http=0, engine=None, build=None, verify=None, measure=None)
    assert row["ledger_delta"]["http_post"] == c.ledger["http_post"] == 0
    assert row["ledger_delta"]["logical_request"] == 1
    assert c.remaining_http() == 30
    assert not (c.directory / "transport.json").exists()


def test_transport_journal_cannot_be_consumed_as_zero_posts(driver):
    make, _, _ = driver
    c = make("A+G")
    c._write_transport(dict(round_id="r1", request=c.request(), status="READY", receipts=[{}], H=0), initial=True)
    with pytest.raises(ValueError, match="POST"):
        c.step({"control":"RESET_ROOT"}, http=0, engine=None, build=None, verify=None, measure=None)


def test_linear_distinct_elf_slow_and_invalid_preserve_incumbent(driver):
    make, run, f = driver
    c = make("A+G")
    first = run(c, "APPLY_DELTA")
    def different_build(content):
        from hashlib import sha256
        path = f.path.with_name(content)
        path.write_bytes(content.encode())
        return Build(path, replace(f.key,artifact=replace(f.key.artifact, so_sha256=sha256(path.read_bytes()).hexdigest())))
    slow = run(c, "APPLY_DELTA", dict(f.confirmed, paired_blocks=[[2,4]]*3), product=different_build("slow"))
    assert slow["active"] == slow["child_id"] and slow["incumbent"] == first["child_id"]
    bad = run(c, "APPLY_DELTA", verification=dict(validation_status="INVALID",deterministic=True,
                                                  validation_ref="bad"),product=different_build("invalid"))
    assert bad["active"] == slow["child_id"] and bad["child_id"] is None
    revert = c.step({"control":"REVERT_INCUMBENT"}, engine=None,build=None,verify=None,measure=None)
    assert revert["active"] == first["child_id"] and revert["ledger_delta"]["revert_count"] == 1


def test_failed_physical_build_is_billed(driver):
    make, _, _ = driver
    c = make("A+G")
    req = c.request()
    wire = {"control":"APPLY_DELTA","base_state_id":req["state_id"],"state_version":req["state_version"],
            "deltas":[f"comp00.Parallelize({req['SCOPE_GROUPS'][0]['roles'][0]})"]}
    def fail(state):
        raise OSError("fixture backend failure")
    row = c.step(wire,engine=Engine(),build=fail,verify=None,measure=None)
    assert row["ledger_delta"]["B"] == 1 and row["status"] == "HOOK_ERROR"
    assert c.active == "root"


def test_frozen_ucb_does_not_clone_identical_siblings(driver):
    make, run, f = driver
    c = make("D+G")
    first = run(c, "APPLY_DELTA", f.noisy)
    # Freeze the child after it is opened to select the existing root again.
    c.tree.nodes[first["child_id"]].status = "TERMINAL"
    retried = run(c, "APPLY_DELTA")
    assert retried["child_id"] == first["child_id"] and len(c.tree.nodes) == 2
    assert retried["ledger_delta"]["E"] == 1 and retried["ledger_delta"]["B"] == 0
    assert c.tree.nodes[c.incumbent].Q_stats == c.tree.nodes[c.root].Q_stats
    resumed = GroundedController.resume(c.directory, state_loader=FixtureState.from_dict)
    assert resumed.tree == c.tree and resumed.request() == c.request()


def test_batch_rollback_bills_submitted_atoms_but_only_attempted_native_calls(driver):
    make, _, _ = driver
    class Rollback(Engine):
        def apply(self, base, submission):
            return SimpleNamespace(status="TRANSITION_REJECTED", state=base, actions_attempted=2,
                                   receipt={"rolled_back":True,"steps":[{},{}]})
    c = make("A+G")
    req = c.request()
    row = c.step({"control":"APPLY_DELTA","base_state_id":req["state_id"],"state_version":req["state_version"],
                  "deltas":[f"comp00.Parallelize({req['SCOPE_GROUPS'][0]['roles'][0]})"]*3}, engine=Rollback(), build=None, verify=None, measure=None)
    assert row["ledger_delta"]["atomic_action_attempt"] == 3
    assert row["ledger_delta"]["atomic_native_check"] == 2
    assert row["ledger_delta"]["independent_schedule_attempt"] == 1
    assert row["ledger_delta"]["certified_transition"] == 0
    assert row["candidate_origin"] == "independent_delta_batch" and c.active == c.root


def test_linear_accepted_slow_child_enables_fast_grandchild(driver):
    from hashlib import sha256
    make, run, f = driver
    c = make("A+G")
    slow = run(c, "APPLY_DELTA", dict(f.confirmed,paired_blocks=[[4,5]]*3))
    assert c.active == slow["child_id"] and c.incumbent == c.root
    path = f.path.with_name("fast")
    path.write_bytes(b"fast")
    fast = Build(path,replace(f.key,artifact=replace(f.key.artifact,so_sha256=sha256(b"fast").hexdigest())))
    gained = run(c, "APPLY_DELTA", dict(f.confirmed,paired_blocks=[[12,5]]*3), product=fast)
    assert gained["parent_id"] == slow["child_id"] and c.incumbent == gained["child_id"]
    assert c.active == c.incumbent


def test_transport_journals_before_each_post_and_bills_one_logical_round(driver):
    import json
    make, _, _ = driver
    c = make("A+G")
    calls = []
    def post(request):
        disk = json.loads((c.directory/"transport.json").read_text())
        assert disk["status"] == "POST_STARTED"
        calls.append(request)
        if len(calls) == 1:
            return dict(response=None,retry=True,input_tokens=2,output_tokens=0)
        return dict(response={"control":"STOP"},retry=False,input_tokens=4,output_tokens=1)
    row = c.run_round(post,engine=None,build=None,verify=None,measure=None)
    assert row["ledger_delta"]["http_post"] == 2 and row["ledger_delta"]["logical_request"] == 1
    assert row["ledger_delta"]["input_tokens"] == 6 and row["ledger_delta"]["output_tokens"] == 1
    assert len(row["transport_receipts"]) == 2 and c.request() is None


def test_ambiguous_transport_crash_cannot_reissue(driver):
    make, _, _ = driver
    c = make("A+G")
    def crash(_):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        c.run_round(crash,engine=None,build=None,verify=None,measure=None)
    with pytest.raises(ValueError,match="ambiguous"):
        GroundedController.resume(c.directory,state_loader=FixtureState.from_dict)


def test_transport_budget_exhaustion_bills_final_post_without_reissue(driver):
    make, _, _ = driver
    c = make("D+G")
    c.step(None, http=29, engine=None, build=None, verify=None, measure=None)
    calls = []
    def retry(request):
        calls.append(request)
        return dict(response=None,retry=True,input_tokens=0,output_tokens=0)
    row = c.run_round(retry,engine=None,build=None,verify=None,measure=None)
    assert len(calls) == 1 and row["status"] == "TRANSPORT_FAILURE"
    assert c.ledger["http_post"] == 30 and c.request() is None


def test_ready_transport_recovers_without_reissuing_post(driver, monkeypatch):
    make, _, _ = driver
    c = make("A+G")
    def interrupt_after_post(*args, **kwargs):
        raise KeyboardInterrupt
    monkeypatch.setattr(c, "step", interrupt_after_post)
    hooks = dict(engine=None,build=None,verify=None,measure=None)
    receipt = dict(response={"control":"STOP"},retry=False,input_tokens=7,output_tokens=2)
    with pytest.raises(KeyboardInterrupt):
        c.run_round(lambda _:receipt, **hooks)
    resumed = GroundedController.resume(c.directory, state_loader=FixtureState.from_dict)
    def forbidden(_):
        pytest.fail("completed transport was reissued")
    row = resumed.run_round(forbidden, **hooks)
    assert row["ledger_after"]["http_post"] == 1 and row["transport_receipts"] == [receipt]


def test_model_request_has_grounded_grammar_pointers_and_last_outcome(driver):
    make, run, f = driver
    c = make("A+G")
    req = c.request()
    assert req["SCOPE_GROUPS"] and "APPLY_DELTA" in req["controls"]
    assert {"root_state","active_state","incumbent_state"} <= req.keys()
    row = run(c,"APPLY_DELTA", f.noisy)
    assert set(row["features"]) == {"top2","m4_in_prompt","prefix_recovery","stage_coverage"}
    later = c.request()
    assert later["active_state"]["node_id"] == row["child_id"]
    assert later["incumbent_state"]["node_id"] == c.root
    assert later["last_outcome"]["status"] == "UNCONFIRMED"
    assert later["last_outcome"]["base_state_id"] == req["state_id"]
    assert "REVERT_INCUMBENT" not in make("D+G").request()["controls"]
