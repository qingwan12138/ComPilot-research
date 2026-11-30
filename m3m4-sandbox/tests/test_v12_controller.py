from copy import deepcopy
from pathlib import Path
import json

import pytest
from test_m3_0 import Hooks, contract, root
from m3_search.controller import Config, Controller


def archived_first():
    archive = Path(__file__).resolve().parents[1] / 'pilot-c9i-multiseed/runs/C/fdtd-2d-MEDIUM-s11/p019'
    receipt = json.loads((archive / 'attempt.json').read_text())['stages']['RESULT']
    return {k: deepcopy(v) for k, v in receipt.items() if k not in ('validation_status', 'validation_ref')}


def engine(version='v1.2', **kw):
    return Controller(root(), Config(policy_version=version, **kw), clock=lambda: 0,
                      baseline_key=contract())


class RetryHooks(Hooks):
    def __init__(self):
        super().__init__()
        self.repeats = 0
        self.first = archived_first()
        self.second = dict(measurement_ref='repeat/times.jsonl', measurement_status='CONFIRMED',
                           noise_flagged=False, paired_blocks=[[5.3,5.0]] * 5)
    def measure(self, built):
        return deepcopy(self.first)
    def remeasure(self, built, first):
        self.repeats += 1
        return dict(deepcopy(self.second), measurement_key=built['measurement_key'].digest)


def test_archived_positive_noisy_gets_one_charged_repeat_and_survives_restore(tmp_path):
    ctl,h=engine(),RetryHooks()
    a=ctl.step(h)
    assert a.status=='CONFIRMED' and h.repeats==1 and ctl.ledger['E']==2
    assert a.stages['TIE_BREAKER']['initial']==h.first
    assert len(a.stages['RESULT']['paired_blocks'])==8
    assert a.stages['RESULT']['measurement_sources']==[h.first['measurement_ref'],'repeat/times.jsonl']
    assert len(ctl.tree.nodes['root'].Q_stats)==1
    ctl.save(tmp_path)
    restored=Controller.load(tmp_path)
    assert restored.config==ctl.config and restored.tree.global_best==ctl.tree.global_best


@pytest.mark.parametrize('case',['legacy','same_readings','noise_again','slower','no_budget','invalid','wrong_key','missing_key','no_repeat_hook','repeat_error'])
def test_retest_never_promotes_unqualified_evidence(case):
    ctl=engine('v1.1' if case=='legacy' else 'v1.2',
               **({'budget_axis':'E','budget_limit':1} if case=='no_budget' else {}))
    h=RetryHooks()
    if case=='same_readings':h.second['measurement_ref']=h.first['measurement_ref']
    if case=='noise_again':h.second=dict(h.first, measurement_ref='second.jsonl')
    if case=='slower':h.first['paired_blocks']=[[5.0,5.1]]*3
    if case=='invalid':h.invalid=True
    if case=='wrong_key':h.remeasure=lambda *args:dict(h.second,measurement_key='other')
    if case=='missing_key':h.key=None
    if case=='no_repeat_hook':h.remeasure=None
    if case=='repeat_error':
        def fail(*args):raise OSError('read failed')
        h.remeasure=fail
    a=ctl.step(h)
    assert ctl.tree.global_best is None and not ctl.tree.nodes['root'].Q_stats
    assert ctl.ledger['E']==(0 if case=='invalid' else 2 if case in ('same_readings','noise_again','wrong_key','repeat_error') else 1)
    if case=='repeat_error':assert 'read failed' in str(a.stages['TIE_BREAKER'])


def test_m3_only_skips_static_and_frontend_adapters_but_keeps_native_outcomes(tmp_path):
    h=Hooks();ctl=engine(m4_mode='off',source='fixture-source',compiler='compiler',target='target')
    a=ctl.step(h)
    assert h.nstatic==0 and 'M4_EVENT' not in a.stages
    assert 'Latest M4 evidence' not in h.context and a.status=='CONFIRMED'
    f=Hooks();f.illegal=True
    ctl=engine(m4_mode='off',source='fixture-source',compiler='compiler',target='target')
    for _ in range(2):
        a=ctl.step(f)
        assert a.status=='NATIVE_ILLEGAL' and 'M4_FRONTEND' not in a.stages
    assert ctl.prefix_memory.to_rows()==[] and not a.m4_evidence_delivered
    ctl.save(tmp_path); assert not Controller.load(tmp_path).m4_enabled


def archived_program(kernel):
    here = Path(__file__).resolve().parents[1]
    return json.loads((here/'pilot-c9i-multiseed'/'runs'/'C'/
                       f'{kernel}-MEDIUM-s11'/'program.json').read_text())


@pytest.mark.parametrize(('kernel','policy','mode','expected'), [
    ('gemm','v1.2','auto',False), ('3mm','v1.2','auto',True),
    ('3mm','v1.2','off',False), ('gemm','v1.1','auto',True)])
def test_real_program_controls_static_hooks_and_persists(kernel,policy,mode,expected,tmp_path):
    ctl=Controller(root(),Config(policy_version=policy,m4_mode=mode),baseline_key=contract(),
                   program=archived_program(kernel))
    h=Hooks()
    a=ctl.step(h)
    assert a.status=='CONFIRMED' and ctl.m4_enabled is expected
    assert h.nstatic==int(expected)
    assert ('M4_EVENT' in a.stages)==expected
    ctl.save(tmp_path)
    restored=Controller.load(tmp_path)
    assert restored.m4_enabled is expected and restored.program_features==ctl.program_features


def test_temporal_controller_rejects_full_outer_proposal_before_native():
    ctl=Controller(root(),Config(policy_version='v1.2'),baseline_key=contract(),
                   program=archived_program('fdtd-2d'))
    h=Hooks();h.schedule=['comp01.Parallelize(L0)']
    h.bind=lambda *_: pytest.fail('proven identity prefix reached native')
    a=ctl.step(h)
    assert a.status=='TEMPORAL_OUTER_PARALLEL' and a.proposal==h.schedule
    assert 'Tile2D' in h.context and a.ledger_delta['S']==0 and a.ledger_delta['B']==0


def test_native_retry_uses_same_artifacts_and_fresh_locked_path(tmp_path):
    from contextlib import contextmanager
    from dataclasses import replace
    from m3_search.paired_retest import native_paired_retest
    key=replace(contract(),paired_baseline='d'*64)
    base=('baseline',key.paired_baseline,False);cand=('candidate',key.artifact.so_sha256,True)
    holds=[]
    @contextmanager
    def lock():
        holds.append(True)
        try:yield
        finally:holds.pop()
    class Timer:
        def paired(self,folder,b,c,tag):
            assert holds and b==base and c==cand and folder==tmp_path/'paired-retest'
            assert tag.endswith('/paired-retest')
            return dict(baseline_raw_ms=[5]*3,raw_ms=[4]*3,raw_file=str(folder/'times.jsonl'))
    (tmp_path/'times.jsonl').write_text('preserve first')
    r=native_paired_retest(Timer(),lock,tmp_path,base,cand,key)
    assert r['measurement_status']=='CONFIRMED' and r['measurement_key']==key.digest
    assert (tmp_path/'times.jsonl').read_text()=='preserve first'
    with pytest.raises(FileExistsError):
        native_paired_retest(Timer(),lock,tmp_path,base,cand,key)
    with pytest.raises(ValueError,match='ELF'):
        native_paired_retest(Timer(),lock,tmp_path,base,('other','a0'*32,False),key)


def test_one_storage_stage_can_have_multiple_statements():
    from m3_search.program_features import extract_program_features
    program = archived_program('gemm')
    features = extract_program_features(program)
    assert features['stage_count'] == 1
    assert features['statement_count'] == len(program['annotations']['computations']) == 2


def test_retest_callback_may_be_bound_at_step_without_changing_archived_hooks():
    ctl, hooks = engine(), RetryHooks()
    callback = hooks.remeasure
    hooks.remeasure = None
    attempt = ctl.step(hooks, remeasure=callback)
    assert attempt.stages['TIE_BREAKER']['decision'] == 'CONFIRMED_ON_REPEAT'
    assert ctl.ledger['E'] == 2 and hooks.repeats == 1
