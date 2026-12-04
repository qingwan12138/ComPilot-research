"""R3.0A.1 review regression; all callbacks are local test doubles."""
import copy
import json
import pytest
from test_r3_foundations import root, parallel_state, proposal, state
from r3.filters import parallel_noop, ElfCache
from r3.pipeline import Foundations
from r3.state import StateManager


def contract():return {k:'fixed' for k in ElfCache.REQUIRED}


@pytest.mark.parametrize('deltas,expected,proven',[
    (['comp00.Parallelize(L0)','comp01.Parallelize(L0)'],'IDEMPOTENT_SCOPE',[0,1]),
    (['comp00.Parallelize(L0)','comp01.Parallelize(L1)'],'PARTIAL_IDEMPOTENT',[0]),
    (['comp01.Parallelize(L1)','comp00.Parallelize(L0)'],'PARTIAL_IDEMPOTENT',[1]),
    (['comp01.Parallelize(L1)'],'UNKNOWN',[]),
])
def test_batch_classification(root,deltas,expected,proven):
    s=parallel_state(root);p=proposal(deltas[0],1);p['deltas']=deltas
    before=copy.deepcopy(p);r=parallel_noop(s,p,1)
    assert r['status']==expected and r['proven_indices']==proven
    assert r['unproven_indices']==[i for i in range(len(deltas)) if i not in proven]
    assert p==before


def test_partial_batch_feedback_and_billing(root):
    f=Foundations(root);s=parallel_state(root)
    f.manager.observe(root.state_id,s,2,changed=True);f.serials[s.state_id]=1
    p=proposal('comp00.Parallelize(L0)',1);p['deltas'].append('comp01.Parallelize(L1)')
    def forbidden(*a):pytest.fail('must not execute either batch member')
    rows=f.process(p,certify=forbidden,build=forbidden,evaluate=forbidden,contract={})
    assert rows[0]['status']=='PARTIAL_IDEMPOTENT' and f.budget.candidates==1
    feedback=f.request()['idempotence_feedback']
    assert feedback['proven_indices']==[0] and feedback['unproven_indices']==[1]
    assert feedback['members'][1]['action']==p['deltas'][1]
    assert feedback['members'][1]['status']=='UNKNOWN'
    assert all(set(m)=={'index','action','status'} for m in feedback['members'])


def test_visible_retained_states_and_anchor(root):
    f=Foundations(root);slow=parallel_state(root)
    f.manager.observe(root.state_id,slow,.5,changed=True);f.serials[slow.state_id]=1
    block=f.request()['state_management']
    assert block['active']=='S0' and block['incumbent']=='S0'
    assert block['retained_states'][1]==dict(state_id='S1',speedup=.5,classification='severe_degradation')
    f.manager.select(slow.state_id,remaining=3)
    assert f.request()['state_management']['exploration']==dict(anchor='S0',remaining_depth=1)
    visible=json.dumps(f.request())
    assert slow.state_id not in visible and root.state_id not in visible


@pytest.mark.parametrize('speed,reused',[(2.001,False),(2.04,False),(3,True)])
def test_incumbent_threshold_and_elf_reuse(speed,reused):
    m=StateManager(state('root'));m.observe('root',state('fast'),2,changed=True)
    m.observe('fast',state('next'),speed,changed=True,evaluation_reused=reused)
    assert m.incumbent_state=='fast'


@pytest.mark.parametrize('slow,explicit',[(1.9,False),(.5,True)])
def test_recovery_refreshes_incumbent(slow,explicit):
    m=StateManager(state('root'));m.observe('root',state('fast'),2,changed=True)
    m.observe('fast',state('slow'),slow,changed=True)
    if explicit:m.select('slow',remaining=2)
    m.observe('slow',state('recovered'),2.1,changed=True)
    assert m.active_state==m.incumbent_state=='recovered' and m.branch is None


@pytest.mark.parametrize('status',['CERTIFICATION_REJECTED','UNCONFIRMED',None])
def test_state_with_noncertified_status_cannot_compile(root,status):
    f=Foundations(root);seen=[]
    with pytest.raises(RuntimeError):
        f.process(proposal('comp00.Parallelize(L0)'),
            certify=lambda *a:dict(status=status,state=parallel_state(root)),
            build=lambda *a:seen.append(1),evaluate=None,contract=contract())
    assert not seen and f.budget.candidates==1 and f.stopped


@pytest.mark.parametrize('missing',['validation_status','measurement_status','evaluation_contract'])
def test_incomplete_evaluation_not_usable(root,missing):
    f=Foundations(root)
    result=dict(status='CONFIRMED',validation_status='VALID',measurement_status='CONFIRMED',
                speedup=10,evaluation_contract=contract(),V=1,E=1)
    del result[missing]
    with pytest.raises(RuntimeError):
        f.process(proposal('comp00.Parallelize(L0)'),certify=lambda *a:dict(status='CERTIFIED',state=parallel_state(root)),
                  build=lambda *a:dict(elf_sha256='a'*64,B=1),evaluate=lambda *a:result,contract=contract())
    assert f.manager.incumbent_state==root.state_id and not f.elf.rows


@pytest.mark.parametrize('field',ElfCache.REQUIRED)
def test_contract_missing_or_mismatched_never_reused(field):
    c=ElfCache();good=contract()
    row=dict(validation_status='VALID',measurement_status='CONFIRMED',speedup=2,evaluation_contract=good)
    c.store('a'*64,good,'old',row)
    missing=dict(good);del missing[field]
    assert c.lookup('a'*64,missing,'new') is None
    assert c.lookup('a'*64,dict(good,**{field:'other'}),'new') is None
    c2=ElfCache();c2.store('a'*64,good,'old',dict(row,evaluation_contract=missing))
    assert c2.lookup('a'*64,good,'new') is None


@pytest.mark.parametrize('phase', ['build','validation','measurement'])
def test_exception_preserves_partial_costs(root,phase,tmp_path):
    from test_r3_1_evidence import evidence
    runtime,artifact,_,_=evidence(tmp_path)
    f=Foundations(root)
    physical=dict(g3_binder_calls=1,native_legality_calls=2,native_prefix_replay_steps=1,state_cert_seconds=.1)
    def fail():
        exc=RuntimeError('injected '+phase)
        exc.r3_receipt=dict(B=1) if phase=='build' else dict(V=1,E=int(phase=='measurement'),validation_status='VALID')
        raise exc
    def build(*a):
        if phase=='build':fail()
        return artifact
    with pytest.raises(RuntimeError):
        f.process(proposal('comp00.Parallelize(L0)'),
            certify=lambda *a:dict(status='CERTIFIED',state=parallel_state(root),physical_cost=physical),
            build=build,evaluate=lambda *a:fail(),contract=runtime)
    row=f.log[-1]
    assert row['physical_cost']==physical and row['B']==1
    assert row['V']==int(phase!='build') and row['E']==int(phase=='measurement')
    assert row['state'].state_id==parallel_state(root).state_id
    assert f.budget.costs['B']==1 and f.budget.costs['native_legality_calls']==2
    assert row['callback_receipts']['certify']['status']=='CERTIFIED'


def test_evaluation_progress_survives_plain_exception(root,tmp_path):
    from test_r3_1_evidence import evidence
    runtime,artifact,_,_=evidence(tmp_path)
    f=Foundations(root)
    def evaluate(child,artifact,*,record_receipt):
        record_receipt(dict(V=1,E=0,validation_status='VALID',validation={'status':'VALID','input':'fixture'}))
        record_receipt(dict(V=1,E=1))
        raise RuntimeError('failure after timing started')
    with pytest.raises(RuntimeError):
        f.process(proposal('comp00.Parallelize(L0)'),certify=lambda *a:dict(status='CERTIFIED',state=parallel_state(root)),
            build=lambda *a:artifact,evaluate=evaluate,contract=runtime)
    row=f.log[-1]
    assert (row['B'],row['V'],row['E'])==(1,1,1) and row['validation']['input']=='fixture'
    assert f.budget.costs['V']==f.budget.costs['E']==1


def test_opaque_exception_is_explicitly_unknown_not_complete_cost(root,tmp_path):
    from test_r3_1_evidence import evidence
    runtime,artifact,_,_=evidence(tmp_path)
    f=Foundations(root)
    def opaque(*a):raise RuntimeError('opaque')
    with pytest.raises(RuntimeError):
        f.process(proposal('comp00.Parallelize(L0)'),certify=lambda *a:dict(status='CERTIFIED',state=parallel_state(root)),
            build=lambda *a:artifact,evaluate=opaque,contract=runtime)
    assert f.log[-1]['unknown_cost_phases']==['evaluate'] and f.stopped


@pytest.mark.parametrize('field',ElfCache.REQUIRED)
def test_pipeline_incomplete_contract_blocks_evaluation(root,field):
    f=Foundations(root);bad=contract();del bad[field];calls=[]
    with pytest.raises(RuntimeError):
        f.process(proposal('comp00.Parallelize(L0)'),certify=lambda *a:dict(status='CERTIFIED',state=parallel_state(root)),
            build=lambda *a:dict(B=1,elf_sha256='a'*64),evaluate=lambda *a:calls.append(1),contract=bad)
    assert not calls and f.manager.incumbent_state==root.state_id


def test_incumbent_acceptance_independent_of_parent_severe_class():
    m=StateManager(state('root'));m.observe('root',state('fresh'),2,changed=True)
    m.observe('fresh',state('reused'),10,changed=True,evaluation_reused=True)
    m.observe('reused',state('severe_but_new_best'),3,changed=True)
    assert m.active_state=='reused' and m.incumbent_state=='severe_but_new_best'
