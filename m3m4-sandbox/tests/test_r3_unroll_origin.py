"""Offline witness regression only; no compiler processes or timing."""
import ast
import json
import math
import re
from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
import pytest

ROOT=Path(__file__).resolve().parents[2]


def functions(path,env):
    tree=ast.parse(path.read_bytes())
    tree.body=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))]
    exec(compile(tree,str(path),'exec'),env)
    return SimpleNamespace(**env)


def coordinates():
    return functions(ROOT/'m3m4-sandbox/r3/vg_unroll_v2/coordinates.py',{'math':math})


@pytest.mark.parametrize('lower',[0,1,-7,20])
@pytest.mark.parametrize('factor',[2,16,64,199])
def test_normalized_unroll_exact_origin(lower,factor):
    c=coordinates()
    change=c.coordinate_change(3,'Unroll',[1],[factor],unroll_lower=lower)
    expected=f'x1-({lower})' if lower else 'x1'
    assert f'floor(({expected})/{factor})' in change
    operand=f'({expected})' if lower else expected
    assert f'({operand} mod {factor})' in change


def test_zero_origin_and_other_primitives_unchanged():
    old=functions(ROOT/'P0.6-final/vg/coordinates.py',{'math':math});new=coordinates()
    assert old.coordinate_change(3,'Unroll',[1],[2])==new.coordinate_change(3,'Unroll',[1],[2],unroll_lower=0)
    for op,axes,factors in [('Tile2D',[0,1],[4,8]),('Tile3D',[0,1,2],[2,4,8]),('Skew',[0,1],[1,1]),('Interchange',[0,1],[]),('Reverse',[1],[])]:
        assert old.coordinate_change(3,op,axes,factors)==new.coordinate_change(3,op,axes,factors)


def test_unknown_unroll_origin_fails_closed():
    c=coordinates()
    with pytest.raises(ValueError):c.coordinate_change(3,'Unroll',[1],[2])
    for bad in [None,True,1.5,'1']:
        with pytest.raises(ValueError):c.coordinate_change(3,'Unroll',[1],[2],unroll_lower=bad)


def test_origin_uses_exact_previous_map_and_axis():
    from r3.vg_unroll_v2 import load_functions
    c=load_functions('coordinates.py',{'math':math})
    calls=[]
    c.__dict__['extrema']=lambda binary,relation,axis:(calls.append((binary,relation,axis)) or {'lower':1,'upper':399})
    assert c.unroll_origin('binary','CERTIFIED PRIOR',1)==1
    assert calls==[('binary','CERTIFIED PRIOR',1)]
    with pytest.raises(ValueError):c.unroll_origin('binary',None,1)
    with pytest.raises(ValueError):c.unroll_origin('binary','IDENTITY',1)


def test_bad_origin_does_not_bypass_proof():
    c=coordinates()
    for i in range(1,399):
        assert ((i-1)//16,(i-1)%16)!=(i//16,i%16)
    # This merely constructs the expectation; native equality remains mandatory.
    source=(ROOT/'m3m4-sandbox/r3/vg_unroll_v2/binding.py').read_text(encoding='utf-8')
    assert 'coordinates.prove(binary,prior,relation,change)' in source
    source=(ROOT/'m3m4-sandbox/r3/vg_unroll_v2/split_proof.py').read_text(encoding='utf-8')
    assert 'coordinates.prove(binary,previous[source],maps[p],change,piece=source in split)' in source
    assert 'if part.returncode:' in source


def recorded():
    return json.loads((Path(__file__).parent/'test_r3_unroll_data.json').read_bytes())


@pytest.mark.parametrize('ordinal,factor',[(3,2),(4,199),(5,16),(6,64)])
def test_real_sealed_unroll_maps(ordinal,factor):
    """Finite coordinate check for recorded bounded maps, NOT a new native run.

    All non-transformed coordinates and their domain clauses are unchanged.
    For the affected axis, check every input point; quotient interval has width
    one integer and residue congruence/range has one integer, proving uniqueness
    for this bounded fixture grammar (reject any unexpected relation format).
    """
    data=recorded();case=next(c for c in data['cases'] if c['candidate_ordinal']==ordinal)
    receipt=case['receipt'];step=receipt['steps'][0]
    assert receipt['status']=='rebind_required' and receipt['calls'][1]['legality'] is True
    prior=data['root']['receipt']['calls'][0]['native_maps']['comp_A_out']
    assert prior=='{ comp_A_out[t4, t5, t6] -> [t = t4, i = t5, j = t6] : 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 }'
    assert data['root']['receipt']['calls'][0]['coordinate_proofs']['comp_A_out']['verified']
    maps=step['native_maps'];full=next(v for v in maps.values() if ' mod ' in v)
    outer,inner=re.search(r'-> \[t = t4, (t\d+), (t\d+), j = t6\]',full).groups()
    conditions=full.split(' : ')[1].removesuffix(' }').split(' and ')
    assert '0 <= t4 <= 99' in conditions and '0 < t6 <= 398' in conditions
    assert f'-{factor} + t5 <= {factor}{outer} < t5' in conditions
    assert f'0 <= {inner} <= {factor-1}' in conditions
    extent=384 if len(maps)==2 else 398
    assert f'0 < t5 <= {extent}' in conditions
    congruence=next(x for x in conditions if ' mod ' in x)
    assert congruence in (f'(1 - t5 + {inner}) mod {factor} = 0',f'(1 + t5 + {inner}) mod {factor} = 0')
    assert len(conditions)==6
    change=coordinates().coordinate_change(3,'Unroll',[1],[factor],unroll_lower=1)
    assert f'floor((x1-(1))/{factor})' in change
    full_domain=set(range(1,extent+1));tail_domain=set()
    for i in full_domain:
        q,r=divmod(i-1,factor)
        assert -factor+i<=factor*q<i and 0<=r<factor
        assert ((1-i+r) if '1 -' in congruence else (1+i+r))%factor==0
    if len(maps)==2:
        tail=next(v for v in maps.values() if ' mod ' not in v)
        assert '-> [t = t4, i = t5, j = t6]' in tail
        assert '385 <= t5 <= 398' in tail and '0 <= t4 <= 99' in tail and '0 < t6 <= 398' in tail
        tail_domain=set(range(385,399))
        proof=step['partition_proofs']['comp_A_out']
        assert proof['disjoint'] and proof['covers_previous_domain']
    assert full_domain.isdisjoint(tail_domain)
    assert full_domain|tail_domain==set(range(1,399))


def test_recorded_illegal_remains_uncertified():
    from phase2_g.state import State
    data=recorded();bad=next(c for c in data['cases'] if c['candidate_ordinal']==1)['receipt']
    assert any(c.get('legality') is False for c in bad['calls'])
    with pytest.raises(ValueError):State.issued('recorded',1,data['root']['tree'],dict(bad,status='CERTIFIED'))


def test_only_expected_coordinate_functions_change():
    allowed={'coordinates.py':{'coordinate_change','unroll_origin'},'binding.py':{'certified'},'split_proof.py':{'certify'}}
    for name,changes in allowed.items():
        def defs(path):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(path.read_bytes()).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
        old=defs(ROOT/'P0.6-final/vg'/name);new=defs(ROOT/'m3m4-sandbox/r3/vg_unroll_v2'/name)
        assert {k for k in set(old)|set(new) if old.get(k)!=new.get(k)}<=changes


@pytest.mark.parametrize('fail',['none','origin','equality'])
def test_normal_binding_calls_origin_then_strict_proof(fail):
    from r3.vg_unroll_v2 import load_functions
    calls=[]
    c=load_functions('coordinates.py',{'math':math})
    def extrema(binary,relation,axis):
        assert relation=='trusted-prior' and axis==0
        calls.append('origin');return dict(lower='UNKNOWN' if fail=='origin' else 1,upper=9)
    def capture(binary,schedule,ranks,evidence):
        evidence['source_computations']={'x':'x'}
        return 'AST',{'x':'actual'}
    def prove(binary,prior,actual,change):
        calls.append('prove');assert prior=='trusted-prior' and '(x0-(1))' in change
        if fail=='equality':raise ValueError('wrong native offset or binding')
    c.__dict__.update(extrema=extrema,capture=capture,prove=prove)
    tree={'comp00':{'x':{'levels':[{'schedule_level':0},{'schedule_level':1}]}}}
    b=load_functions('binding.py',dict(coordinates=c,ast_graph=lambda ast:(None,None,{'x':[]}),checked_tree=lambda *a,**k:deepcopy(tree)))
    e={}
    def run():return b.certified('bin','schedule',None,{}, {'x':['i.outer','i.inner']},{'x':['i']},{'x':'trusted-prior'},'Unroll',[0],[2],{'x'},'AST',e)
    if fail=='none':
        run();assert e['coordinate_proofs']['x']['verified'];assert calls==['origin','prove']
    else:
        with pytest.raises(ValueError):run()
        assert not e['coordinate_proofs'].get('x',{}).get('verified',False)


@pytest.mark.parametrize('fail',['none','partition','equality'])
def test_full_tail_calls_partition_and_both_coordinate_proofs(fail):
    from r3.vg_unroll_v2 import load_functions
    calls=[];c=load_functions('coordinates.py',{'math':math})
    c.__dict__['extrema']=lambda *args:dict(lower=1,upper=399)
    def prove(binary,prior,current,change,piece):
        calls.append((current,change,piece))
        if fail=='equality':raise ValueError('wrong binding')
    c.__dict__['prove']=prove
    node=lambda p,k:dict(node_id=[p,k],role='i'+str(k),members=[p])
    physical={'comp00':{'full':{'levels':[node('full',0),node('full',1)]},'tail':{'levels':[node('tail',0)]}}}
    processes=[]
    def partition(cmd,**kwargs):
        processes.append(cmd);return SimpleNamespace(returncode=int(fail=='partition'))
    s=load_functions('split_proof.py',dict(coordinates=c,deepcopy=deepcopy,subprocess=SimpleNamespace(run=partition),checked_tree=lambda *a:physical))
    evidence={'source_computations':{'full':'x','tail':'x'},'coordinate_proofs':{}}
    def run():return s.certify(Path('bin'),None,{'comp00':['x']},{'x':['outer','inner']},{'x':['i']},{'x':'trusted-prior'},'Unroll',[0],[16],{'x'},'AST',{'full':[0,1],'tail':[0]},{'full':'full-map','tail':'tail-map'},evidence)
    if fail=='none':
        run();assert len(calls)==2 and all(x[2] for x in calls)
        assert '(x0-(1))' in calls[0][1] and calls[1][1]=='{ [x0] -> [x0] }'
        assert evidence['partition_proofs']['x']['disjoint']
    else:
        with pytest.raises(ValueError):run()
    assert processes[0][1]=='--partition'


def test_versioned_factory_has_isolated_globals_and_verified_files():
    from r3.vg_unroll_v2 import clone_binding,verify_manifest
    old=ROOT/'P0.6-final/vg'
    c=functions(old/'coordinates.py',{'math':math,'__file__':str(old/'coordinates.py')})
    s=functions(old/'split_proof.py',{'coordinates':c,'__file__':str(old/'split_proof.py')})
    b=functions(old/'binding.py',{'coordinates':c,'split_proof':s,'__file__':str(old/'binding.py')})
    patched=clone_binding(b)
    assert patched is not b and patched.coordinates is not c and patched.split_proof is not s
    assert patched.certified.__globals__['coordinates'] is patched.coordinates
    assert patched.split_proof.certify.__globals__['coordinates'] is patched.coordinates
    assert patched.bind.__globals__['certified'] is patched.certified
    assert 'unroll_origin' not in c.__dict__
    assert verify_manifest()['version']=='r3.2-unroll-origin-v2'
    assert c.coordinate_change(1,'Unroll',[0],[2])=='{ [x0] -> [floor((x0)/2),(x0 mod 2)] }'


def test_manifest_tamper_fails_closed(tmp_path,monkeypatch):
    import r3.vg_unroll_v2 as v
    import shutil
    for name in ('manifest.json','__init__.py','coordinates.py','binding.py','split_proof.py'):
        shutil.copyfile(v.HERE/name,tmp_path/name)
    (tmp_path/'coordinates.py').write_bytes(b'tampered')
    monkeypatch.setattr(v,'HERE',tmp_path)
    with pytest.raises(ValueError,match='fingerprint'):v.verify_manifest()
