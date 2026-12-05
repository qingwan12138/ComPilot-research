import json
from copy import deepcopy
from types import SimpleNamespace
import pytest
from test_r3_foundations import root


def expand(value):
    def walk(x,trail=()):
        if isinstance(x,dict) and set(x)=={'same_as'}:
            pointer=x['same_as'];assert pointer not in trail
            target=value
            for part in pointer.split('/')[1:]:
                part=part.replace('~1','/').replace('~0','~')
                target=target[int(part)] if isinstance(target,list) else target[part]
            return walk(target,trail+(pointer,))
        if isinstance(x,dict):return {k:walk(v,trail) for k,v in x.items()}
        if isinstance(x,list):return [walk(v,trail) for v in x]
        return x
    return walk(value)


def test_default_sharing_lossless_and_bc_equal():
    from r3.context import compact_view
    row=dict(candidate_ordinal=4,reason='native diagnostic '*40,status='CERTIFICATION_REJECTED')
    base=dict(history=dict(recent_cohorts=[dict(results=[row]*4)]*2),feedback=dict(latest_candidate=row,recent_cohort=[row]*4))
    c=deepcopy(base);c['compiler_semantic_environment']=deepcopy(base)
    short=compact_view(c)
    assert expand(short)==c
    assert {k:v for k,v in short.items() if k!='compiler_semantic_environment'}==compact_view(base)
    assert len(json.dumps(short))<len(json.dumps(c))/2
    assert c['feedback']['latest_candidate']==row


def test_duplicate_history_keeps_state_identities_and_original_measurement():
    from r3.feedback import history_view
    ref=dict(candidate_ordinal=1,state_id='S1',measurement_status='CONFIRMED',speedup=.38)
    history=[dict(parent_state_id='root',cohort_outcomes=[dict(candidate_ordinal=i,state_id='S'+str(i),
        status='CERTIFIED_DUPLICATE',duplicate_of=ref,proposal={'deltas':['comp00.Reverse(L0)']})]) for i in (2,3,4)]
    view=history_view(history);out=view['global_ledger'][0]['outcomes']
    assert len(out)==1 and out[0]['repeat_count']==3 and out[0]['candidate_ordinals']==[2,3,4]
    assert out[0]['candidate_states']=={'2':'S2','3':'S3','4':'S4'}
    assert out[0]['original_candidate_reference']==ref
    assert len(view['recent_cohorts'])==2 and len(history)==3


def runtime_fixture(root,tmp_path,monkeypatch):
    import r3.runtime_v2 as v
    from phase2_g.native_runner import BoundSchedules
    from phase2_g.transition import FrozenBinder,Engine
    revised=SimpleNamespace(bind=lambda *a:(root.receipt['canonical'],root.tree,[],deepcopy(root.receipt['calls']),{}),BindingError=ValueError,
        version=v.VERSION,fingerprint_manifest=v.verify_manifest())
    monkeypatch.setattr(v,'clone_binding',lambda old:revised)
    class Base:
        def __init__(self,args,native,binding,*rest):
            self.schedules=BoundSchedules(binding)
            self.binder=FrozenBinder(self.schedules,SimpleNamespace(),{},root.program)
            self.engine=Engine(self.binder);self.root_state=self.binder.root()
        def write(self,path,value):path.write_text(json.dumps(value))
    return v.runtime_class(Base)(SimpleNamespace(resume=False),SimpleNamespace(run=tmp_path),object())


def test_factory_constructs_root_and_complete_chain(root,tmp_path,monkeypatch):
    import r3.runtime_v2 as v
    r=runtime_fixture(root,tmp_path,monkeypatch)
    assert v.validate_runtime(r)['root_construction_calls'][0]['actions']==0
    assert (tmp_path/'r32-certification-factory.json').is_file()
    r.engine.certify=object()
    with pytest.raises(ValueError,match='chain'):v.validate_runtime(r)


def test_version_string_alone_never_satisfies_factory(root,tmp_path):
    from r3.pilot import make_session,parse_config
    c=parse_config([]);spec=c['runs'][0]
    post=SimpleNamespace(arm='A+G',model='p0-qwen',seed=301,window=8192,reserve=512,temperature=1.,top_p=1.)
    with pytest.raises(ValueError,match='construction'):
        make_session(spec,c,root,SimpleNamespace(certification_version=c['certification']['version']),post,sink=lambda _:None)


def test_live_entry_defaults_offline_and_binds_source():
    from scripts.run_r3_2a import parser
    from r3.pilot import effective_config
    args=parser().parse_args([]);assert not args.execute and not args.pilot_reviewed
    config=effective_config(args)
    for name in ('scripts/run_r3_2a.py','scripts/run_r3_0c_census.py','r3/runtime_v2.py'):
        assert len(config['source_fingerprints'][name])==64


def test_factory_restores_constructor_on_failure(monkeypatch):
    from contextlib import contextmanager
    from phase2_g import native_runner
    from r3.runtime_v2 import open_native_v2
    original=native_runner.NativeRuntime
    @contextmanager
    def failed(args):
        assert native_runner.NativeRuntime is not original
        raise RuntimeError('setup failure')
        yield
    monkeypatch.setattr(native_runner,'open_native',failed)
    with pytest.raises(RuntimeError,match='setup'):
        with open_native_v2(None):pass
    assert native_runner.NativeRuntime is original


def test_default_gate_deduplicates_below_soft_limit():
    from r3.context import enforce_window
    from r3.tokenizer import load
    tok,_=load();assert tok is not None
    v=dict(history={'results':['native error '*30]},feedback={'recent':['native error '*30]})
    v['compiler_semantic_environment']=deepcopy(v)
    messages=[dict(role='user',content='program\n\n'+json.dumps(v))]
    result=enforce_window(dict(payload={'messages':messages},max_model_len=8192,reserved_output_tokens=512),tok)
    assert result['before_tokens']<7168 and result['after_tokens']<result['before_tokens']
    assert expand(json.loads(result['prepared']['payload']['messages'][0]['content'].split('\n\n',1)[1]))==v


def test_archived_real_final_path_zero_post():
    from pathlib import Path
    from r3.replay_final_context import analyze
    r=analyze(Path.home()/'Downloads')
    assert len(r['requests'])==30 and r['HTTP']==r['native_calls']==0
    assert all(row[arm]['after_tokens']<=7680 for row in r['requests'] for arm in ('B','C'))
    assert next(x for x in r['requests'] if x['kernel']=='gemm' and x['http']==6)['state_id']=='S9'
