"""File-backed doubles only: never compile, execute binaries or contact a model."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import pytest
from m3_search.keys import ArtifactCacheKey, KernelCodeKey, MeasurementCacheKey
from r3.filters import ElfCache
from test_r3_foundations import root, parallel_state, proposal

def digest(p): return sha256(Path(p).read_bytes()).hexdigest()
def write(p, value):
    p.write_text(json.dumps(value), encoding='utf8'); return str(p)

def evidence(tmp_path):
    from r3.evidence import RuntimeContract
    tmp_path.mkdir(parents=True,exist_ok=True)
    elf=tmp_path/'artifact.so';elf.write_bytes(b'\x7fELF-local-fixture')
    verifier=tmp_path/'verifier';verifier.write_bytes(b'verifier')
    ref=tmp_path/'input';ref.write_bytes(b'reference input')
    lib=tmp_path/'lib.so';lib.write_bytes(b'loaded library')
    def file(p):return dict(path=str(p),sha256=digest(p))
    key=MeasurementCacheKey(ArtifactCacheKey(digest(elf)),KernelCodeKey('kernel','b'*64,'c'*64,'d'*64,'EM_X86_64','sysv'),
        'gemm-MEDIUM','source',(2,),'io','cc','llvm','halide','tiralib',('-O3',),'target','execution',1,(0,),'paired','baseline','verify')
    dims=dict(program=dict(workload=key.workload,source=key.source),input=dict(shape=[2],io_contract='io'),
        validation=dict(verification_contract='verify',verifier=file(verifier),reference=file(ref),seed=20261127,input_mode='generated'),
        measurement=dict(protocol='paired',paired_baseline='baseline',execution={n:dict(cpus=[0],threads=1) for n in ('baseline','serial','parallel')}),
        hardware=dict(cpu_model='fixture CPU',architecture='EM_X86_64',abi='sysv',boot_id='boot'),
        libraries=dict(loaded=[file(lib)]),target=dict(compiler='cc',llvm='llvm',halide='halide',tiralib='tiralib',flags=['-O3'],profile='target'),
        affinity=dict(cpus=[0],execution_profile='execution'),threads=dict(count=1))
    manifest=tmp_path/'runtime.json';write(manifest,dims)
    runtime=RuntimeContract(tmp_path,manifest,digest(manifest))
    artifact=dict(parallel=False,B=1,elf_path=str(elf),elf_sha256=digest(elf),key=key)
    validation=json.loads((Path(__file__).resolve().parents[2]/'P0.5/verify/raw/function_gemm_MEDIUM.json').read_text())
    validation['library_sha256']=digest(elf)
    vp=tmp_path/'validation.json';write(vp,validation)
    validation.update(validation_status='VALID',validation_ref=str(vp),validation_sha256=digest(vp),so_sha256=digest(elf),measurement_key=key.digest)
    raw=tmp_path/'times.jsonl';raw.write_text('\n'.join(json.dumps(dict(phase='measured',block=block,arm=arm,ms=ms,
        sha256=digest(elf) if arm=='candidate' else 'baseline',affinity=[0],configured_threads=1,actual_cpus_after=[0],actual_threads=1))
        for block in range(3) for arm,ms in [('baseline',2),('candidate',1)])+'\n')
    measurement=dict(measurement_status='CONFIRMED',measurement_key=key.digest,paired_speedup=2.,scaled_MAD=0.,noise_flagged=False,
        measurement_ref=str(raw),paired_raw_sha256=digest(raw),validation_ref=str(vp),validation_sha256=digest(vp),
        blocks=3,paired_blocks=[[2.,1.]]*3)
    mp=tmp_path/'measurement.json';write(mp,measurement)
    measurement.update(measurement_record_ref=str(mp),measurement_record_sha256=digest(mp))
    row=dict(status='CONFIRMED',validation_status='VALID',measurement_status='CONFIRMED',speedup=2.,V=1,E=1,
        validation=validation,measurement=measurement)
    return runtime,artifact,row,dims

def test_plain_dictionary_cannot_issue_cache_identity():
    assert ElfCache().key('a'*64,{k:'arbitrary' for k in ElfCache.REQUIRED}) is None

def test_real_files_allow_reuse_without_merging_state(tmp_path):
    runtime,artifact,row,_=evidence(tmp_path);bound=runtime.bind(artifact)
    cache=ElfCache();cache.store(artifact['elf_sha256'],bound,'old',row)
    reused=cache.lookup(artifact['elf_sha256'],bound,'new')
    assert reused['state_id']=='new' and reused['reused_from_state']=='old'
    assert reused['V']==reused['E']==0

@pytest.mark.parametrize('fault',['missing_validation','missing_measurement','hash','outside','symlink','key','elf','unconfirmed','speed','raw_empty','forged_record'])
def test_bad_evidence_never_advances_or_caches(root,tmp_path,fault):
    from r3.pipeline import Foundations
    runtime,artifact,row,_=evidence(tmp_path/'run');f=Foundations(root)
    if fault=='missing_validation':Path(row['validation']['validation_ref']).unlink()
    elif fault=='missing_measurement':Path(row['measurement']['measurement_record_ref']).unlink()
    elif fault=='hash':row['validation']['validation_sha256']='0'*64
    elif fault=='outside':
        p=tmp_path/'outside.json';p.write_text('{}');row['validation'].update(validation_ref=str(p),validation_sha256=digest(p))
    elif fault=='symlink':
        p=tmp_path/'outside.json';p.write_text('{}');link=tmp_path/'run/link.json'
        try:link.symlink_to(p)
        except OSError:pytest.skip('symlink privilege unavailable')
        row['validation'].update(validation_ref=str(link),validation_sha256=digest(link))
    elif fault=='key':row['measurement']['measurement_key']='0'*64
    elif fault=='elf':Path(artifact['elf_path']).write_bytes(b'wrong artifact')
    elif fault=='unconfirmed':row['measurement_status']=row['measurement']['measurement_status']='UNCONFIRMED'
    elif fault=='speed':row['speedup']=999
    elif fault=='raw_empty':
        p=Path(row['measurement']['measurement_ref']);p.write_text('');row['measurement']['paired_raw_sha256']=digest(p)
    elif fault=='forged_record':
        p=Path(row['measurement']['measurement_record_ref']);p.write_text('{}');row['measurement']['measurement_record_sha256']=digest(p)
    with pytest.raises(RuntimeError):
        f.process(proposal('comp00.Parallelize(L0)'),certify=lambda *a:dict(status='CERTIFIED',state=parallel_state(root)),
            build=lambda *a:artifact,evaluate=lambda *a:row,contract=runtime)
    assert f.manager.incumbent_state==root.state_id and not f.elf.rows
    assert f.budget.candidates==1

@pytest.mark.parametrize('dimension',['program','input','artifact','validation','measurement','hardware','libraries','target','affinity','threads'])
def test_ten_dimension_mismatch_or_missing_no_reuse(tmp_path,dimension):
    from r3.evidence import RuntimeContract
    runtime,artifact,row,dims=evidence(tmp_path);cache=ElfCache();bound=runtime.bind(artifact)
    cache.store(artifact['elf_sha256'],bound,'old',row)
    if dimension=='artifact':
        Path(artifact['elf_path']).write_bytes(b'changed');assert cache.lookup(artifact['elf_sha256'],bound,'new') is None
    else:
        changed=dict(dims);del changed[dimension];p=tmp_path/'missing.json';write(p,changed)
        with pytest.raises(RuntimeError):RuntimeContract(tmp_path,p,digest(p))
        # Any changed runtime evidence invalidates the previously pinned identity.
        dims[dimension]['changed']=True;write(tmp_path/'runtime.json',dims)
        assert cache.lookup(artifact['elf_sha256'],bound,'new') is None

def test_mutated_cached_raw_receipt_is_not_reused(tmp_path):
    runtime,artifact,row,_=evidence(tmp_path);bound=runtime.bind(artifact);cache=ElfCache()
    cache.store(artifact['elf_sha256'],bound,'old',row)
    Path(row['measurement']['measurement_ref']).write_text('corrupt')
    assert cache.lookup(artifact['elf_sha256'],bound,'new') is None

@pytest.mark.parametrize('dimension', ['program','input','artifact','validation','measurement','hardware','libraries','target','affinity','threads'])
def test_valid_distinct_runtime_contract_cannot_reuse(tmp_path,dimension):
    from copy import deepcopy
    from r3.evidence import RuntimeContract
    runtime,artifact,row,dims=evidence(tmp_path);old=runtime.bind(artifact);cache=ElfCache()
    cache.store(artifact['elf_sha256'],old,'old',row);new=deepcopy(dims);build=dict(artifact);key=artifact['key']
    if dimension=='program':new['program']['workload']='different';key=replace(key,workload='different')
    elif dimension=='input':new['input']['shape']=[3];key=replace(key,shape=(3,))
    elif dimension=='artifact':
        p=tmp_path/'other.so';p.write_bytes(b'\x7fELF-other');build.update(elf_path=str(p),elf_sha256=digest(p));key=replace(key,artifact=ArtifactCacheKey(digest(p)))
    elif dimension=='validation':new['validation']['verification_contract']='different';key=replace(key,verification_contract='different')
    elif dimension=='measurement':new['measurement']['protocol']='different';key=replace(key,measurement_protocol='different')
    elif dimension=='hardware':new['hardware']['boot_id']='different'
    elif dimension=='libraries':
        p=tmp_path/'otherlib.so';p.write_bytes(b'other');new['libraries']['loaded']=[dict(path=str(p),sha256=digest(p))]
    elif dimension=='target':new['target']['flags']=['-O2'];key=replace(key,compile_options=('-O2',))
    elif dimension=='affinity':new['affinity']['cpus']=[1];new['measurement']['execution']['parallel']['cpus']=[1];key=replace(key,cpu_affinity=(1,))
    elif dimension=='threads':new['threads']['count']=2;new['measurement']['execution']['parallel']['threads']=2;key=replace(key,threads=2)
    build['key']=key;p=tmp_path/'other-runtime.json';write(p,new);other=RuntimeContract(tmp_path,p,digest(p)).bind(build)
    assert cache.lookup(build['elf_sha256'],other,'new') is None

@pytest.mark.parametrize('field', ['paired_blocks','affinity','configured_threads','sha256'])
def test_hash_consistent_but_forged_timing_rejected(tmp_path,field):
    runtime,artifact,row,_=evidence(tmp_path);m=row['measurement'];p=Path(m['measurement_ref'])
    rows=[json.loads(x) for x in p.read_text().splitlines()]
    if field=='paired_blocks':m['paired_blocks']=[[9.,8.]]
    else:rows[-1][field]={'affinity':[1],'configured_threads':4,'sha256':'0'*64}[field]
    p.write_text('\n'.join(map(json.dumps,rows))+'\n');m['paired_raw_sha256']=digest(p)
    record={k:v for k,v in m.items() if k not in ('measurement_record_ref','measurement_record_sha256')}
    write(Path(m['measurement_record_ref']),record);m['measurement_record_sha256']=digest(m['measurement_record_ref'])
    with pytest.raises(RuntimeError):runtime.bind(artifact).validate(row)
