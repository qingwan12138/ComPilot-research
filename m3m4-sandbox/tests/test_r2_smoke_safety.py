import copy
from types import SimpleNamespace
import pytest
from test_r2_wiring import root,proposal
from r2.execution import run_one


@pytest.mark.parametrize('status',['HOOK_ERROR','ARTIFACT_UNAVAILABLE','INVALID','UNKNOWN','INVALID_MEASUREMENT_RECEIPT'])
@pytest.mark.parametrize('arm',list('ABCD'))
def test_all_arms_halt_on_abnormal_outcome(root,tmp_path,arm,status):
    calls=[]
    costs=dict(g3_binder_calls=0,native_legality_calls=0,native_prefix_replay_steps=0,state_cert_seconds=0.)
    class Controller:
        mode='A+';stopped=False
        def __init__(self,*a,**k):self.states={}
        def run_round(self,post,**k):
            r=post({});calls.append('attempt')
            return dict(response=r['response'],status=status,control='APPLY',ledger_delta=dict(input_tokens=1,output_tokens=1))
    class Executor:
        def __init__(self,r):pass
        def __call__(self,*args):calls.append('attempt');return dict(status=status)
        def finalize(self,*args):pytest.fail('must not finalize a failed search')
    runtime=SimpleNamespace(root_state=root,root_node=None,scope=None,config=None,baseline=None,
        engine=SimpleNamespace(cost_snapshot=lambda:costs),finalize=lambda _:pytest.fail('finalize after failure'))
    spec=dict(id=arm,arm=arm,kernel='gemm',size='MEDIUM',seed=5,max_http_requests=0 if arm=='D' else 3,max_candidate_attempts=4)
    def post(_):return dict(response='<schedule>bad DSL</schedule>' if arm=='A' else proposal(),raw_text='raw',input_tokens=1,output_tokens=1)
    end=run_one(spec,tmp_path,runtime,post,mode='smoke',provenance='synthetic',controller_factory=Controller,executor_factory=Executor)
    assert calls==['attempt'] and end['result']=='FAIL' and end['ledger']['candidates']==1


def cohort():
    original=proposal();alternative=copy.deepcopy(original);alternative['deltas']=['comp01.Tile2D(L1,L2,8,16)']
    header=dict(status='PARAMETER_COHORT',cohort_id='c1',base_state_id='full-parent',http=1,first_candidate_ordinal=1,
        instantiation=dict(status='INSTANTIATED',emitted=2),planned_proposals=[original,alternative])
    receipt=dict(status='UNCONFIRMED',cohort_id='c1',candidate_index=1,candidate_ordinal=2,parent_state_id='full-parent',http=1,
        proposal=alternative,transition={'transition_status':'CERTIFIED'},certified_state={'receipt':{'canonical':'full'}},
        B=1,V=1,E=1,elf_sha256='a'*64,validation_status='VALID',validation={'validation_status':'VALID'},
        measurement_status='UNCONFIRMED',measurement={'measurement_status':'UNCONFIRMED','paired_blocks':[[1.,1.2],[1.,1.1],[1.,1.3]],
            'measurement_ref':'times.jsonl','paired_raw_sha256':'b'*64})
    return header,receipt


def test_p_gate_accepts_actual_nonoriginal_without_improvement():
    from r2.export import p_coverage
    h,r=cohort()
    assert p_coverage([h,r])['status']=='PASS'


@pytest.mark.parametrize('mutation',[
    {'candidate_index':0},{'cohort_id':'other'},{'parent_state_id':'other'},{'http':2},
    {'B':0},{'V':0},{'E':0},{'validation_status':'INVALID'},{'measurement_status':'MEASUREMENT_UNAVAILABLE'},
    {'status':'CANDIDATE_STARTED'},{'transition':{'transition_status':'REJECTED'}},{'measurement':{}}])
def test_p_gate_rejects_plan_only_unrelated_or_incomplete_receipts(mutation):
    from r2.export import p_coverage
    h,r=cohort();r.update(mutation)
    assert p_coverage([h,r])['status']=='UNKNOWN'


def test_p_gate_planning_alone_is_unknown():
    from r2.export import p_coverage
    h,_=cohort();assert p_coverage([h])['status']=='UNKNOWN'


def test_identity_recovers_certified_transition_or_full_schedule():
    from r2.export import attempt
    event=dict(status='A_ATTEMPT',candidate_ordinal=1,http=1,row={'transition':{'status':'CERTIFIED','canonical':'native-full'}})
    assert attempt(event)['schedule_id'] is not None
    event['row']={'canonical_schedule':'comp00.Parallelize(L0)'}
    assert attempt(event)['schedule_identity_source']=='full_schedule_dsl'
    event['row']={}
    assert attempt(event)['schedule_id'] is None


@pytest.mark.parametrize('status',['INVALID_SUBMISSION','CERTIFICATION_REJECTED','SCOPE_CONFLICT','DUPLICATE','COMPILE_REJECTED','UNCONFIRMED','NOISY_RETRY_EXHAUSTED'])
def test_ordinary_rejections_still_consume_and_continue(root,status):
    from r2.core import execute_cohort,Budget
    budget=Budget();calls=[]
    rows=execute_cohort(root,[proposal()]*4,lambda *a:calls.append(1) or {'status':status},budget,lambda _:None)
    assert len(rows)==len(calls)==budget.candidates==4


@pytest.mark.parametrize('extra',[
    {'validation':{'validation_status':'INVALID'}},
    {'validation':{'status':'UNKNOWN'}},
    {'transition':{'steps':[{'compiler_receipt':{'calls':[{'exception':'compiler died'}]}}]}}])
def test_nested_failure_overrides_nominal_success(extra):
    from r2.execution import ensure_safe_outcome
    with pytest.raises(RuntimeError):ensure_safe_outcome(dict(status='CONFIRMED',**extra))


def test_unknown_identity_does_not_block_actual_p_coverage():
    from r2.export import p_coverage,attempt
    h,r=cohort();r['certified_state']={'receipt':{}}
    assert attempt(r)['schedule_id'] is None
    assert p_coverage([h,r])['status']=='PASS'


def test_completed_cohort_receipt_matches_declared_plan(root,tmp_path):
    from r2.core import Coordinator
    from r2.native import JsonlSink
    from r2.export import p_coverage
    import json
    sink=JsonlSink(tmp_path/'events.jsonl')
    c=Coordinator('C',root,sink,max_http_requests=3,max_candidate_attempts=4)
    def execute(*args):
        _,r=cohort()
        return {k:v for k,v in r.items() if k not in ('cohort_id','candidate_index','candidate_ordinal','parent_state_id','http','proposal')}
    c.round(lambda _:dict(response=proposal(),raw_text='raw',input_tokens=1,output_tokens=1),execute)
    events=[json.loads(s) for s in (tmp_path/'events.jsonl').read_text().splitlines()]
    result=p_coverage(events)
    assert result['status']=='PASS' and {w['candidate_index'] for w in result['witnesses']}=={1,2,3}


def test_full_dsl_alias_uses_native_identity_without_future_performance(tmp_path):
    import json
    from r2.export import export_run
    from r2.native import JsonlSink
    spec=dict(id='B',arm='B',kernel='gemm',size='MEDIUM',seed=5,max_http_requests=3,max_candidate_attempts=4)
    sink=JsonlSink(tmp_path/'events.jsonl')
    sink(dict(status='RUN_START',spec=spec,experiment_mode='smoke'))
    sink(dict(status='POST_STARTED'))
    sink(dict(status='COMPILE_REJECTED',candidate_ordinal=1,http=1,full_schedule=['comp00.Parallelize(L0)']))
    sink(dict(status='CERTIFIED',candidate_ordinal=2,http=1,full_schedule=['comp00.Parallelize(L0)'],
        certified_state={'receipt':{'canonical':'P0'}}))
    rows=export_run(spec,tmp_path,'smoke')['attempts']
    assert rows[0]['schedule_id']==rows[1]['schedule_id']
    assert rows[0]['speedup'] is None and rows[0]['measurement_status'] is None
