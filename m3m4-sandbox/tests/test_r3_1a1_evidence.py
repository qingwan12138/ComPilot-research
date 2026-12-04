"""R3.1A.1 receipt-only regressions; no native execution."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import pytest
from test_r3_1_evidence import evidence, digest, write
from test_r3_foundations import root, parallel_state, proposal
from r3.filters import ElfCache
from r3.pipeline import Foundations


def seal(row):
    v=row['validation'];m=row['measurement']
    v['validation_sha256']=digest(v['validation_ref'])
    m['validation_sha256']=v['validation_sha256']
    m['paired_raw_sha256']=digest(m['measurement_ref'])
    write(Path(m['measurement_record_ref']),{k:v for k,v in m.items()
        if k not in ('measurement_record_ref','measurement_record_sha256')})
    m['measurement_record_sha256']=digest(m['measurement_record_ref'])


@pytest.mark.parametrize('fault',['speedup','mad','noise','one_block','two_blocks','checks','one_trial','determinism','scope'])
def test_consistently_rehashed_forgery_rejected(tmp_path,fault):
    runtime,artifact,row,_=evidence(tmp_path);m=row['measurement']
    if fault=='speedup':m['paired_speedup']=row['speedup']=999.
    elif fault=='mad':m['scaled_MAD']=100.
    elif fault=='noise':m['noise_flagged']=True
    elif fault in ('one_block','two_blocks'):
        n=1 if fault=='one_block' else 2
        m['blocks']=n;m['paired_blocks']=m['paired_blocks'][:n]
        p=Path(m['measurement_ref']);p.write_text('\n'.join(p.read_text().splitlines()[:2*n])+'\n')
    else:
        p=Path(row['validation']['validation_ref']);v=json.loads(p.read_text())
        if fault=='checks':v['trials'][0]['checks']={'correct':True}
        elif fault=='one_trial':v['trials']=v['trials'][:1]
        elif fault=='determinism':v['output_sha256'][1][0]='0'*64
        elif fault=='scope':v['buffer_order']=v['buffer_order'][:1]
        write(p,v)
    seal(row)
    with pytest.raises(RuntimeError):runtime.bind(artifact).validate(row)


def test_same_elf_different_kernel_identity_misses(tmp_path):
    runtime,artifact,row,_=evidence(tmp_path);cache=ElfCache()
    old=runtime.bind(artifact);cache.store(artifact['elf_sha256'],old,'old',row)
    key=artifact['key'];fields=key.kernel.__dataclass_fields__
    name=next(n for n in fields if getattr(key.kernel,n)=='b'*64)
    new=runtime.bind(dict(artifact,key=replace(key,kernel=replace(key.kernel,**{name:'e'*64}))))
    assert new.native_key.digest!=old.native_key.digest
    assert cache.lookup(artifact['elf_sha256'],new,'new') is None


def test_normal_unconfirmed_continues_without_state_or_cache_changes(root,tmp_path):
    runtime,artifact,row,_=evidence(tmp_path);m=row['measurement']
    p=Path(m['measurement_ref']);records=[json.loads(x) for x in p.read_text().splitlines()]
    for r in records:r['ms']=1.
    p.write_text('\n'.join(map(json.dumps,records))+'\n')
    m.update(paired_blocks=[[1.,1.]]*3,paired_speedup=1.,noise_flagged=True,measurement_status='UNCONFIRMED')
    row.update(status='UNCONFIRMED',measurement_status='UNCONFIRMED',speedup=1.)
    seal(row);f=Foundations(root)
    before=(f.manager.active_state,f.manager.incumbent_state,deepcopy(f.manager.scores))
    rows=f.process(proposal('comp00.Parallelize(L0)'),
        certify=lambda *a:dict(status='CERTIFIED',state=parallel_state(root)),
        build=lambda *a:artifact,evaluate=lambda *a:row,contract=runtime)
    assert not f.stopped and not f.elf.rows
    assert (f.manager.active_state,f.manager.incumbent_state,f.manager.scores)==before
    assert f.budget.candidates==1 and rows[0]['B']==rows[0]['V']==rows[0]['E']==1
    assert f.history[-1]['measurement_status']=='UNCONFIRMED'
    assert 'UNCONFIRMED' in json.dumps(f.request())


@pytest.mark.parametrize('name',['gemm','3mm','atax','covariance','jacobi2d','fdtd_2d','seidel2d','cholesky'])
def test_frozen_development_verifier_receipts(name):
    from r3.evidence import validate_numerical_receipt
    folder=Path(__file__).resolve().parents[2]/'P0.5/verify/raw'
    receipt=json.loads((folder/f'function_{name}_MEDIUM.json').read_text())
    validate_numerical_receipt(receipt)
    broken=deepcopy(receipt);broken['trials'][1]['checks'].pop(next(iter(broken['trials'][1]['checks'])))
    with pytest.raises(RuntimeError):validate_numerical_receipt(broken)


@pytest.mark.parametrize('ratios',[[2.,2.1,1.9],[1.,1.2,.8],[1.01,1.01,1.01],[1.02,1.02,1.02]])
def test_stats_match_frozen_summarize(tmp_path,ratios):
    import ast
    import statistics
    runtime,artifact,row,_=evidence(tmp_path);m=row['measurement']
    p=Path(m['measurement_ref']);records=[json.loads(x) for x in p.read_text().splitlines()]
    for r in records:r['ms']=ratios[r['block']] if r['arm']=='baseline' else 1.
    # Execute only the pure frozen summarize function, never import native modules.
    source=Path(__file__).resolve().parents[2]/'P0.5/evaluator/measure.py'
    fn=next(n for n in ast.parse(source.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='summarize')
    ns={'statistics':statistics};exec(compile(ast.Module(body=[fn],type_ignores=[]),str(source),'exec'),ns)
    summary=ns['summarize'](records)
    noisy=abs(summary['paired_speedup']-1)<=max(.01,2*summary['scaled_MAD'])
    status='UNCONFIRMED' if noisy else 'CONFIRMED'
    p.write_text('\n'.join(map(json.dumps,records))+'\n')
    m.update(summary,paired_blocks=[[x,1.] for x in ratios],noise_flagged=noisy,measurement_status=status)
    row.update(speedup=summary['paired_speedup'],status=status,measurement_status=status);seal(row)
    runtime.bind(artifact).validate(row)
    cache=ElfCache();cache.store(artifact['elf_sha256'],runtime.bind(artifact),'candidate',row)
    assert bool(cache.rows)==(not noisy)
