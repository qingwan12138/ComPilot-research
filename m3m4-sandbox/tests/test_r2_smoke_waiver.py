import hashlib
import json
from pathlib import Path
import pytest
from test_r2_wiring import raw_experiment

SMOKE='3663bcd92400a893566cbe38c33d6c5ffaae8941'
HEAD='a'*40
HARDWARE={'boot_id':'same-boot','driver_affinity':[1,3,5,7]}


def save(path,data):
    path.write_bytes(json.dumps(data,sort_keys=True,separators=(',',':')).encode())


def seal(root,manifest):
    from r2.export import export_experiment
    save(root/'normalized-evidence.json',export_experiment(root))
    manifest['smoke_coverage_waiver'].update(
        gate_sha256=hashlib.sha256((root/'r2-smoke-gate.json').read_bytes()).hexdigest(),
        normalized_sha256=hashlib.sha256((root/'normalized-evidence.json').read_bytes()).hexdigest())


@pytest.fixture
def smoke(tmp_path,monkeypatch):
    # Isolate the original Smoke audit; supplement evidence has its own tests.
    from scripts import accept_r2_gemm_supplement as supplement
    monkeypatch.setattr(supplement,'validate_record',lambda *a,**k:dict(status='PASS',sha256='c'*64))
    root=tmp_path/'smoke';root.mkdir();raw_experiment(root,'smoke')
    index=json.loads((root/'experiment.json').read_bytes());old=index['manifest_sha256']
    index.update(commit=SMOKE,provenance='real');save(root/'experiment.json',index)
    save(root/'preflight.json',{'status':'PASS'})
    save(root/'experiment-end.json',dict(status='FAIL',completed_runs=8,error='smoke native coverage UNKNOWN',smoke_gate_status='UNKNOWN'))
    save(root/'r2-smoke-gate.json',dict(status='UNKNOWN',commit=SMOKE,manifest_sha256=old,hardware=HARDWARE,
        native_coverage=False,p_expansion_coverage=False,token_accounting=True,automatic_pilot_start=False))
    manifest={'sha256':'new-manifest','smoke_coverage_waiver':dict(smoke_commit=SMOKE,smoke_manifest_sha256=old)}
    seal(root,manifest);return root,manifest


def validate(smoke,**kwargs):
    from r2.execution import validate_smoke_gate
    root,manifest=smoke
    return validate_smoke_gate(root/'r2-smoke-gate.json',head=HEAD,manifest=manifest,hardware=HARDWARE,
                               allow_unknown=True,reason='Reviewed coverage only',supplement='fixture',**kwargs)


@pytest.mark.parametrize('reason',[None,'',' \n '])
def test_empty_reason_rejected(smoke,reason):
    from r2.execution import validate_smoke_gate
    root,m=smoke
    with pytest.raises(ValueError,match='reason'):
        validate_smoke_gate(root/'r2-smoke-gate.json',head=HEAD,manifest=m,hardware=HARDWARE,allow_unknown=True,reason=reason)


@pytest.mark.parametrize('field,value',[('token_accounting',False),('status','FAIL'),('native_coverage','UNKNOWN')])
def test_only_coverage_is_waivable(smoke,field,value):
    root,m=smoke;p=root/'r2-smoke-gate.json';gate=json.loads(p.read_bytes());gate[field]=value;save(p,gate);seal(root,m)
    with pytest.raises(ValueError):validate(smoke)


def test_wrong_boot_or_tampered_evidence_rejected(smoke):
    root,m=smoke
    from r2.execution import validate_smoke_gate
    with pytest.raises(ValueError,match='hardware'):
        validate_smoke_gate(root/'r2-smoke-gate.json',head=HEAD,manifest=m,hardware={},allow_unknown=True,reason='reviewed',supplement='fixture')
    (root/'normalized-evidence.json').write_bytes(b'{}')
    with pytest.raises(ValueError):validate(smoke)


@pytest.mark.parametrize('failure',['finalizer','infrastructure'])
def test_hidden_failure_not_waived_even_with_updated_fixture_seal(smoke,failure):
    root,m=smoke;folder=next((root/'runs').iterdir());p=folder/'events.jsonl'
    rows=[json.loads(s) for s in p.read_text(encoding='utf8').splitlines()]
    if failure=='finalizer':rows[-1]['finalizer']['status']='FAIL'
    else:
        attempt=next(x for x in rows if x.get('candidate_ordinal')==1)
        target=attempt.get('row',attempt)
        target.update(status='TRANSITION_REJECTED',transition={'steps':[{'compiler_receipt':{'calls':[{'exception':'missing native library'}]}}]})
    p.write_text('\n'.join(json.dumps(x) for x in rows)+'\n',encoding='utf8')
    save(folder/'run-end.json',rows[-1]);seal(root,m)
    with pytest.raises((ValueError,RuntimeError)):validate(smoke)


def test_valid_waiver_written_to_experiment_json(smoke,tmp_path):
    from r2.execution import experiment_record,write
    waiver=validate(smoke)
    record=experiment_record('pilot',HEAD,smoke[1],[],waiver)
    path=tmp_path/'experiment.json';write(path,record);stored=json.loads(path.read_bytes())['smoke_waiver']
    assert stored['smoke_commit']==SMOKE and stored['pilot_commit']==HEAD
    assert stored['original_status']=='UNKNOWN' and stored['waiver_reason']=='Reviewed coverage only'
    assert stored['smoke_gate_sha256']==smoke[1]['smoke_coverage_waiver']['gate_sha256']


def test_waiver_options_only_pilot_and_explicit_reason():
    from r2.execution import validate_waiver_options
    for mode,enabled,reason in [('smoke',True,'reason'),('pilot',True,''),('pilot',False,'reason')]:
        with pytest.raises(ValueError):validate_waiver_options(mode,enabled,reason)
    validate_waiver_options('pilot',True,'reason');validate_waiver_options('smoke',False,None)


def test_default_pass_gate_discipline_unchanged(smoke):
    from r2.execution import validate_smoke_gate
    root,m=smoke;p=root/'r2-smoke-gate.json'
    with pytest.raises(ValueError):validate_smoke_gate(p,head=HEAD,manifest=m,hardware=HARDWARE)
    gate=json.loads(p.read_bytes());gate.update(status='PASS',commit=HEAD,manifest_sha256=m['sha256']);save(p,gate)
    assert validate_smoke_gate(p,head=HEAD,manifest=m,hardware=HARDWARE) is None


def test_frozen_modules_identical_to_smoke_commit():
    import ast,subprocess
    repo=Path(__file__).resolve().parents[2]
    for name in ('core.py','billing.py','evaluation.py','native.py','export.py'):
        path='m3m4-sandbox/r2/'+name
        old=subprocess.check_output(['git','show',SMOKE+':'+path],cwd=repo).decode()
        new=(repo/path).read_text(encoding='utf8')
        assert old.replace('\r\n','\n')==new.replace('\r\n','\n')
        assert ast.dump(ast.parse(old))==ast.dump(ast.parse(new))


def test_waiver_summary_roundtrip_preserves_formulas(tmp_path,monkeypatch):
    import sys
    from r2.export import export_experiment
    from scripts.summarize_r2 import main
    raw_experiment(tmp_path,'pilot')
    waiver=dict(smoke_gate_sha256='b'*64,smoke_commit=SMOKE,pilot_commit=HEAD,original_status='UNKNOWN',waiver_reason='reviewed coverage')
    save(tmp_path/'experiment-end.json',dict(status='PASS',completed_runs=24,smoke_waiver=waiver))
    save(tmp_path/'normalized-evidence.json',export_experiment(tmp_path))
    out=tmp_path/'summary';argv=['summary','--input',str(tmp_path/'normalized-evidence.json'),'--out',str(out)]
    monkeypatch.setattr(sys,'argv',argv);main();monkeypatch.setattr(sys,'argv',argv+['--check']);main()
    report=json.loads((out/'r2-evaluation.json').read_bytes())
    assert report['smoke_waiver']==waiver
    assert report['performance']['C']['gemm']['best_of_3_at30']==2
    assert 'reviewed coverage' in (out/'r2-evaluation.md').read_text(encoding='utf8')
