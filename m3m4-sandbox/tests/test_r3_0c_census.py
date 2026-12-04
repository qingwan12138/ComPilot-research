import copy
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from test_r3_foundations import root
from scripts import run_r3_0c_census as c


def test_census_native_options_satisfy_frozen_config(tmp_path):
    from m3_search.controller import Config
    options=c.native_args(SimpleNamespace(snapshot=tmp_path/'snap',pilot=tmp_path/'pilot'),'gemm','MEDIUM',tmp_path/'out')
    Config(budget_axis=options.budget_axis,budget_limit=options.budget_limit,context_cap=options.context_cap)
    assert options.budget_limit==1


def test_external_bin_only_exact_sealed_path_and_bytes(tmp_path,monkeypatch):
    binary=tmp_path/'time_kernel';binary.write_bytes(b'sealed')
    rel='P0.5/verify/bin/time_kernel'
    monkeypatch.setattr(c,'approved_external_files',lambda:{rel:dict(path=str(binary),sha256=c.sha(binary))})
    c.check_external_resource(rel,binary)
    with pytest.raises(ValueError):c.check_external_resource('other/time_kernel',binary)
    with pytest.raises(ValueError):c.check_external_resource(rel,tmp_path/'other')
    original=c.sha(binary)
    monkeypatch.setattr(c,'approved_external_files',lambda:{rel:dict(path=str(binary),sha256=original)})
    binary.write_bytes(b'changed')
    with pytest.raises(ValueError,match='fingerprint'):c.check_external_resource(rel,binary)


def test_allowlist_comes_from_reviewed_commit():
    allowed=c.approved_external_files()
    assert len(allowed)==49
    assert allowed['P0.5/verify/bin/time_kernel']['path']=='/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/verify/bin/time_kernel'
    assert all(k.startswith('P0.5/verify/bin/') for k in allowed)


def test_inventory_all_operators_both_sizes_no_fake_source_readiness():
    p=c.inventory(c.REPO)
    assert len(p['cases'])==24
    assert sum(x['split']=='development' for x in p['cases'])==16
    assert {x['kernel'] for x in p['cases']}==set(c.DEVELOPMENT+c.HOLDOUT)
    assert all(x['spec'] and x['generator']['expected_sha256'] for x in p['cases'])
    assert all(x['native_status']=='UNKNOWN' for x in p['cases'])
    assert all((x['generator']['status']=='MISSING')==(not (c.REPO/x['generator']['path']).is_file()) for x in p['cases'])


def test_path_relocation_and_escape(tmp_path):
    assert c.relative_resource('/root/ComPilot-research/feasibility-v1.1/dependencies/a')=='dependencies/a'
    with pytest.raises(ValueError):c.resource(tmp_path,'../escape')
    assert c.resource(tmp_path,'missing')['status']=='MISSING'


def test_plans_deterministic_bounded_and_same_root(root):
    before=root.to_dict();a=c.probe_plan(root)
    assert a==c.probe_plan(root)
    assert set(a)==set(c.OPS)
    for op,entry in a.items():
        assert len(entry['selected'])<=8
        assert entry['total']==len(entry['selected'])+entry['omitted']
        assert all(r['base_state_id']==root.state_id and r['op']==op for r in entry['selected'])
    assert root.to_dict()==before


def test_symbolic_structure_preserved(root):
    tree=root.tree
    next(iter(next(iter(tree.values())).values()))['levels'][0]['upper']='N'
    s=c.structure(tree,{},None)
    assert s['symbolic_or_dynamic_axes']
    assert s['dependence_information']['status']=='UNKNOWN'
    assert s['rectangularity']!='PROVEN_RECTANGULAR'


def test_source_iterator_dependence_not_hidden_by_numeric_extrema(root):
    annotation={'iterators':{'i':{'lower_bound':'0','upper_bound':'100'},
                            'j':{'lower_bound':'0','upper_bound':'i'}}}
    s=c.structure(root.tree,annotation,root.prompt_contract(0))
    assert s['rectangularity']=='ITERATOR_DEPENDENT_NON_RECTANGULAR'
    assert s['annotation_bounds'][1]['upper']=='i'


def test_p_fallback_and_no_mutation(root):
    before=root.to_dict()
    target=next(t for t in c.all_targets(root) if t['op']=='Tile2D' and t['receiver']=='comp01' and t['levels']==[1,2])
    row=c.parameter_domain(root,target)
    assert row['status']=='INSTANTIATED' and row['generated_nonoriginal_count']<=3
    assert root.to_dict()==before
    from phase2_g.state import State
    tree=root.tree
    for block in tree.values():
        for spec in block.values():
            for axis in spec['levels']:axis['upper']='N'
    dynamic=State.issued('dynamic',0,tree,dict(operation='legality',legality=True,isl_ast='mock',schedule=''))
    fallback=c.parameter_domain(dynamic,target)
    assert fallback['status']=='EXPECTED_SAFE_FALLBACK'
    assert fallback['plans'] and fallback['native_parameter_validity']=='UNKNOWN'


@pytest.mark.parametrize('raw,expected',[
    ({'status':'CERTIFIED','calls':[{'operation':'legality','legality':True}]},'NATIVE_CERTIFIED'),
    ({'status':'illegal','calls':[{'operation':'legality','legality':False}]},'NATIVE_LEGALITY_REJECTED'),
    ({'status':'rebind_required','calls':[],'reason':'scope mismatch'},'BINDING_SCOPE_REJECTED'),
    ({'status':'rebind_required','calls':[{'exception':'compiler exited'}]},'RUNTIME_OR_COMPILE_ERROR'),
])
def test_native_classes(raw,expected):
    assert c.classify(raw)==expected


def test_no_false_misrejection_on_legality_only():
    assert c.diagnosis({'status':'REJECTED'}, {'status':'rebind_required','calls':[{'legality':True}]})!='CONFIRMED_INTERFACE_REJECTION'
    assert c.diagnosis({'status':'REJECTED'}, {'status':'CERTIFIED'})=='CONFIRMED_INTERFACE_REJECTION'


def test_probe_keeps_root_and_raw_evidence(root,tmp_path):
    calls=[]
    def binder(base,dsl):
        calls.append((base.state_id,dsl))
        return dict(status='CERTIFIED',calls=[dict(operation='legality',legality=True)],state=base.tree)
    runtime=SimpleNamespace(root_state=root,binder=binder)
    row=c.run_probe(runtime,c.all_targets(root)[0],tmp_path)
    assert row['classification']=='NATIVE_CERTIFIED'
    assert calls[0][0]==root.state_id
    assert json.loads((tmp_path/'native-receipt.json').read_bytes())['status']=='CERTIFIED'


def test_probe_error_preserved(root,tmp_path):
    def bad(*args):raise RuntimeError('native compiler broke')
    r=c.run_probe(SimpleNamespace(root_state=root,binder=bad),c.all_targets(root)[0],tmp_path)
    assert r['classification']=='RUNTIME_OR_COMPILE_ERROR'
    assert 'native compiler broke' in (tmp_path/'error.json').read_text()


def test_foreign_root_target_rejected(root,tmp_path):
    t=c.all_targets(root)[0];t['base_state_id']='other'
    with pytest.raises(ValueError,match='exact ROOT'):
        c.run_probe(SimpleNamespace(root_state=root),t,tmp_path)


def test_p_unexpected_exception_is_not_safe_fallback(root,monkeypatch):
    from r3 import parameters
    def crash(*a,**kw):raise RuntimeError('unexpected parameter crash')
    monkeypatch.setattr(parameters,'instantiate',crash)
    target=next(t for t in c.all_targets(root) if t['op']=='Unroll')
    result=c.parameter_domain(root,target)
    assert result['status']=='EXCEPTION' and 'unexpected parameter crash' in result['error']


def test_default_has_no_native_and_large_default_off(monkeypatch,tmp_path,capsys):
    monkeypatch.setattr(c,'check_frozen',lambda: {})
    monkeypatch.setattr(c,'inventory',lambda *a,**kw: {'cases':[]})
    monkeypatch.setattr(c,'execute',lambda *a: pytest.fail('native called'))
    assert c.main([])==0
    assert c.parser().parse_args([]).large_root is False


def test_output_overlap_and_existing_denied(tmp_path):
    source=tmp_path/'frozen';source.mkdir()
    with pytest.raises(ValueError):c.fresh_output(source/'out',[source])
    with pytest.raises(ValueError):c.fresh_output(tmp_path,[source])
    c.fresh_output(tmp_path/'fresh',[source])


def test_execute_requires_linux(monkeypatch):
    monkeypatch.setattr(c.sys,'platform','win32')
    with pytest.raises(ValueError,match='Linux'):c.require_linux()


@pytest.mark.parametrize('fail', [False,True])
def test_medium_native_binding_and_root_failure_recorded(root,tmp_path,monkeypatch,fail):
    from contextlib import contextmanager
    from phase2_g import native_runner
    timer=tmp_path/'times.jsonl';timer.write_text('{}\n')
    elf=tmp_path/'root.so';elf.write_bytes(b'mock-elf')
    build=SimpleNamespace(path=elf,key=SimpleNamespace(artifact=SimpleNamespace(so_sha256=c.sha(elf))))
    runtime=SimpleNamespace(root_state=root,b=SimpleNamespace(p=SimpleNamespace(annotations={}),server=tmp_path/'server'),
        binder=SimpleNamespace(cost_snapshot=lambda: {}),baseline=(build,{'validation_status':'VALID'},{'measurement_ref':str(timer)}))
    @contextmanager
    def open_mock(args):
        if fail:raise RuntimeError('root compile failed')
        yield runtime
    monkeypatch.setattr(native_runner,'open_native',open_mock)
    monkeypatch.setattr(c,'library_records',lambda p: {})
    monkeypatch.setattr(c,'run_probe',lambda rt,t,f: dict(classification='NATIVE_LEGALITY_REJECTED',target=t))
    args=SimpleNamespace(snapshot=tmp_path/'snap',pilot=tmp_path/'pilot',out=tmp_path)
    row=c.native_case(args,'cholesky','MEDIUM')
    assert row['status']==('FAILED' if fail else 'COMPLETE')
    if fail:assert 'root compile failed' in row['error'] and (tmp_path/'error.json').is_file()
    else:assert row['root']['elf_sha256']==c.sha(elf) and row['probes'] and row['parameters']


def test_large_static_does_not_open_medium_runtime(root,tmp_path,monkeypatch):
    from contextlib import contextmanager
    from phase2_g import native_runner
    monkeypatch.setattr(native_runner,'open_native',lambda a: pytest.fail('LARGE BVE called'))
    @contextmanager
    def fake(args):
        yield SimpleNamespace(root_state=root,b=SimpleNamespace(p=SimpleNamespace(annotations={}),server='s'),
                              binder=SimpleNamespace(cost_snapshot=lambda: {}))
    monkeypatch.setattr(c,'large_root',fake);monkeypatch.setattr(c,'library_records',lambda p: {})
    row=c.native_case(SimpleNamespace(snapshot=tmp_path,pilot=tmp_path,out=tmp_path),'gemm','LARGE')
    assert row['status']=='COMPLETE' and not row['probes'] and not row['parameters']
    assert row['root']['build_verify_timing']=='NOT_REQUESTED_LARGE_STATIC_ONLY'


def test_bundle_follows_verified_directory_link_without_extraction(tmp_path):
    import io,tarfile,hashlib
    blob=b'payload';digest=hashlib.sha256(blob).hexdigest()
    prefix='root/ComPilot-research/feasibility-v1.1/'
    link=prefix+'bin';target='root/other/bin/file';archive=tmp_path/'env.tar.gz'
    with tarfile.open(archive,'w:gz') as tar:
        entry=tarfile.TarInfo(link);entry.type=tarfile.SYMTYPE;entry.linkname='/root/other/bin';tar.addfile(entry)
        entry=tarfile.TarInfo(target);entry.size=len(blob);tar.addfile(entry,io.BytesIO(blob))
    c.write(str(archive)+'.json',dict(archive_sha256=c.sha(archive),allowed_prefixes=['root'],entries={
        link:dict(kind='symlink',target='/root/other/bin'),target:dict(kind='file',sha256=digest)}))
    plan={'cases':[{'resources':{'bin':dict(path='bin/file',expected_sha256=digest)}}]}
    c.bundle_evidence(plan,archive)
    assert plan['cases'][0]['resources']['bin']['environment_bundle']['status']=='VERIFIED'
    assert sorted(p.name for p in tmp_path.iterdir())==['env.tar.gz','env.tar.gz.json']


def test_native_runner_keeps_all_operators_after_worker_failure(monkeypatch,tmp_path):
    class FailedProcess:
        def wait(self,**kwargs):return 1
    monkeypatch.setattr(c.subprocess,'Popen',lambda *a,**k:FailedProcess())
    original=Path.read_text
    monkeypatch.setattr(Path,'read_text',lambda self,*a,**k:'boot' if self.as_posix()=='/proc/sys/kernel/random/boot_id' else original(self,*a,**k))
    plan={'cases':[dict(kernel=k,size='MEDIUM',split='development' if k in c.DEVELOPMENT else 'holdout',generator={'status':'PRESENT'}) for k in c.DEVELOPMENT+c.HOLDOUT]}
    args=SimpleNamespace(out=tmp_path,snapshot=tmp_path/'snap',pilot=tmp_path/'pilot',large_root=False)
    result=c.execute_cases(args,plan,'boot')
    assert len(result['cases'])==12 and result['status']=='COMPLETE_WITH_ERRORS'
    assert all(r['process_exit']==1 for r in result['cases'])
