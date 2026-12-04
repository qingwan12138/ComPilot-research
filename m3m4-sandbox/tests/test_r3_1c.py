from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import pytest
from test_r3_foundations import root,parallel_state,proposal
from test_r3_1_evidence import evidence,write,digest
from test_r3_1a1_evidence import seal
from r3.cse import build_cse,compact


def test_serial_is_wire_version_not_depth(root):
    child=parallel_state(root)
    c=build_cse(child,serial=7,program_id='fixture',workload_size='MEDIUM')
    assert child.version==1 and c['identity']['state_version']==7
    assert all(p['coverage']['tested']==0 for p in c['primitives'])


def test_equal_tree_different_program_not_evidence():
    from test_r3_1b_cse import case
    from phase2_g.state import State
    s,r=case('gemm')
    other=State.issued('other-program',s.version,s.tree,s.receipt)
    with pytest.raises(ValueError):build_cse(other,serial=0,program_id='gemm',workload_size='MEDIUM',record=r)


@pytest.mark.parametrize('field,value',[('seed',999),('input_mode','cached')])
def test_verifier_input_binding(tmp_path,field,value):
    rt,artifact,row,_=evidence(tmp_path)
    p=Path(row['validation']['validation_ref']);v=json.loads(p.read_bytes());v[field]=value;write(p,v);seal(row)
    with pytest.raises(RuntimeError):rt.bind(artifact).validate(row)


def test_compact_parameter_counts_and_visible_structure(root):
    c=compact(build_cse(root,serial=0,program_id='fixture',workload_size='MEDIUM'))
    assert c['parameters']['native_parameter_legality']=='UNKNOWN'
    assert 'Unroll(' not in json.dumps(c['parameters'])
    assert 'L0/L1' in json.dumps(c['primitives'])


class FileBackend:
    """Synthetic compiler certificates and file-backed timing, no executables."""
    def __init__(self,path,speeds):self.path=path;self.speeds=iter(speeds);self.rows={};self.parents=[];self.count=0
    def certify(self,parent,p,*,record_receipt):
        from phase2_g.state import State
        from phase2_g.transition import native_submission,resolve_delta
        native=native_submission(parent,p['state_version'],{k:v for k,v in p.items() if k!='control'})
        actions=[a.render(factors) for x in native['deltas'] for a,factors in [resolve_delta(parent,x)]]
        self.parents.append(parent.state_id);self.count+=1
        score=next(self.speeds)
        if score is None:return dict(status='CERTIFICATION_REJECTED')
        tree=deepcopy(parent.tree);prefix=list(parent.prefix)+actions
        canonical=json.dumps(prefix)
        steps=deepcopy(parent.receipt.get('steps',[]))
        for action in actions:steps.append(dict(action=action,before=parent.tree,after=tree,affected_computations=['C_init','C_out']))
        receipt=dict(status='CERTIFIED',canonical=canonical,calls=[dict(operation='legality',legality=True,isl_ast='MOCK ONLY',schedule=canonical)],steps=steps)
        child=State.issued(parent.program,parent.version+1,tree,receipt,prefix=prefix,base_state_id=parent.state_id)
        rt,artifact,row,_=evidence(self.path/str(self.count));m=row['measurement']
        raw=Path(m['measurement_ref']);records=[json.loads(x) for x in raw.read_text().splitlines()]
        for r in records:r['ms']=score if r['arm']=='baseline' else 1.
        raw.write_text('\n'.join(map(json.dumps,records))+'\n')
        noisy=abs(score-1)<=.01;status='UNCONFIRMED' if noisy else 'CONFIRMED'
        m.update(paired_blocks=[[score,1.]]*3,paired_speedup=score,noise_flagged=noisy,measurement_status=status)
        row.update(speedup=score,status=status,measurement_status=status);seal(row)
        self.rows[child.state_id]=(rt,artifact,row)
        return dict(status='CERTIFIED',state=child,physical_cost={'g3_binder_calls':1})
    def build(self,state,*,record_receipt):return self.rows[state.state_id][1]
    def evaluate(self,state,artifact,*,record_receipt):return self.rows[state.state_id][2]
    def contract(self,artifact):return next(rt for rt,a,r in self.rows.values() if a is artifact or a==artifact)
    def finalize(self,state,speedup):return dict(status='PASS',mock=True,state=state.state_id,speedup=speedup)

class Post:
    def __init__(self,actions):self.actions=iter(actions);self.sent=[]
    def prepare(self,request,post_index):
        self.request=deepcopy(request)
        return dict(payload=dict(messages=[dict(role='user',content=json.dumps(request))]),input_tokens=1)
    def send_prepared(self,p):
        self.sent.append(deepcopy(p));action=next(self.actions)
        response=action(self.request) if callable(action) else action
        return dict(status='OK',input_tokens=1,output_tokens=1,response=response)


def current(dsl):return lambda r:proposal(dsl,r['state_version'])

@pytest.mark.parametrize('enabled',[False,True])
def test_cohort_nonfirst_winner_and_wire_serial(root,tmp_path,enabled):
    from r3.session import Session
    backend=FileBackend(tmp_path,[1.2,2.5,1.5,1.4]);post=Post([current('comp01.Tile2D(L1,L2,7,9)'),{'control':'STOP'}]);events=[]
    s=Session(root,backend,post,program_id='gemm',cse_enabled=enabled,sink=events.append)
    s.step();r=s.request()
    assert r['state_id']=='S2' and r['state_version']==2
    assert s.f.manager.states[s.f.manager.active_state].version==1
    assert backend.parents==[root.state_id]*4
    assert s.f.budget.candidates==4 and s.f.budget.http==1
    s.step()
    payload=json.loads(post.sent[-1]['payload']['messages'][0]['content'])
    assert ('compiler_semantic_environment' in payload)==enabled
    assert root.state_id not in json.dumps(post.sent)
    if enabled:assert payload['compiler_semantic_environment']['identity']['state_version']==2
    assert next(i for i,e in enumerate(events) if e['status']=='POST_STARTED')<next(i for i,e in enumerate(events) if e['status']=='CANDIDATE_RESERVED')


def test_unconfirmed_middle_not_hidden_by_last_rejection(root,tmp_path):
    from r3.session import Session
    b=FileBackend(tmp_path,[None,1.,None,None]);s=Session(root,b,Post([current('comp01.Tile2D(L1,L2,7,9)')]),program_id='gemm')
    s.step();r=s.request()
    assert not s.f.stopped and s.f.manager.active_state==root.state_id and not s.f.elf.rows
    assert r['cohort_feedback'][1]['measurement_status']=='UNCONFIRMED'
    assert r['cohort_feedback'][-1]['status']=='CERTIFICATION_REJECTED'
    assert r['compiler_semantic_environment']['feedback']['recent_cohort'][1]['measurement_status']=='UNCONFIRMED'


def test_multistep_rollback_and_explicit_reselect(root,tmp_path):
    from r3.session import Session
    actions=[current('comp01.Tile2D(L1,L2,7,9)'),current('comp01.Interchange(L1,L2)'),current('comp00.Parallelize(L0)'),proposal('comp01.Reverse(L1)',5)]
    b=FileBackend(tmp_path,[1.2,2.5,1.5,1.4,2.49,2.48,3.]);s=Session(root,b,Post(actions),program_id='gemm',candidate_limit=12)
    s.step();assert s.request()['state_id']=='S2'
    s.step();assert s.request()['state_id']=='S5'
    s.step();assert s.request()['state_id']=='S2'
    s.step();assert s.request()['state_id']=='S7' and s.f.manager.scores[s.f.manager.incumbent_state]==3.
    assert s.f.manager.states[s.f.manager.active_state].version==3
    assert all(p['coverage']['tested']==0 for p in __import__('r3.cse',fromlist=['build_cse']).build_cse(s.f.manager.states[s.f.manager.active_state],serial=7,program_id='gemm',workload_size='MEDIUM')['primitives'])


def test_journal_http_reservation_survives_transport_exception(root,tmp_path):
    from r3.session import Session,Journal
    class Broken(Post):
        def send_prepared(self,p):raise OSError('mock transport broke')
    journal=Journal(tmp_path/'events.jsonl');s=Session(root,None,Broken([]),program_id='gemm',sink=journal)
    with pytest.raises(OSError):s.run()
    rows=[json.loads(x) for x in journal.path.read_text().splitlines()]
    assert any(r['status']=='POST_STARTED' for r in rows)
    assert rows[-1]['result']['http']==1 and rows[-1]['result']['candidates']==0
    assert rows[-1]['result']['status']=='FAIL'


@pytest.mark.parametrize('bad',['baseline','candidate',None])
def test_separate_actual_baseline_and_parallel_candidate(tmp_path,bad):
    from r3.evidence import RuntimeContract
    rt,a,row,d=evidence(tmp_path)
    cpus=[4,2,6,0];d['threads']['count']=4;d['affinity']['cpus']=cpus
    d['measurement']['execution']={n:dict(cpus=sorted(cpus) if n=='parallel' else [4],threads=4 if n=='parallel' else 1) for n in ('baseline','serial','parallel')}
    a['parallel']=True;a['key']=replace(a['key'],threads=4,cpu_affinity=tuple(cpus));key=a['key'].digest
    row['validation']['measurement_key']=row['measurement']['measurement_key']=key
    raw=Path(row['measurement']['measurement_ref']);records=[json.loads(x) for x in raw.read_text().splitlines()]
    for r in records:
        parallel=r['arm']=='candidate';r.update(affinity=cpus,configured_threads=4,actual_cpus_after=sorted(cpus) if parallel else [4],actual_threads=4 if parallel else 1)
        if r['arm']==bad:r['actual_threads']=99
    raw.write_text('\n'.join(map(json.dumps,records))+'\n');seal(row)
    write(tmp_path/'runtime.json',d);rt=RuntimeContract(tmp_path,tmp_path/'runtime.json',digest(tmp_path/'runtime.json'))
    if bad:
        with pytest.raises(RuntimeError):rt.bind(a).validate(row)
    else:assert rt.bind(a).validate(row)['speedup']==2.


def test_final_windowedpost_wire_actually_augmented(root,tmp_path):
    from phase2_g.messages import WindowedPost,read_bdouble
    from r3.session import Session
    class Tokenizer:
        def apply_chat_template(self,*args,**kwargs):return [0]*20
    sent=[]
    def send(payload):
        sent.append(payload)
        return dict(choices=[dict(message=dict(content='{"control":"STOP"}'),finish_reason='stop')],usage=dict(prompt_tokens=20,completion_tokens=5))
    post=WindowedPost(arm='A+G',program='mock program',bdouble=read_bdouble(),tokenizer=Tokenizer(),base_url='http://unused',model='mock',seed=101,send=send)
    b=FileBackend(tmp_path,[]);s=Session(root,b,post,program_id='gemm')
    result=s.run()
    assert result['http']==1 and result['candidates']==0
    raw=json.dumps(sent)
    assert 'compiler_semantic_environment' in raw and root.state_id not in raw and 'elf_sha256' not in raw


def test_same_tree_parallel_cannot_inherit_root_metadata():
    from test_r3_1b_cse import case
    root,record=case('gemm');child=parallel_state(root)
    assert child.tree==root.tree
    with pytest.raises(ValueError):build_cse(child,serial=1,program_id='gemm',workload_size='MEDIUM',record=record)
    c=build_cse(child,serial=1,program_id='gemm',workload_size='MEDIUM')
    assert c['access']['dependence_status']=='UNKNOWN' and all(p['coverage']['tested']==0 for p in c['primitives'])


def test_dynamic_tree_is_rebuilt_not_root_snapshot(root):
    from phase2_g.state import State
    s=parallel_state(root);tree=s.tree
    for block in tree.values():
        for spec in block.values():spec['levels'][0]['upper']=100
    receipt=s.receipt;receipt['steps'][-1]['after']=tree
    child=State.issued(s.program,1,tree,receipt,prefix=s.prefix,base_state_id=root.state_id)
    c=build_cse(child,serial=9,program_id='gemm',workload_size='MEDIUM')
    assert c['bounds'][0]['upper']==100 and c['identity']['state_version']==9
    assert all(t['current_interface']['structural_status'] in ('PASS','BINDING_REJECTED') for p in c['primitives'] for t in p['targets'])


@pytest.mark.parametrize('stage,number',[('sentinel',2),('remaining',6)])
def test_smoke_plan_offline_and_budget(stage,number,capsys,monkeypatch):
    from scripts import run_r3_1c as cli
    def forbidden(*a,**k):pytest.fail('dry-run must not inspect network/native/process')
    monkeypatch.setattr(cli.subprocess,'check_output',forbidden)
    cli.main(['--stage',stage]);r=json.loads(capsys.readouterr().out)
    assert len(r['runs'])==number and not r['execute'] and not r['automatic_next_stage']
    assert all(x['max_http_requests']==6 and x['max_candidate_attempts']==12 and x['seed']==101 for x in r['runs'])


def test_tokenizer_missing_does_not_fake_counts(tmp_path):
    from r3.tokenizer import load,count
    tok,info=load(tmp_path/'absent')
    assert tok is None and info['status']=='MISSING' and count(tok,[]) is None


def test_tokenizer_bad_hash_rejected(tmp_path):
    from r3.tokenizer import load,FILES
    for name in FILES:(tmp_path/name).write_bytes(b'not-real-tokenizer')
    with pytest.raises(ValueError):load(tmp_path)


def test_candidate_predebit_and_exception_cost_durable(root,tmp_path):
    from r3.session import Session,Journal
    class Broken(FileBackend):
        def evaluate(self,state,artifact,*,record_receipt):
            record_receipt(dict(V=1,E=0));record_receipt(dict(V=1,E=1));raise RuntimeError('mock timing interrupted')
    sink=Journal(tmp_path/'journal.jsonl');b=Broken(tmp_path,[2.]);s=Session(root,b,Post([current('comp00.Parallelize(L0)')]),program_id='gemm',sink=sink)
    with pytest.raises(RuntimeError):s.run()
    rows=[json.loads(x) for x in sink.path.read_text().splitlines()]
    end=next(r for r in rows if r['status']=='CANDIDATE_FINISHED')['result']
    assert end['B']==end['V']==end['E']==1 and s.f.budget.candidates==1
    assert any(r['status']=='PHASE_RECEIPT' and r['receipt'].get('E')==1 for r in rows)


def test_internal_depth_in_native_history_never_enters_wire(root):
    from r3.session import Session
    s=Session(root,None,None,program_id='gemm');child=parallel_state(root)
    s.f.manager.observe(root.state_id,child,2.,changed=True);s.f.serials[child.state_id]=7
    s.f.history.append(dict(parent_state_id=root.state_id,response=proposal('comp00.Parallelize(L0)'),status='CERTIFIED',
        transition=dict(base_state_id=root.state_id,state_version=99,compiler_receipt=dict(state_version=99))))
    r=s.request();assert r['state_version']==7
    text=json.dumps(r)
    assert '"state_version": 99' not in text and 'compiler_receipt' not in text


def test_native_certification_uses_depth_internally_and_preserves_exception_cost(root):
    from types import SimpleNamespace
    from r3.native import NativeBackend
    from r3.grounding import normalize
    parent=parallel_state(root);response,_=normalize(parent,7,proposal('comp01.Reverse(L1)',7),enabled=True,expected_base_id=parent.state_id)
    seen=[];receipts=[]
    class Engine:
        calls=0
        def cost_snapshot(self):return dict(g3_binder_calls=self.calls,native_legality_calls=self.calls,native_prefix_replay_steps=self.calls,state_cert_seconds=float(self.calls))
        def apply(self,base,p):
            seen.append(p);self.calls+=1;raise RuntimeError('mock native failure')
    backend=object.__new__(NativeBackend);backend.runtime=SimpleNamespace(engine=Engine())
    with pytest.raises(RuntimeError):backend.certify(parent,response,record_receipt=receipts.append)
    assert seen[0]['state_version']==parent.version==1
    assert receipts[-1]['physical_cost']['g3_binder_calls']==1


def test_budget_truncates_expansion_and_never_posts_after_exhaustion(root,tmp_path):
    from r3.session import Session
    b=FileBackend(tmp_path,[None,None,None]);post=Post([current('comp01.Tile2D(L1,L2,7,9)')]);s=Session(root,b,post,program_id='gemm',candidate_limit=3)
    result=s.run()
    assert result['candidates']==3 and result['http']==1 and len(b.parents)==3
    assert len(post.sent)==1
