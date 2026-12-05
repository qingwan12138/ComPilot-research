import json
from copy import deepcopy
import pytest
from test_r3_foundations import root
from test_r3_1c import FileBackend,Post,current


def test_effective_cli_config_and_pair_order():
    from r3.pilot import parse_config,config_hash
    c=parse_config([])
    assert len(c['runs'])==24
    assert c['total_limits']=={'http':360,'candidates':720}
    for i in range(12):
        pair=c['runs'][2*i:2*i+2]
        assert [r['arm'] for r in pair]==(['B','C'] if i%2==0 else ['C','B'])
        assert len({(r['seed'],r['operator']) for r in pair})==1
    explicit=parse_config(['--seeds','301','401','501','--operators','gemm','covariance','jacobi-2d','seidel-2d','--arms','B','C','--max-http-requests','15','--max-candidate-attempts','30'])
    assert c==explicit and config_hash(c)==config_hash(explicit)
    other=parse_config(['--seeds','302','401','501'])
    assert config_hash(other)!=config_hash(c)


@pytest.mark.parametrize('key',['runs','model','prompt','certification','history_policy','budgets','seeds','operators','arms'])
def test_hash_binds_all_effective_dimensions(key):
    from r3.pilot import parse_config,config_hash
    c=parse_config([]);changed=deepcopy(c);changed[key]={'tampered':True}
    assert config_hash(c)!=config_hash(changed)


def test_common_prompt_is_identical_for_bc(root,tmp_path):
    from r3.pilot import NeutralPost,NEUTRAL_TEXT
    from phase2_g.messages import WindowedPost,read_bdouble
    from r3.tokenizer import load
    from r3.session import Session
    tok,_=load();assert tok is not None
    prepared=[]
    for enabled in (False,True):
        p=WindowedPost(arm='A+G',program='local fixture',bdouble=read_bdouble(),tokenizer=tok,base_url='unused',model='p0-qwen',seed=301,send=lambda _:None)
        s=Session(root,None,NeutralPost(p),program_id='gemm',cse_enabled=enabled)
        prepared.append(s.post.prepare(s.request(),0))
    b,c=[p['payload']['messages'] for p in prepared]
    assert b[0]==c[0] and b[0]['content'].endswith(NEUTRAL_TEXT)
    assert b[0]['content'].count(NEUTRAL_TEXT)==1
    rb=json.loads(b[1]['content'].split('\n\n',1)[1]);rc=json.loads(c[1]['content'].split('\n\n',1)[1])
    rc.pop('compiler_semantic_environment');assert rb==rc


@pytest.mark.parametrize('action,expected', [({'control':'STOP'},'MODEL_STOP'),(current('comp01.Interchange(L1,L2)'),'HTTP_BUDGET_EXHAUSTED')])
def test_normal_end_preserves_finalizer(root,tmp_path,action,expected):
    from r3.session import Session
    s=Session(root,FileBackend(tmp_path,[.38]),Post([action]),program_id='gemm',http_limit=1)
    r=s.run()
    assert r['stop_reason']==expected and r['finalizer']['status']=='PASS'


def test_batch_stops_on_infrastructure_and_keeps_partial_results():
    from r3.pilot import run_batch,parse_config
    c=parse_config([]);called=[];events=[]
    class Run:
        def run(self):
            if len(called)==3:raise RuntimeError('evidence unavailable')
            return dict(status='PASS',finalizer={'status':'PASS'},http=0,candidates=0,stop_reason='MODEL_STOP')
    def factory(spec,config):called.append(spec['run_id']);return Run()
    with pytest.raises(RuntimeError,match='evidence'):run_batch(c,factory,events.append)
    assert len(called)==3
    assert len([r for r in events if r['status']=='RUN_COMPLETE'])==2
    assert events[-1]['status']=='BATCH_ABORTED'


@pytest.mark.parametrize('reason',['MODEL_STOP','HTTP_BUDGET_EXHAUSTED','CANDIDATE_BUDGET_EXHAUSTED','NO_LEGAL_CANDIDATE','ALL_CANDIDATES_DEGRADED','CONTEXT_BUDGET_EXHAUSTED'])
def test_batch_normal_outcomes_continue_all_24(reason):
    from r3.pilot import run_batch,parse_config
    class Run:
        def run(self):return dict(status='PASS',finalizer={'status':'PASS'},http=0,candidates=0,stop_reason=reason)
    assert len(run_batch(parse_config([]),lambda *args:Run(),lambda _:None))==24


@pytest.mark.parametrize('failure',['INVALID','EVIDENCE_ERROR','ENVIRONMENT_ERROR','FINALIZER_FAILED'])
def test_batch_safety_failures_never_continue(failure):
    from r3.pilot import run_batch,parse_config
    calls=[];events=[]
    class Run:
        def run(self):
            if failure=='FINALIZER_FAILED':return dict(status='PASS',finalizer={'status':'FAIL'})
            raise RuntimeError(failure)
    def factory(*args):calls.append(1);return Run()
    with pytest.raises(RuntimeError):run_batch(parse_config([]),factory,events.append)
    assert len(calls)==1 and events[-1]['status']=='BATCH_ABORTED'


def test_real_session_no_coverage_and_degradation_are_normal(root,tmp_path):
    from r3.session import Session
    for label,speed in [('NO_LEGAL_CANDIDATE',None),('ALL_CANDIDATES_DEGRADED',.38)]:
        s=Session(root,FileBackend(tmp_path/label,[speed]),Post([current('comp01.Interchange(L1,L2)')]),program_id='gemm',http_limit=1)
        result=s.run()
        assert result['status']=='PASS' and label in result['search_outcomes']
        assert result['finalizer']['state']==root.state_id


def test_make_session_binds_budget_prompt_and_arm(root,tmp_path,monkeypatch):
    from r3.pilot import make_session,parse_config,NEUTRAL_TEXT
    from phase2_g.messages import WindowedPost,read_bdouble
    from r3.tokenizer import load
    tok,_=load();config=parse_config([])
    for spec in config['runs'][:2]:
        from test_r3_final_preparation import runtime_fixture
        b=FileBackend(tmp_path,[]);b.runtime=runtime_fixture(root,tmp_path,monkeypatch)
        p=WindowedPost(arm='A+G',program='fixture',bdouble=read_bdouble(),tokenizer=tok,base_url='unused',model='p0-qwen',seed=spec['seed'],send=lambda _:None)
        s=make_session(spec,config,b.runtime.root_state,b,p,sink=lambda _:None)
        assert s.f.budget.http_limit==15 and s.f.budget.candidate_limit==30
        assert s.cse_enabled==(spec['arm']=='C')
        assert s.post.prepare(s.request())['payload']['messages'][0]['content'].endswith(NEUTRAL_TEXT)
        p.seed=999
        with pytest.raises(ValueError,match='transport'):make_session(spec,config,root,b,p,sink=lambda _:None)


def test_cli_cannot_execute_or_select_holdout():
    from r3.pilot import parse_config
    with pytest.raises(SystemExit):parse_config(['--execute'])
    with pytest.raises(SystemExit):parse_config(['--operators','2mm'])


def test_changed_effective_cli_rejected_for_frozen_batch():
    from r3.pilot import require_frozen,parse_config
    with pytest.raises(ValueError,match='differs'):require_frozen(parse_config(['--max-http-requests','14']))


@pytest.mark.parametrize('dependency',['r2/execution.py','phase2_g/controller.py','phase2_g/transition.py','phase2_g/state.py','r2/native.py'])
def test_transitive_safety_dependency_drift_changes_config_hash(monkeypatch,dependency):
    import r3.pilot as p
    original=p.parse_config([]);real_hash=p.file_hash
    assert dependency in original['source_fingerprints']
    monkeypatch.setattr(p,'file_hash',lambda path:'f'*64 if path.as_posix().endswith('/'+dependency) else real_hash(path))
    changed=p.parse_config([])
    assert p.config_hash(changed)!=p.config_hash(original)
    with pytest.raises(ValueError,match='differs'):p.require_frozen(changed)
