import copy
from pathlib import Path
from types import SimpleNamespace
import pytest
from test_r3_foundations import root, proposal
from scripts import run_r3_0b_replay as replay


def test_native_options_satisfy_frozen_config_without_search(tmp_path):
    from m3_search.controller import Config
    args=SimpleNamespace(snapshot=tmp_path/'snap',pilot=tmp_path/'pilot')
    options=replay.native_args(args,tmp_path/'out','gemm',17)
    Config(budget_axis=options.budget_axis,budget_limit=options.budget_limit,context_cap=options.context_cap)
    assert options.budget_limit==1  # frozen Stage 2B.1/R1 native adapter convention, no controller


def test_pair_original_same_parent_and_cap(root):
    response=proposal('comp01.Tile2D(L1,L2,10,10)')
    before=root.to_dict();result=replay.instantiate_pair(root,response,0)
    assert len(result['slots'])==8
    assert {s['parent_state_id'] for s in result['slots']}=={root.state_id}
    originals=[s for s in result['slots'] if s['original']]
    assert len(originals)==2 and originals[0]['candidate_id']==originals[1]['candidate_id']
    assert root.to_dict()==before and response==proposal('comp01.Tile2D(L1,L2,10,10)')
    assert result['unique_candidates']<8


def test_finalizer_selection_includes_all_improvements():
    rows={str(i):dict(validation_status='VALID',measurement_status='CONFIRMED',speedup=s) for i,s in enumerate([1.,2.,3.,2.5,.9])}
    slots=[dict(arm='v1',candidate_id=str(i),original=i==0) for i in range(4)]
    slots+=[dict(arm='v2',candidate_id=str(i),original=i==0) for i in (0,4)]
    chosen=replay.confirmation_selection(slots,rows,1.5)
    assert set(chosen)=={'0','1','2','3'}  # original, both winners, every improvement
    assert 'arm_best:v2' in chosen['0']  # original is best in v2, no selection of invalid low candidate


def test_unknown_not_selected_and_no_performance_inference():
    slots=[dict(arm='v1',candidate_id='o',original=True),dict(arm='v1',candidate_id='x',original=False)]
    rows={'o':dict(validation_status='VALID',measurement_status='CONFIRMED',speedup=1),
          'x':dict(status='CERTIFICATION_REJECTED')}
    assert set(replay.confirmation_selection(slots,rows,1))=={'o'}


def test_fresh_output_must_not_overlap_inputs(tmp_path):
    source=tmp_path/'archive';source.mkdir()
    with pytest.raises(ValueError):replay.check_output(source/'new',[source])
    with pytest.raises(ValueError):replay.check_output(source,[source])
    target=tmp_path/'fresh';replay.check_output(target,[source]);target.mkdir()
    with pytest.raises(ValueError):replay.check_output(target,[source])


def test_no_execute_default_and_linux_guard(monkeypatch):
    assert not replay.parser().parse_args([]).execute
    monkeypatch.setattr(replay.sys,'platform','win32')
    with pytest.raises(ValueError,match='Linux'):replay.require_linux()


def test_receipt_seal_rejects_old_timing(tmp_path):
    old=tmp_path/'history';old.mkdir();(old/'times.jsonl').write_text('{}\n')
    out=tmp_path/'current';out.mkdir()
    with pytest.raises(ValueError):replay.evidence_reference(old/'times.jsonl',out)
    p=out/'times.jsonl';p.write_text('{}\n')
    record=replay.evidence_reference(p,out)
    assert record['path']=='times.jsonl' and len(record['sha256'])==64


def test_no_network_fence():
    for event,args in [('socket.connect',()),('socket.getaddrinfo',()),('subprocess.Popen',('ssh',['ssh','host'],None,None))]:
        with pytest.raises(PermissionError):replay.no_network(event,args)


def test_meter_delegates_and_retains_failed_calls(tmp_path):
    def fail(*a,**k):raise RuntimeError('native failed')
    measure=SimpleNamespace(verify=fail,paired=lambda *a:None,read=lambda *a:dict(ms=1))
    runtime=SimpleNamespace(b=SimpleNamespace(compile=lambda *a:'binary',measure=measure))
    with replay.NativeMeter(runtime,tmp_path) as meter:
        meter.phase='candidate'
        assert runtime.b.compile()=='binary'
        with pytest.raises(RuntimeError):measure.verify()
        assert measure.read()=={'ms':1}
    assert measure.verify is fail
    import json
    rows=[json.loads(x) for x in (tmp_path/'physical-calls.jsonl').read_text().splitlines()]
    assert len(rows)==6 and rows[0]['status']=='STARTED' and rows[3]['error'] and rows[5]['raw']==dict(ms=1)


def test_default_main_never_calls_native(monkeypatch,capsys):
    monkeypatch.setattr(replay,'check_code',lambda **k:'commit')
    monkeypatch.setattr(replay,'prepare_plan',lambda a:dict(mode='OFFLINE_PLAN',groups=[]))
    monkeypatch.setattr(replay,'preflight',lambda *a:pytest.fail('native preflight forbidden'))
    assert replay.main([])==0 and 'OFFLINE_PLAN' in capsys.readouterr().out


@pytest.mark.parametrize('failure',['none','compile','finalizer'])
def test_full_cohort_binding_shared_slots_and_raw_files(root,tmp_path,monkeypatch,failure):
    import json
    from contextlib import contextmanager
    from phase2_g import native_runner
    from phase2_g.state import State
    from phase2_g import transition as g
    from r2.native import NativeExecutor
    pair=replay.instantiate_pair(root,proposal('comp01.Tile2D(L1,L2,10,10)'),0)
    group=dict(id='fake/c1',run='fake',cohort='c1',kernel='gemm',seed=17,parent=root.to_dict(),root=root.to_dict(),
        historical_incumbent=root.to_dict(),original_response=proposal('comp01.Tile2D(L1,L2,10,10)'),serial=0,**pair)
    seen=[];confirmed=[];physical=dict(g3_binder_calls=0,native_legality_calls=0,native_prefix_replay_steps=0,state_cert_seconds=0.)
    def apply(base,submission):
        seen.append(base.state_id);physical['g3_binder_calls']+=1
        actions=g._resolve_external(base,submission)
        prefix=[*base.prefix,*(a.render(p) for a,p in actions)]
        child=State.issued(base.program,1,base.tree,dict(operation='legality',legality=True,isl_ast='mock',schedule=str(prefix),canonical=str(prefix)),prefix=prefix,base_state_id=base.state_id)
        return SimpleNamespace(status='CERTIFIED',state=child,receipt=child.receipt)
    measure=SimpleNamespace(verify=lambda *a,**k:dict(status='VALID'),paired=lambda *a,**k:{},read=lambda *a,**k:{})
    runtime=SimpleNamespace(root_state=root,engine=SimpleNamespace(apply=apply,cost_snapshot=lambda:dict(physical)),
        b=SimpleNamespace(seed=17,compile=lambda *a:None,measure=measure),_check_before_use=lambda *a:None)
    def build(state):
        runtime.b.compile();path=tmp_path/('elf-'+replay.digest(list(state.prefix)))
        if failure=='compile' and state.prefix:raise RuntimeError('injected compilation failure')
        path.write_bytes(b'\x7fELF'+str(state.prefix).encode());h=replay.sha(path)
        return SimpleNamespace(path=path,key=SimpleNamespace(artifact=SimpleNamespace(so_sha256=h)),intact=lambda:True)
    def verify(product):measure.verify();return dict(validation_status='VALID')
    def timing(product,v):measure.paired();return dict(measurement_status='CONFIRMED',paired_speedup=1. if product.path.name.endswith(replay.digest([])) else 2.)
    runtime.build=build;runtime.verify=verify;runtime.measure=timing
    @contextmanager
    def opened(args):yield runtime
    def final(self,state,speed,folder):
        confirmed.append(state.state_id)
        if failure=='finalizer':
            error=RuntimeError('FINALIZER_FAILED');error.r2_finalizer={'status':'FAIL'}
            replay.write(folder/'result.json',error.r2_finalizer);raise error
        replay.write(folder/'result.json',dict(status='PASS',final_confirmed_speedup=speed))
        return dict(status='PASS',final_confirmed_speedup=speed)
    monkeypatch.setattr(native_runner,'open_native',opened);monkeypatch.setattr(NativeExecutor,'finalize',final)
    monkeypatch.setattr(replay,'assert_boot',lambda boot:None)
    args=SimpleNamespace(out=tmp_path,snapshot=tmp_path/'snapshot',pilot=tmp_path/'pilot')
    if failure!='none':
        with pytest.raises(RuntimeError):replay.run_cohort(args,group,'boot')
        result=json.loads((tmp_path/'fake-c1/result.json').read_bytes())
        assert result['status']=='FAIL' and result['certification_costs']['g3_binder_calls']>0
        if failure=='compile':
            receipt=json.loads(next(tmp_path.rglob('receipt.json')).read_bytes())
            assert receipt['B']==1 and receipt['certified_state'] and len(seen)==1
        else:assert list(result['finalizers'].values())[0]['result']['status']=='FAIL'
        return
    result=replay.run_cohort(args,group,'boot')
    assert result['status']=='PASS' and len(seen)==pair['unique_candidates']
    assert set(seen)=={root.state_id} and result['shared_slots']==8-pair['unique_candidates']
    assert len(confirmed)==1+pair['unique_candidates']  # parent/incumbent share; every candidate beats parent
    assert len(list(tmp_path.rglob('receipt.json')))==pair['unique_candidates']


@pytest.mark.parametrize('status',['UNCONFIRMED','CONFIRMED'])
def test_valid_measured_best_is_confirmed_even_if_search_unconfirmed(status):
    rows={'o':dict(validation_status='VALID',measurement_status=status,speedup=.7)}
    slots=[dict(arm=a,candidate_id='o',original=True) for a in ('v1','v2')]
    assert set(replay.confirmation_selection(slots,rows,1))=={'o'}
