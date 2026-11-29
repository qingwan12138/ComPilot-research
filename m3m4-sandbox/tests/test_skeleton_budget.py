"""Offline skeleton caps, independent paired reward and checkpoint migration."""
from dataclasses import asdict, replace

import pytest

from m3_search.controller import Controller
from m3_search.state import checkpoint, recover
from test_m3_0 import Hooks, engine


def test_shared_skeleton_plateau_resumes_and_skips_siblings(tmp_path):
    ctl = engine(max_expand=1, max_skeleton_no_improve=1)
    hooks = Hooks()
    for size in (2, 4, 8):
        hooks.schedule = [f"C.Unroll(L0,{size})"]
        hooks.key = replace(hooks.key, execution_profile=str(size))
        attempt = ctl.step(hooks)
        assert attempt.status == "CONFIRMED"
    child = ctl.tree.nodes[attempt.child_id]
    stats = ctl.tree.skeleton_stats[child.skeleton_key]
    assert (stats.expansions, stats.valid_evals, stats.consecutive_no_improve) == (2, 2, 1)
    assert stats.best_reward == child.reward
    ctl.save(tmp_path)
    resumed = Controller.load(tmp_path, clock=lambda: 0)
    assert asdict(resumed.tree) == asdict(ctl.tree)
    assert resumed.step(hooks) is None
    assert resumed.ledger["T"] == 3


def test_expansion_cap_counts_failed_proposals_without_reward():
    ctl = engine(max_expand=10, max_skeleton_expansions=2)
    hooks = Hooks()
    hooks.schedule = []
    for _ in range(2):
        assert ctl.step(hooks).status == "NO_OP"
    stats = ctl.tree.skeleton_stats["unscheduled"]
    assert (stats.expansions, stats.valid_evals, stats.consecutive_no_improve) == (2, 0, 0)
    assert stats.best_reward is None and ctl.step(hooks) is None


def test_cache_hits_do_not_count_as_new_family_evaluations():
    ctl, hooks = engine(max_expand=1), Hooks()
    for size in (2, 4, 8):
        hooks.schedule = [f"C.Unroll(L0,{size})"]
        attempt = ctl.step(hooks)
    stats = ctl.tree.skeleton_stats[ctl.tree.nodes[attempt.parent_id].skeleton_key]
    assert attempt.cache_source and stats.expansions == 2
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
