"""Offline skeleton caps, independent paired reward and checkpoint migration."""
from dataclasses import asdict, replace

import pytest

from m3_search.keys import ArtifactCacheKey
from m3_search.controller import Controller
from m3_search.state import checkpoint, recover
from test_m3_0 import Hooks, engine


def test_shared_skeleton_plateau_resumes_and_skips_siblings(tmp_path):
    ctl = engine(max_expand=1, max_skeleton_no_improve=1)
    hooks = Hooks()
    for size in (2, 4):
        hooks.schedule = [f"C.Unroll(L0,{size})"]
        hooks.key = replace(hooks.key, artifact=ArtifactCacheKey(str(size) * 64))
        attempt = ctl.step(hooks)
        assert attempt.status == "CONFIRMED"
    child = ctl.tree.nodes[attempt.child_id]
    stats = ctl.tree.skeleton_stats[child.skeleton_key]
    assert (stats.expansions, stats.valid_evals, stats.consecutive_no_improve) == (1, 1, 1)
    assert stats.best_reward == child.reward
    ctl.save(tmp_path)
    resumed = Controller.load(tmp_path, clock=lambda: 0)
    assert asdict(resumed.tree) == asdict(ctl.tree)
    assert resumed.step(hooks).parent_id == "root"
    assert resumed.ledger["T"] == 3


def test_expansion_cap_counts_failed_proposals_without_reward():
    ctl = engine(max_expand=10, max_skeleton_expansions=2)
    hooks = Hooks()
    hooks.schedule = []
    for _ in range(2):
        assert ctl.step(hooks).status == "NO_OP"
    stats = ctl.tree.skeleton_stats["unscheduled"]
    assert (stats.expansions, stats.valid_evals, stats.consecutive_no_improve) == (2, 0, 0)
    assert stats.best_reward is None and ctl.step(hooks).parent_id == "root"


def test_cache_hits_do_not_count_as_new_family_evaluations():
    ctl, hooks = engine(max_expand=2, exploration=0, budget_axis="E"), Hooks()
    for size in (2, 4, 8):
        hooks.schedule = [f"C.Unroll(L0,{size})"]
        attempt = ctl.step(hooks)
    stats = ctl.tree.skeleton_stats[ctl.tree.nodes[attempt.parent_id].skeleton_key]
    assert attempt.cache_source and stats.expansions == 1
    assert ctl.tree.nodes[attempt.child_id].duplicate_artifact
    assert stats.valid_evals == stats.consecutive_no_improve == 0


@pytest.mark.parametrize("patch", [
    {"noise_flagged": True}, {"noise_flagged": 0}, {"noise_flagged": None},
    {"paired_blocks": [[2, 1]] * 2}, {"paired_blocks": [[2, 1], [2, 1], [True, 1]]},
    {"measurement_status": "UNCONFIRMED"},
])
def test_unqualified_receipts_retain_evidence_without_scoring(patch):
    ctl, hooks = engine(), Hooks()
    measure = hooks.measure
    hooks.measure = lambda built: {**measure(built), **patch}
    attempt = ctl.step(hooks)
    assert attempt.status == "UNCONFIRMED" and attempt.stages["M4_EVENT"]
    assert ctl.tree.global_best is None and not ctl.tree.nodes["root"].Q_stats
    assert ctl.memo.lookup(hooks.key) is None and ctl.ledger["E"] == 1
    assert ctl.tree.skeleton_stats["unscheduled"].valid_evals == 0


def test_custom_minimum_and_recovery_of_legacy_scores(tmp_path):
    ctl, hooks = engine(min_paired_blocks=4), Hooks()
    assert ctl.step(hooks).status == "UNCONFIRMED"
    ctl = engine()
    attempt = ctl.step(hooks)
    ctl.save(tmp_path)
    snapshot = recover(tmp_path)
    snapshot["tree"].pop("skeleton_stats")
    for config_field in ("max_skeleton_no_improve", "max_skeleton_expansions", "min_paired_blocks"):
        snapshot["config"].pop(config_field)
    for node in snapshot["tree"]["nodes"].values():
        node.pop("noise_flagged")
    snapshot["tree"]["attempts"][0]["stages"]["RESULT"].pop("noise_flagged")
    snapshot["cache"]["verified"][0]["result"].pop("noise_flagged")
    checkpoint(tmp_path, snapshot)
    resumed = Controller.load(tmp_path, clock=lambda: 0)
    assert resumed.tree.nodes[attempt.child_id].reward is None
    assert resumed.tree.global_best is None and not resumed.tree.nodes["root"].Q_stats
    assert resumed.memo.lookup(hooks.key) is None
    assert resumed.tree.skeleton_stats["unscheduled"].expansions == 1
    assert resumed.tree.skeleton_stats["unscheduled"].valid_evals == 0


def test_missing_measurement_identity_never_scores_including_legacy_restore(tmp_path):
    ctl, hooks = engine(), Hooks()
    hooks.key = None
    attempt = ctl.step(hooks)
    child = ctl.tree.nodes[attempt.child_id]
    assert attempt.status == attempt.stages["REWARD"] == "MISSING_MEASUREMENT_KEY"
    assert attempt.stages["RESULT"]["measurement_status"] == "CONFIRMED"
    assert child.paired_blocks and child.reward is None
    assert ctl.ledger["E"] == ctl.ledger["V"] == 1
    assert not ctl.memo.to_dict()["verified"]
    ctl.save(tmp_path)
    old = recover(tmp_path)
    old["tree"]["attempts"][0]["status"] = "CONFIRMED"
    del old["tree"]["attempts"][0]["stages"]["REWARD"]
    old["tree"]["nodes"][child.node_id]["reward"] = 1.0
    checkpoint(tmp_path, old)
    restored = Controller.load(tmp_path, clock=lambda: 0)
    assert asdict(restored.tree) == asdict(ctl.tree)
    assert not ctl.tree.nodes["root"].Q_stats and ctl.tree.global_best is None
    stats = ctl.tree.skeleton_stats["unscheduled"]
    assert (stats.expansions, stats.valid_evals, stats.consecutive_no_improve) == (1, 0, 0)
    assert stats.best_reward is None


def test_cross_skeleton_macro_seeds_incumbent_and_charges_only_origin(tmp_path):
    from m3_search.controller import Config
    from test_m3_0 import root

    hooks = Hooks()
    baseline = root()
    baseline.artifact_key = hooks.key.artifact.digest
    baseline.measurement_key = hooks.key.digest
    for field, value in {**hooks.measure({}), **hooks.validate({})}.items():
        setattr(baseline, field, value)
    ctl = Controller(baseline, Config(max_expand=1), clock=lambda: 0, baseline_key=hooks.key)
    hooks.schedule = ["C.Reverse(L0)", "C.Unroll(L0,2)"]
    hooks.key = replace(hooks.key, artifact=ArtifactCacheKey("b" * 64))
    attempt = ctl.step(hooks)
    assert ctl.tree.edges[-1].edge_kind == "MACRO_STEP"
    child = ctl.tree.nodes[attempt.child_id]
    source = ctl.tree.skeleton_stats[baseline.skeleton_key]
    dest = ctl.tree.skeleton_stats[child.skeleton_key]
    assert dest is not source
    assert (source.expansions, source.valid_evals, source.consecutive_no_improve) == (1, 1, 1)
    assert (dest.expansions, dest.valid_evals, dest.consecutive_no_improve) == (0, 0, 0)
    assert source.best_reward == dest.best_reward == child.reward
    hooks.schedule[-1] = "C.Unroll(L0,4)"
    hooks.key = replace(hooks.key, artifact=ArtifactCacheKey("c" * 64))
    assert ctl.step(hooks).status == "CONFIRMED"
    assert (dest.expansions, dest.valid_evals, dest.consecutive_no_improve) == (1, 1, 1)
    ctl.save(tmp_path)
    assert asdict(Controller.load(tmp_path, clock=lambda: 0).tree) == asdict(ctl.tree)


def test_root_without_children_uses_remaining_request_budget(tmp_path):
    ctl, hooks = engine(budget_limit=30), Hooks()
    ctl.ledger["T"] = 1  # Initialization was billed by the caller.
    hooks.illegal = True
    for n in range(1, 30):
        attempt = ctl.step(hooks)
        assert attempt is not None and attempt.parent_id == "root" and not attempt.child_id
        if n == 4:
            ctl.save(tmp_path)
            ctl = Controller.load(tmp_path, clock=lambda: 0)
    assert ctl.tree.nodes["root"].consecutive_no_gain == 29
    assert ctl.ledger["T"] == 30 and ctl.step(hooks) is None


def test_duplicate_saturation_switches_parent_and_delivers_feedback(tmp_path):
    ctl, hooks = engine(exploration=0), Hooks()
    for size in (2, 4, 8):
        hooks.schedule = [f"C.Unroll(L0,{size})"]
        attempt = ctl.step(hooks)
        assert attempt.parent_id == "root"
    parent = ctl.tree.nodes["root"]
    assert parent.duplicate_hits == 2 and parent.temporarily_saturated
    ctl.save(tmp_path)
    ctl = Controller.load(tmp_path, clock=lambda: 0)
    assert ctl.tree.nodes["root"].duplicate_hits == 2
    assert ctl.step(hooks).parent_id != "root"
    assert "No new machine code was generated." not in hooks.context
    assert ctl.ledger["E"] == 1
