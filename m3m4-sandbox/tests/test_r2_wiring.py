from types import SimpleNamespace
import json
from pathlib import Path
import pytest
from r2.core import Coordinator, FrozenAAdapter, Exhausted
from phase2_g.state import State


@pytest.fixture
def root():
    return State.from_dict(json.loads((Path(__file__).parent/'fixtures/r2-root-state.json').read_bytes()))


def proposal():
    return dict(control='APPLY_DELTA',base_state_id='S0',state_version=0,deltas=['comp01.Tile2D(L1,L2,7,9)'])


def test_injected_smoke_p_hard_limit(root):
    c=Coordinator('C',root,lambda _:None,max_http_requests=3,max_candidate_attempts=4)
    c.budget.candidates=2;seen=[]
    c.round(lambda _:dict(response=proposal(),raw_text='raw',usage={'prompt_tokens':1,'completion_tokens':1}),
            lambda base,p:seen.append((base.state_id,p)) or dict(status='REJECTED'))
    assert len(seen)==2 and c.budget.candidates==4 and c.budget.http==1
    with pytest.raises(Exhausted):c.round(lambda _:pytest.fail('overspend'),None)


@pytest.mark.parametrize('arm',['B','C'])
@pytest.mark.parametrize('response',[None,'not JSON',{}, {'control':'APPLY_DELTA','deltas':[]}])
def test_unformed_grounded_http_only(root,arm,response):
    c=Coordinator(arm,root,lambda _:None,max_http_requests=3,max_candidate_attempts=4)
    for _ in range(3):c.round(lambda _:dict(response=response,raw_text='bad',usage={'prompt_tokens':3,'completion_tokens':1}),None)
    assert c.budget.http==3 and c.budget.candidates==0
    with pytest.raises(Exhausted):c.round(lambda _:pytest.fail('fourth HTTP'),None)


@pytest.mark.parametrize('response',[None,'not a schedule','<schedule>unclosed'])
def test_a_outer_parse_failure_http_only(response):
    class C:
        mode='A+'
        def run_round(self,post,**kwargs):
            receipt=post({})
            return dict(response=receipt['response'],control=None,ledger_delta=dict(input_tokens=3,output_tokens=1))
    a=FrozenAAdapter(C(),max_http_requests=3,max_candidate_attempts=4)
    a.run_round(lambda _:dict(response=response,input_tokens=3,output_tokens=1))
    assert a.budget.http==1 and a.budget.candidates==0


@pytest.mark.parametrize('response',['<schedule>comp00.Unknown(L0)</schedule>','<schedule>bad DSL</schedule>'])
def test_a_formed_bad_dsl_charged_before_execution(response):
    class C:
        mode='A+'
        def run_round(self,post,**kwargs):
            post({});assert a.budget.candidates==1
            return dict(response=response,control=None,ledger_delta=dict(input_tokens=0,output_tokens=0))
    a=FrozenAAdapter(C(),max_http_requests=3,max_candidate_attempts=4)
    a.run_round(lambda _:dict(response=response,input_tokens=0,output_tokens=0))
    assert a.budget.candidates==1


def test_a_no_token_loss_on_physical_exception():
    class C:
        mode='A+'
        def run_round(self,post,**kwargs):
            post({});raise RuntimeError('compile crash')
    a=FrozenAAdapter(C())
    with pytest.raises(RuntimeError):a.run_round(lambda _:dict(response='<schedule>bad</schedule>',input_tokens=4,output_tokens=2))
    assert a.budget.input_tokens==4 and a.budget.candidates==1


def test_plan_counts_and_frozen_budgets():
    from r2.execution import plan
    manifest=json.loads((Path(__file__).resolve().parents[1]/'configs/r2-pilot.frozen.json').read_bytes())
    smoke=plan('smoke',manifest,3,4);pilot=plan('pilot',manifest,30,30)
    assert len(smoke)==8 and len(pilot)==24
    assert all(r['max_candidate_attempts']==4 for r in smoke)
    assert all(r['max_http_requests']==(0 if r['arm']=='D' else 3) for r in smoke)
    with pytest.raises(ValueError):plan('smoke',manifest,30,30)


def test_driver_p_smoke_to_raw_export(root,tmp_path):
    from r2.execution import run_one
    from r2.export import export_run
    spec=dict(id='C',arm='C',kernel='gemm',size='MEDIUM',seed=5,max_http_requests=3,max_candidate_attempts=4)
    class Executor:
        def __init__(self,runtime):pass
        def __call__(self,base,response):
            return dict(status='NATIVE_REJECTED',B=0,V=0,E=0,physical_cost=dict(g3_binder_calls=1,
                native_legality_calls=2,native_prefix_replay_steps=1,state_cert_seconds=.1))
        def finalize(self,*args):return dict(status='PASS',final_confirmed_speedup=1.)
    end=run_one(spec,tmp_path,SimpleNamespace(root_state=root),lambda _:dict(response=proposal(),
        raw_text='raw',usage={'prompt_tokens':10,'completion_tokens':2}),mode='smoke',provenance='synthetic',executor_factory=Executor)
    exported=export_run(spec,tmp_path,'smoke')
    assert end['result']=='PASS' and end['termination']=='BUDGET_EXHAUSTED'
    assert len(exported['attempts'])==4 and exported['http_requests']==1
    assert exported['input_tokens']==10 and sum(e['native_legality_calls'] for e in exported['attempts'])==8


def raw_experiment(tmp_path,mode):
    from r2.execution import plan
    from r2.native import JsonlSink
    manifest=json.loads((Path(__file__).resolve().parents[1]/'configs/r2-pilot.frozen.json').read_bytes())
    specs=plan(mode,manifest)
    index=dict(experiment_mode=mode,provenance='synthetic',runs=specs,manifest_sha256=manifest['sha256'])
    (tmp_path/'experiment.json').write_text(json.dumps(index),encoding='utf8')
    for s in specs:
        folder=tmp_path/'runs'/s['id'];folder.mkdir(parents=True)
        sink=JsonlSink(folder/'events.jsonl')
        sink(dict(status='RUN_START',spec=s,experiment_mode=mode))
        http=0 if s['arm']=='D' else 1
        if http:sink(dict(status='POST_STARTED'))
        costs=dict(g3_binder_calls=1,native_legality_calls=3,native_prefix_replay_steps=2,state_cert_seconds=.2)
        if s['arm']=='A':
            sink(dict(status='A_ATTEMPT',candidate_ordinal=1,http=http,B=1,V=1,E=1,physical_cost=costs,
                certified_state={'receipt':{'canonical':'P0'}},row=dict(status='CONFIRMED',
                validation={'validation_status':'VALID'},measurement={'paired_speedup':2.,'measurement_status':'CONFIRMED'})))
        else:
            sink(dict(status='CONFIRMED',candidate_ordinal=1,http=http,B=1,V=1,E=1,physical_cost=costs,
                certified_state={'receipt':{'canonical':'P0'}},validation_status='VALID',measurement_status='CONFIRMED',speedup=2.))
        end=dict(status='RUN_END',ledger=dict(http=http,candidates=1,input_tokens=10*http,output_tokens=2*http,missing_usage=0),
            termination='STOP',search_wall_seconds=4.,finalizer={'status':'PASS','final_confirmed_speedup':2.},result='PASS')
        sink(end);(folder/'run-end.json').write_text(json.dumps(end),encoding='utf8')


@pytest.mark.parametrize('mode',['smoke','pilot'])
def test_raw_export_summary_check_closed_loop(tmp_path,monkeypatch,mode):
    import sys
    from scripts.export_r2 import main as export
    from scripts.summarize_r2 import main as summary
    raw_experiment(tmp_path,mode)
    monkeypatch.setattr(sys,'argv',['export','--experiment',str(tmp_path)])
    export();monkeypatch.setattr(sys,'argv',['export','--experiment',str(tmp_path),'--check']);export()
    out=tmp_path/'summary';argv=['summary','--input',str(tmp_path/'normalized-evidence.json'),'--out',str(out)]
    monkeypatch.setattr(sys,'argv',argv);summary()
    monkeypatch.setattr(sys,'argv',argv+['--check']);summary()
    result=json.loads((out/'r2-evaluation.json').read_bytes())
    assert result['mode']=='synthetic'
    if mode=='pilot':assert result['costs']['A']['B']==6 and result['performance']['C']['gemm']['best_of_3_at30']==2
    else:assert len(result['runs'])==8 and all(r['curves']['http_requests'] is None for r in result['runs'] if r['arm']=='D')


def test_export_detects_ledger_mismatch(tmp_path):
    from r2.export import export_experiment
    raw_experiment(tmp_path,'smoke')
    path=next((tmp_path/'runs').glob('*/events.jsonl'));rows=[json.loads(s) for s in path.read_text().splitlines()]
    rows[-1]['ledger']['candidates']=2
    path.write_text('\n'.join(json.dumps(r) for r in rows)+'\n',encoding='utf8')
    with pytest.raises(ValueError,match='candidate ledger'):export_experiment(tmp_path)


def test_driver_a_unformed_reply_stops_at_three_http(root,tmp_path):
    from r2.execution import run_one
    from r2.export import export_run
    class C:
        mode='A+';stopped=False
        def __init__(self,*args,**kwargs):self.states={}
        def run_round(self,post,**kwargs):
            r=post({})
            return dict(response=r['response'],control=None,status='LEXICALLY_REJECTED',
                        ledger_delta=dict(input_tokens=3,output_tokens=1))
    costs=dict(g3_binder_calls=0,native_legality_calls=0,native_prefix_replay_steps=0,state_cert_seconds=0)
    runtime=SimpleNamespace(root_state=root,root_node=None,scope=None,config=None,baseline=None,
        engine=SimpleNamespace(cost_snapshot=lambda:costs),finalize=lambda _:dict(status='PASS',final_confirmed_speedup=1.))
    spec=dict(id='a',arm='A',kernel='gemm',size='MEDIUM',seed=5,max_http_requests=3,max_candidate_attempts=4)
    end=run_one(spec,tmp_path,runtime,lambda _:dict(response='not a schedule',input_tokens=3,output_tokens=1),
                mode='smoke',provenance='synthetic',controller_factory=C)
    r=export_run(spec,tmp_path,'smoke')
    assert end['result']=='PASS' and r['http_requests']==3 and not r['attempts'] and r['input_tokens']==9


def test_driver_exception_preserves_charged_attempt(root,tmp_path):
    from r2.execution import run_one
    from r2.export import export_run
    class Executor:
        def __init__(self,runtime):pass
        def __call__(self,*a):raise RuntimeError('process failed')
    spec=dict(id='C',arm='C',kernel='gemm',size='MEDIUM',seed=5,max_http_requests=3,max_candidate_attempts=4)
    end=run_one(spec,tmp_path,SimpleNamespace(root_state=root),lambda _:dict(response=proposal(),
        raw_text='raw',usage={'prompt_tokens':10,'completion_tokens':2}),mode='smoke',provenance='synthetic',executor_factory=Executor)
    r=export_run(spec,tmp_path,'smoke')
    assert end['result']=='FAIL' and r['termination']=='INTERRUPTED' and len(r['attempts'])==1
    assert r['attempts'][0]['B'] is None and r['finalizer_status']=='UNKNOWN'


def test_formula_and_algorithm_ast_unchanged():
    import ast,subprocess
    sandbox=Path(__file__).resolve().parents[1];repo=sandbox.parent
    for name,functions in {
        'core.py':['normalize','factors','grid','extents','coverage','instantiate','wire_action','deterministic_proposal'],
        'evaluation.py':['positive','best_of_k','gm','complete_median','number','total','curves','ratio','rate']}.items():
        old=subprocess.check_output(['git','show','15abffb:m3m4-sandbox/r2/'+name],cwd=repo).decode()
        new=(sandbox/'r2'/name).read_text(encoding='utf8')
        def extract(text):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(text).body if isinstance(n,ast.FunctionDef)}
        a,b=extract(old),extract(new)
        for f in functions:assert a[f]==b[f],f


def test_partial_reserved_candidate_is_unknown(tmp_path):
    from r2.export import export_run
    from r2.native import JsonlSink
    spec=dict(id='C',arm='C',kernel='gemm',size='MEDIUM',seed=5,max_http_requests=3,max_candidate_attempts=4)
    sink=JsonlSink(tmp_path/'events.jsonl')
    sink(dict(status='RUN_START',spec=spec,experiment_mode='smoke'))
    sink(dict(status='POST_STARTED'))
    sink(dict(status='CANDIDATE_STARTED',candidate_ordinal=1,http=1))
    r=export_run(spec,tmp_path,'smoke')
    assert r['termination']=='INTERRUPTED' and r['input_tokens'] is None
    assert r['attempts'][0]['g3_status']=='UNKNOWN' and r['attempts'][0]['B'] is None


def test_finalizer_original_failure_receipt_preserved(root,tmp_path):
    from r2.execution import run_one
    from r2.export import export_run
    class E:
        def __init__(self,r):pass
        def finalize(self,*args):
            error=RuntimeError('FINALIZER_FAILED');error.r2_finalizer={'status':'UNCONFIRMED','final_confirmed_speedup':None,'reason':'noise'}
            raise error
    spec=dict(id='B',arm='B',kernel='gemm',size='MEDIUM',seed=5,max_http_requests=3,max_candidate_attempts=4)
    run_one(spec,tmp_path,SimpleNamespace(root_state=root),lambda _:dict(response={'control':'STOP'},raw_text='STOP',
        usage={'prompt_tokens':1,'completion_tokens':1}),mode='smoke',provenance='synthetic',executor_factory=E)
    r=export_run(spec,tmp_path,'smoke')
    assert r['result']=='FAIL' and r['finalizer_status']=='UNCONFIRMED' and r['finalizer_receipt']['reason']=='noise'


def test_cli_plan_cannot_connect_or_compile(monkeypatch,tmp_path,capsys):
    from scripts import run_r2,check_r2_freeze
    monkeypatch.setattr(check_r2_freeze,'verify',lambda:None)
    run_r2.main(['--mode','smoke','--out',str(tmp_path/'new')])
    value=json.loads(capsys.readouterr().out)
    assert value['execute'] is False and len(value['runs'])==8 and not (tmp_path/'new').exists()


def test_execute_mock_smoke_unknown_gate_reaches_export_and_summary(tmp_path,monkeypatch):
    """Exercise CLI orchestration with ALL native/model entry points replaced."""
    from contextlib import nullcontext
    from scripts import run_r2,check_r2_freeze,stage2b1_native_recovery
    from phase2_g import runner,native_runner,messages,stage1d_environment as env
    from r2 import execution
    from r2.native import JsonlSink
    inputs=tmp_path/'inputs';inputs.mkdir()
    for name in ('snapshot','pilot','tokenizer'):(inputs/name).mkdir()
    (inputs/'gpu.json').write_text('{}')
    (inputs/'environment.json').write_text(json.dumps({'libraries':{},'actual_target':{'targets':{}}}))
    monkeypatch.setattr(check_r2_freeze,'verify',lambda:None)
    monkeypatch.setattr(run_r2.sys,'platform','linux')
    monkeypatch.setattr(run_r2.subprocess,'check_output',lambda cmd,**kw:'' if kw.get('text') else b'')
    monkeypatch.setattr(stage2b1_native_recovery,'bootstrap',lambda _:None)
    monkeypatch.setattr(runner,'_exclusive_native_run',lambda _:nullcontext())
    monkeypatch.setattr(env,'flock_check',lambda *a,**kw:{'status':'PASS'})
    monkeypatch.setattr(env,'library_identity',lambda _: {})
    monkeypatch.setattr(env,'environment_check',lambda _:dict(actual_target={'targets':{}},hardware={'actual':{}}))
    monkeypatch.setattr(messages,'load_tokenizer',lambda _:None)
    monkeypatch.setattr(messages,'WindowedPost',lambda **kw:None)
    monkeypatch.setattr(native_runner,'open_native',lambda _:nullcontext(SimpleNamespace(program_description='mock')))
    def fake_run(spec,folder,runtime,post,**kwargs):
        folder.mkdir(parents=True);sink=JsonlSink(folder/'events.jsonl');http=0 if spec['arm']=='D' else 1
        sink(dict(status='RUN_START',spec=spec,experiment_mode='smoke'))
        if http:sink(dict(status='POST_STARTED'))
        sink(dict(status='CONFIRMED',candidate_ordinal=1,http=http,B=1,V=1,E=1,
            physical_cost=dict(g3_binder_calls=1,native_legality_calls=1,native_prefix_replay_steps=1,state_cert_seconds=.1),
            certified_state={'receipt':{'canonical':'P0'}},validation_status='VALID',measurement_status='CONFIRMED',speedup=2.))
        end=dict(status='RUN_END',result='PASS',termination='STOP',search_wall_seconds=1.,
            ledger=dict(http=http,candidates=1,input_tokens=http,output_tokens=http,missing_usage=0),
            finalizer={'status':'PASS','final_confirmed_speedup':2.})
        sink(end);return end
    monkeypatch.setattr(execution,'run_one',fake_run)
    out=tmp_path/'output'
    argv=['--mode','smoke','--execute','--out',str(out),'--receipt-nonce','mock']
    for flag,name in [('snapshot','snapshot'),('pilot','pilot'),('tokenizer','tokenizer'),('gpu-receipt','gpu.json'),('reference-environment','environment.json')]:
        argv+=['--'+flag,str(inputs/name)]
    with pytest.raises(SystemExit,match='UNKNOWN'):run_r2.main(argv)
    assert json.loads((out/'r2-smoke-gate.json').read_bytes())['status']=='UNKNOWN'
    assert json.loads((out/'normalized-evidence.json').read_bytes())['experiment_result']['status']=='FAIL'
    assert json.loads((out/'summary/r2-evaluation.json').read_bytes())['status']=='INCOMPLETE'
    import sys
    from scripts.export_r2 import main as export_check
    monkeypatch.setattr(sys,'argv',['export','--experiment',str(out),'--check'])
    export_check()
