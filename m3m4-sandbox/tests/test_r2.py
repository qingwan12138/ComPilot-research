import copy
from types import SimpleNamespace
import pytest
from r2 import core

def test_budget_failures_and_http():
    b=core.Budget()
    for _ in range(30): b.request(); b.candidate()
    with pytest.raises(core.Exhausted): b.request()
    with pytest.raises(core.Exhausted): b.candidate()

def test_strict_mixed_bounds():
    action=SimpleNamespace(comp='comp00',levels=(0,),affected=('x','y'))
    state=SimpleNamespace(tree={'comp00':{'x':{'levels':[dict(lower=0,upper=64)]}},
        'comp01':{'y':{'levels':[dict(lower=None,upper=64)]}}})
    with pytest.raises(ValueError): core.extents(state,action)
    state.tree['comp01']['y']['levels'][0]['lower']=0
    assert core.extents(state,action)==(64,)
    state.tree['comp01']['y']['levels'][0]['upper']=32
    with pytest.raises(ValueError): core.extents(state,action)

def test_coverage_not_first_grid_row():
    values=core.coverage((240,220),(7,9))
    assert values[0]==(7,9) and len(values)==4
    assert len({p[0] for p in values})>1 and len({p[1] for p in values})>1
    assert values==core.coverage((240,220),(7,9))

@pytest.mark.parametrize('remaining',[0,1,2,3,4])
def test_truncation(remaining):
    plans=core.coverage((32,64),(3,5))[:remaining]
    assert len(plans)==remaining
    if remaining: assert plans[0]==(3,5)

def test_disallowed_arm_switches():
    for name in 'ABCD': assert core.ARMS[name].name==name
    assert not core.ARMS['A'].g11 and not core.ARMS['B'].parameters
    assert core.ARMS['D'].llm is False

def test_independent_candidates_same_parent_even_failures():
    parent=SimpleNamespace(state_id='parent',to_dict=lambda:{'id':'parent'})
    seen=[]
    def execute(base, proposal):
        seen.append(base.state_id)
        return {'status':'COMPILE_REJECTED'}
    b=core.Budget(); logs=[]
    core.execute_cohort(parent,[{'n':n} for n in range(4)],execute,b,logs.append)
    assert seen==['parent']*4 and b.candidates==4 and len(logs)==4

def test_exceptions_still_charged_and_recorded():
    p=SimpleNamespace(state_id='x',to_dict=lambda:{})
    def broken(*a):raise RuntimeError('compiler crashed')
    b=core.Budget(); log=[]
    with pytest.raises(RuntimeError):core.execute_cohort(p,[{}],broken,b,log.append)
    assert b.candidates==1 and log[0]['status']=='EXECUTION_ERROR'

def test_generated_actions_have_no_history_input():
    import inspect
    assert list(inspect.signature(core.deterministic_proposal).parameters)==['state','serial']
    text=__import__('pathlib').Path(core.__file__).read_text()
    for forbidden in ('CP2A','seed71','AB_init','C_out','gemm','3mm'):
        assert forbidden not in text


@pytest.fixture(scope='module')
def state():
    import json
    from pathlib import Path
    from phase2_g.state import State
    p=Path(__file__).parent/'fixtures/r2-root-state.json'
    return State.from_dict(json.loads(p.read_bytes()))


def reply(dsl):
    return dict(control='APPLY_DELTA',base_state_id='S0',state_version=0,deltas=[dsl])


@pytest.mark.parametrize('token',['L0','i','@S0.comp00.i'])
def test_unique_role_mapping(state,token):
    response,log=core.normalize(state,0,reply(f'comp00.Parallelize({token})'),enabled=True,expected_base_id=state.state_id)
    assert response['deltas']==['comp00.Parallelize(@S0.comp00.i)']
    assert log['original']==reply(f'comp00.Parallelize({token})')


@pytest.mark.parametrize('dsl,status',[
    ('comp00.Parallelize(@S9.comp00.i)','STALE_ROLE'),
    ('comp01.Parallelize(@S0.comp00.i)','STALE_ROLE'),
    ('comp00.Parallelize(L99)','INVALID_SUBMISSION'),
    ('comp00.Vectorize(L0)','INVALID_SUBMISSION'),
    ('comp00.Unroll(L1,0)','INVALID_SUBMISSION'),
    ('comp00.Unroll(L1,999999999999)','INVALID_SUBMISSION'),
    ('comp00.Unroll(L1)','INVALID_SUBMISSION'),
    ('comp00.Parallelize(i.outer)','INVALID_SUBMISSION')])
def test_strict_rejections(state,dsl,status):
    with pytest.raises(core.g.Rejection) as error:
        core.normalize(state,0,reply(dsl),enabled=True,expected_base_id=state.state_id)
    assert error.value.status==status


def test_disabled_and_unverified_base(state):
    with pytest.raises(core.g.Rejection,match='compiler-issued'):
        core.normalize(state,0,reply('comp00.Parallelize(L0)'),enabled=False,expected_base_id=state.state_id)
    with pytest.raises(core.g.Rejection) as error:
        core.normalize(state,0,reply('comp00.Parallelize(L0)'),enabled=True,expected_base_id='wrong')
    assert error.value.status=='STALE_STATE'


def test_ambiguous_mapping(state,monkeypatch):
    contract=state.prompt_contract(0)
    contract['SCOPE_GROUPS'][0]['roles'].append(copy.deepcopy(contract['SCOPE_GROUPS'][0]['roles'][0]))
    monkeypatch.setattr(type(state),'prompt_contract',lambda *_:contract)
    with pytest.raises(core.g.Rejection,match='ambiguous'):
        core.normalize(state,0,reply('comp00.Parallelize(L0)'),enabled=True,expected_base_id=state.state_id)


@pytest.mark.parametrize('remaining',[0,1,2,3,4,30])
def test_real_parameter_plan_truncation_and_original(state,remaining):
    normalized,_=core.normalize(state,0,reply('comp01.Tile2D(L1,L2,7,9)'),enabled=True,expected_base_id=state.state_id)
    plans,receipt=core.instantiate(state,0,normalized,enabled=True,remaining=remaining)
    assert len(plans)==min(4,remaining)
    if remaining:assert plans[0]==normalized
    for plan in plans:
        assert plan['base_state_id']=='S0'
        core.normalize(state,0,plan,enabled=True,expected_base_id=state.state_id)


def test_p_fallback_does_not_repair_invalid_parameters(state):
    original=reply('comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,-2,9)')
    plans,receipt=core.instantiate(state,0,original,enabled=True,remaining=4)
    assert plans==[original] and receipt['status']=='FALLBACK_ORIGINAL'


def test_p_unsupported_and_disabled(state):
    normalized,_=core.normalize(state,0,reply('comp00.Parallelize(L0)'),enabled=True,expected_base_id=state.state_id)
    for enabled in (True,False):
        plans,receipt=core.instantiate(state,0,normalized,enabled=enabled,remaining=4)
        assert plans==[normalized]
        assert receipt['status'] in ('FALLBACK_ORIGINAL','DISABLED')


def test_p_missing_scope_bound_fallback(state,monkeypatch):
    normalized,_=core.normalize(state,0,reply('comp01.Tile2D(L1,L2,7,9)'),enabled=True,expected_base_id=state.state_id)
    monkeypatch.setattr(core,'extents',lambda *_:(_ for _ in ()).throw(ValueError('missing scope bound')))
    plans,receipt=core.instantiate(state,0,normalized,enabled=True,remaining=4)
    assert plans==[normalized] and 'missing' in receipt['reason']


def test_stop_no_free_post_afterwards(state):
    logs=[];c=core.Coordinator('B',state,logs.append)
    c.round(lambda _:dict(response={'control':'STOP'},raw_text='STOP',usage={'prompt_tokens':4,'completion_tokens':2}),None,{})
    assert c.stopped and c.budget.http==1 and c.budget.candidates==0
    assert (c.budget.input_tokens,c.budget.output_tokens)==(4,2)
    with pytest.raises(core.Exhausted):c.round(lambda _:pytest.fail('POST after STOP'),None,{})


def test_transport_error_charged(state):
    c=core.Coordinator('B',state,lambda _:None)
    with pytest.raises(OSError):c.round(lambda _:(_ for _ in ()).throw(OSError('offline')),None,{})
    assert c.budget.http==1 and c.budget.candidates==0


def test_invalid_proposal_charged_without_native_call(state):
    c=core.Coordinator('C',state,lambda _:None)
    assert c.process(reply('comp00.Vectorize(L0)'),lambda *_:pytest.fail('invalid reached G3'),raw_text='original')==[]
    assert c.budget.candidates==1


def test_d_rejects_nonroot_and_never_posts(state):
    with pytest.raises(ValueError):core.Coordinator('D',SimpleNamespace(prefix=('old-winner',)),lambda _:None)
    c=core.Coordinator('D',state,lambda _:None)
    c.round(lambda _:pytest.fail('D called model'),lambda *_:dict(status='CERTIFICATION_REJECTED'),None)
    assert c.budget.http==0 and c.budget.candidates==1


def test_d_covers_more_than_three_regions(monkeypatch):
    actions=[SimpleNamespace(op='Parallelize',levels=(0,),comp=f'comp{i:02}',affected=(f'owner{i}',)) for i in range(6)]
    state=SimpleNamespace(enumerate_actions=lambda:actions,receipt={'steps':[]},prefix=())
    monkeypatch.setattr(core,'wire_action',lambda s,n,a,p:a.comp+'.Parallelize(L0)')
    selected=[]
    for i in range(6):
        proposal=core.deterministic_proposal(state,i)
        selected.append(proposal['deltas'][0])
        state.receipt['steps'].append(dict(action=selected[-1],affected_computations=[f'owner{i}']))
    assert len(set(selected))==6 and core.deterministic_proposal(state,6)=={'control':'STOP'}


def test_duplicate_entries_cannot_hide_unknown_bound():
    a=SimpleNamespace(comp='comp00',levels=(0,),affected=('x',))
    s=SimpleNamespace(tree={'comp00':{'x':{'levels':[dict(lower=None,upper=32)]}},
        'comp01':{'x':{'levels':[dict(lower=0,upper=32)]}}})
    with pytest.raises(ValueError):core.extents(s,a)


def test_real_cohort_c_keeps_original_parent_and_commits_winner(state):
    logs=[];c=core.Coordinator('C',state,logs.append);seen=[]
    def execute(base,proposal):
        assert c.active.state_id==state.state_id
        seen.append(base.state_id)
        return dict(status='CONFIRMED',validation_status='VALID',measurement_status='CONFIRMED',speedup=len(seen)+1.,
            state=SimpleNamespace(state_id='child'+str(len(seen))),B=1,V=1,E=1,
            physical_cost={'g3_binder_calls':1,'native_legality_calls':3,'native_prefix_replay_steps':1,'state_cert_seconds':.1})
    results=c.process(reply('comp01.Tile2D(L1,L2,7,9)'),execute,raw_text='exact raw response')
    assert seen==[state.state_id]*4 and c.active.state_id=='child4'
    assert c.incumbent.state_id=='child4' and c.budget.candidates==4
    assert c.budget.costs['B']==4 and c.budget.costs['native_legality_calls']==12
    assert logs[0]['raw_model_text']=='exact raw response'


def test_native_compile_failure_costs_preserved(state,monkeypatch):
    from r2.native import NativeExecutor
    from r2 import native
    monkeypatch.setattr(native,'native_submission',lambda *a:{})
    counts=iter([dict(g3_binder_calls=0,native_legality_calls=0,native_prefix_replay_steps=0,state_cert_seconds=0.),
                 dict(g3_binder_calls=1,native_legality_calls=3,native_prefix_replay_steps=1,state_cert_seconds=.2)])
    engine=SimpleNamespace(cost_snapshot=lambda:next(counts),apply=lambda *a:SimpleNamespace(status='CERTIFIED',receipt={},state=state))
    runtime=SimpleNamespace(engine=engine,build=lambda _:SimpleNamespace(status='COMPILE_REJECTED'))
    b=core.Budget();rows=[]
    core.execute_cohort(state,[reply('irrelevant')],NativeExecutor(runtime),b,rows.append)
    assert rows[0]['status']=='COMPILE_REJECTED' and b.candidates==1
    assert b.costs['B']==1 and b.costs['V']==0 and b.costs['native_legality_calls']==3


def test_smoke_caps_and_limit_validation():
    b=core.Budget(http_limit=3,candidate_limit=4)
    for _ in range(3):b.request()
    with pytest.raises(core.Exhausted):b.request()
    for _ in range(4):b.candidate()
    with pytest.raises(core.Exhausted):b.candidate()
    for bad in (-1,31,True,1.5):
        with pytest.raises(ValueError):core.Budget(candidate_limit=bad)


def test_frozen_a_adapter_preserves_stop():
    class Controller:
        mode='A+'
        def run_round(self,post,**callbacks):
            post({})
            return dict(response='STOP',control='STOP',ledger_delta=dict(input_tokens=7,output_tokens=2,B=0,V=0,E=0))
    adapter=core.FrozenAAdapter(Controller())
    row=adapter.run_round(lambda _:dict(response='STOP'))
    assert row['control']=='STOP' and adapter.budget.candidates==0
    assert adapter.budget.http==1 and adapter.budget.input_tokens==7


def test_frozen_prepared_transport_is_preserved(state):
    c=core.Coordinator('B',state,lambda _:None)
    class Post:
        def prepare(self,request,post_index=0):
            assert request['state_id']=='S0' and post_index==0
            return {'payload':{'seed':17}}
        def send_prepared(self,prepared):
            return dict(response={'control':'STOP'},input_tokens=12,output_tokens=4,
                raw_response={'choices':[{'message':{'content':'{"control":"STOP"}'}}]})
        def __call__(self,*a):pytest.fail('must preserve prepare/send path')
    c.round(Post(),None)
    assert c.stopped and c.budget.http==1 and c.budget.input_tokens==12


def test_frozen_a_prepared_seed_index():
    class Controller:
        mode='A+'
        def run_round(self,post,**callbacks):
            prepared=post.prepare({},post_index=7)
            post.send_prepared(prepared)
            return dict(response='STOP',control='STOP',ledger_delta=dict(input_tokens=1,output_tokens=1))
    class Post:
        def prepare(self,request,post_index=0):return {'seed':17+post_index}
        def send_prepared(self,prepared):
            assert prepared['seed']==24
            return dict(response='STOP')
    a=core.FrozenAAdapter(Controller());a.run_round(Post())
    assert a.budget.http==1


@pytest.mark.parametrize('remaining',[1,2,3])
def test_coordinator_truncates_at_dual_limit(state,remaining):
    c=core.Coordinator('C',state,lambda _:None);c.budget.candidates=30-remaining
    seen=[]
    c.process(reply('comp01.Tile2D(L1,L2,7,9)'),lambda s,p:seen.append(p) or dict(status='DUPLICATE'),raw_text='raw')
    assert len(seen)==remaining and c.budget.candidates==30
    assert seen[0]['deltas'][0].endswith(',7,9)')
    with pytest.raises(core.Exhausted):c.round(lambda _:pytest.fail('over budget'),None)


def test_frozen_request_feedback_after_g2_reject(state):
    c=core.Coordinator('B',state,lambda _:None)
    c.process(reply('comp00.Unknown(L0)'),None,raw_text='raw')
    request=c.request()
    assert request['last_outcome']['status']=='INVALID_SUBMISSION'
    assert request['last_outcome']['rejected_deltas']==['comp00.Unknown(L0)']


def test_a_candidate_charged_before_callback_crash():
    class Controller:
        mode='A+'
        def run_round(self,post,**callbacks):
            post({})
            assert adapter.budget.candidates==1
            raise RuntimeError('compile crashed')
    adapter=core.FrozenAAdapter(Controller())
    with pytest.raises(RuntimeError):adapter.run_round(lambda _:dict(response='<schedule>bad</schedule>'))
    assert adapter.budget.candidates==1 and adapter.budget.http==1


@pytest.mark.parametrize('spec',[{}, {'levels':None}, {'levels':[{}]}, {'levels':[{'lower':0,'upper':'32'}]}])
def test_incomplete_static_entries_reject_instantiation(spec):
    s=SimpleNamespace(tree={'comp00':{'x':spec}})
    a=SimpleNamespace(levels=(0,),affected=('x',))
    with pytest.raises(ValueError):core.extents(s,a)


def test_finalizer_failure_is_not_complete(state,monkeypatch,tmp_path):
    from r2.native import NativeExecutor
    from phase2_g import finalizer
    def failed(**kwargs):
        return SimpleNamespace(run=lambda:dict(status='UNCONFIRMED'))
    monkeypatch.setattr(finalizer,'Finalizer',failed)
    runtime=SimpleNamespace(root_state=state,baseline=(object(),{},dict(latency_ms=1.)),
                            b=SimpleNamespace(seed=17,measure=object()),lock=tmp_path/'lock')
    with pytest.raises(RuntimeError,match='FINALIZER_FAILED'):
        NativeExecutor(runtime).finalize(state,1.,tmp_path)
