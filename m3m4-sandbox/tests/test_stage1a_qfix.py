from dataclasses import asdict

import pytest

from m3_search.controller import Config, Controller
from m3_search.state import recover
from test_m3_0 import Hooks, contract, root


@pytest.mark.parametrize("enabled", [False, True])
def test_real_step_and_checkpoint(tmp_path, enabled):
    options = {"self_q": True} if enabled else {}
    ctl = Controller(root(), Config(), clock=lambda: 0, baseline_key=contract(), **options)
    attempt = ctl.step(Hooks())
    node = ctl.tree.nodes[attempt.child_id]
    qualified = {contract().digest: node.reward}
    assert node.reward is not None
    assert node.Q_stats == (qualified if enabled else {})
    assert ctl.tree.nodes["root"].Q_stats == qualified
    ctl.save(tmp_path)
    assert recover(tmp_path).get("self_q") is (True if enabled else None)
    loaded = Controller.load(tmp_path)
    assert asdict(loaded.tree) == asdict(ctl.tree)
    assert loaded.self_q is enabled


def test_upgrade_and_cache_hit(monkeypatch, tmp_path):
    ctl = Controller(root(), clock=lambda: 0, baseline_key=contract(), self_q=True)
    monkeypatch.setattr("m3_search.controller.choose", lambda tree, *args, **kwargs: tree.nodes["root"])
    hooks = Hooks()
    hooks.confirmed = False
    node = ctl.tree.nodes[ctl.step(hooks).child_id]
    assert node.Q_stats == {}
    hooks.confirmed = True
    upgrade = ctl.step(hooks)
    assert upgrade.stages["UPGRADED_NODE"] == node.node_id
    hooks.schedule = ["C.Reverse(L0)"]
    cached = ctl.step(hooks)
    assert cached.cache_source and cached.ledger_delta["E"] == 0
    for n in ctl.tree.nodes.values():
        assert n.Q_stats == {contract().digest: node.reward}
    ctl.save(tmp_path)
    assert asdict(Controller.load(tmp_path).tree) == asdict(ctl.tree)


@pytest.mark.parametrize("bad", ["missing_key", "wrong_contract", "wrong_artifact", "noisy",
                                  "unconfirmed", "invalid", "insufficient_pairs"])
def test_unqualified_self_reward_rejected(bad):
    from phase2_stage1a.qfix import credit_self

    ctl = Controller(root(), clock=lambda: 0, baseline_key=contract())
    node = ctl.tree.nodes[ctl.step(Hooks()).child_id]
    key = contract()
    keys = {key.digest: key}
    if bad == "missing_key":
        keys.clear()
    elif bad == "wrong_contract":
        node.execution_contract_fingerprint = "different"
    elif bad == "wrong_artifact":
        node.artifact_key = "different"
    elif bad == "noisy":
        node.noise_flagged = True
    elif bad == "unconfirmed":
        node.measurement_status = "UNCONFIRMED"
    elif bad == "invalid":
        node.validation_status = "INVALID"
    else:
        node.paired_blocks = []
    credit_self(node, keys, key.execution_contract_fingerprint, ctl.config.min_paired_blocks)
    assert node.Q_stats == {}
