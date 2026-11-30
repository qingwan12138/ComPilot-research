from pathlib import Path
import json
import pytest
from m3_search.selector import choose
from m3_search.state import ExpansionAttempt, Tree
from scripts.replay_v12_selector import replay

SOURCE = Path(__file__).resolve().parents[1] / "pilot-c9i-multiseed/runs/C/gemm-MEDIUM-s23/controller/state.json"


def test_real_gemm_policy_comparison():
    report = replay(SOURCE)
    narrow = report["two_families"]
    assert narrow["v1.2"]["switches"] < narrow["v1.1"]["switches"]
    assert narrow["v1.2"]["parameter_sibling_visits"] >= 1
    assert len(set(narrow["v1.2"]["families"])) == 2
    for scenario in ("three_families", "three_statements", "unknown_statements"):
        assert report[scenario]["v1.1"] == report[scenario]["v1.2"]


def test_empty_frontier_root_fallback():
    tree = Tree.from_dict(json.loads(SOURCE.read_text())["tree"])
    for n in tree.nodes.values():
        n.status = "TERMINAL"
    assert choose(tree, 1, 4, 23, request_budget=30, selector_version="v1.2", statement_count=2).parent_id is None
    with pytest.raises(ValueError):
        choose(tree, 1, 4, 23, selector_version="unknown")


def test_relaxed_duplicate_penalty_still_obeys_saturation_and_caps():
    tree = Tree.from_dict(json.loads(SOURCE.read_text())["tree"])
    duplicate, sibling = (tree.nodes[k] for k in ("n000002", "n000006"))
    tree.nodes = {n.node_id: n for n in (duplicate, sibling)}
    tree.attempts = []
    duplicate.duplicate_hits = 1
    sibling.duplicate_hits = sibling.consecutive_no_gain = 0
    duplicate.consecutive_no_gain = 0
    duplicate.Q_stats = {"a": 0.25}
    sibling.Q_stats = {"b": 0.0}

    def pick(version, count=2):
        return choose(tree, 0, 4, 23, selector_version=version, statement_count=count)

    assert pick("v1.1") is sibling and pick("v1.2") is duplicate
    for count in (0, -1, None, True, 3):
        assert pick("v1.2", count) is sibling
    duplicate.duplicate_hits = 2
    assert pick("v1.2") is sibling
    duplicate.duplicate_hits = 0
    duplicate.N_expand = 4
    assert pick("v1.2") is sibling


def test_discovered_third_family_remains_wide_after_exhaustion():
    tree = Tree.from_dict(json.loads(SOURCE.read_text())["tree"])
    ids = ("root", "n000002", "n000003", "n000006")
    tree.nodes = {key: tree.nodes[key] for key in ids}
    tree.nodes["root"].status = "TERMINAL"
    third = tree.nodes["n000003"]
    third.status = "EXPANSION_LIMIT"
    previous, leader = tree.nodes["n000002"], tree.nodes["n000006"]
    tree.attempts = [ExpansionAttempt("x", previous.node_id)]
    previous.Q_stats, leader.Q_stats = {"a": 0.0}, {"b": 1.0}
    assert choose(tree, 0, 4, 23, selector_version="v1.2", statement_count=2) is leader
    for field, value in (("legality_status", "UNTESTED"), ("skeleton_key", "")):
        original = getattr(third, field)
        setattr(third, field, value)
        assert choose(tree, 0, 4, 23, selector_version="v1.2", statement_count=2) is previous
        setattr(third, field, original)
