import hashlib

import pytest
from dataclasses import replace
from m3_search.keys import ArtifactCacheKey
from test_m3_0 import contract
from phase2_stage1a.cache import Build, BuildFailure, RunCache, Scope
from phase2_stage1a.lexical import LexicalError
from phase2_stage1a.pipeline import evaluate_proposal


def test_parse_bind_and_alias_replay_preserves_selected_parent(tmp_path):
    path = tmp_path / 'fixture'
    path.write_bytes(b'compiled fixture')
    key = replace(contract(), artifact=ArtifactCacheKey(hashlib.sha256(path.read_bytes()).hexdigest()))
    cache = RunCache(Scope('r', 11, 'w', 'machine', key.execution_contract_fingerprint))
    builds = []
    def build(parent, proposal):
        builds.append((parent, proposal.dsl))
        return Build(path, key)
    def verify(product):
        return dict(validation_status='VALID', validation_ref='checked', so_sha256=key.artifact.so_sha256)
    def measure(product, validation):
        return dict(measurement_status='CONFIRMED', noise_flagged=False,
                    measurement_ref='paired', paired_blocks=[[4, 3]] * 3)
    def evaluate(raw, parent):
        return evaluate_proposal(cache, raw, parent=parent, source='proposal-' + parent,
                                 finish_reason='stop', computation_ids=['comp00'],
                                 bind_build=build, verify=verify, measure=measure)
    step = 'comp00.Interchange(L0,L1)'
    parsed, first = evaluate('<schedule>' + step + '.Unroll(L1,2)</schedule>', 'root')
    assert parsed.status == 'LEXICALLY_RECOVERED'
    canonical = step + '+comp00.Unroll(L1,2)'
    assert first.ledger_delta == dict(B=1, V=1, E=1)
    _, second = evaluate('<schedule>' + canonical + '</schedule>', 'other-parent')
    assert builds == [('root', canonical)]
    assert second.parent == 'other-parent'
    assert second.ledger_delta == dict(B=0, V=0, E=0)
    assert second.cache_source == dict.fromkeys(('L1','L2','L3'), 'proposal-root')
    with pytest.raises(LexicalError):
        evaluate('<schedule>comp00.Fuse(L0)</schedule>', 'bad')
    parsed, stopped = evaluate('STOP', 'other-parent')
    assert stopped is None and parsed.proposal.decision == 'STOP'
    assert len(builds) == 1


def test_unavailable_loop_never_reaches_artifact_or_reward(tmp_path):
    key = contract()
    cache = RunCache(Scope('r', 11, 'w', 'machine', key.execution_contract_fingerprint))
    def reject(parent, proposal):
        assert proposal.actions[0].args == ('L8',)
        return BuildFailure('rebind_required', build_attempted=False)
    parsed, outcome = evaluate_proposal(cache, '<schedule>comp00.Reverse(L8)</schedule>',
        source='p001', parent='root', computation_ids=['comp00'], finish_reason='stop',
        bind_build=reject, verify=None, measure=None)
    assert outcome.status == 'rebind_required'
    assert outcome.build is None and outcome.measurement is None
    assert outcome.ledger_delta == dict(B=0, V=0, E=0)
