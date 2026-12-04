import json
from pathlib import Path
from copy import deepcopy
import pytest
from phase2_g.state import State
from r3.cse import build_cse, compact, detailed, augment_request, scan, token_count, GROUPS, bind_record
from test_r3_foundations import root, parallel_state

DEV=('gemm','3mm','atax','covariance','jacobi-2d','fdtd-2d','seidel-2d','cholesky')
def case(name):
    x=json.loads((Path(__file__).parent/'test_r3_1b_data'/f'{name}.json').read_bytes())
    state=State.from_dict(x['state']);return state,bind_record(state,x['record'])
def make(name):
    state,record=case(name)
    return build_cse(state,serial=0,program_id=name,workload_size='MEDIUM',record=record)

@pytest.mark.parametrize('name',DEV)
def test_real_root_complete_groups_and_same_source(name):
    c=make(name);assert all(g in c for g in GROUPS)
    assert c['ranking'] is None and c['identity']['analysis_status']=='PARTIAL'
    scan(c);v=compact(c);scan(v)
    assert token_count(v)>0
    for axis in c['axes']:
        assert detailed(c,'axis',axis['axis_id'])==axis
        assert axis['axis_id'] in json.dumps(v)
    assert c['access']['dependence_status']=='ACCESS_METADATA_ONLY'
    assert c['access']['proven_dependences']=='UNKNOWN'

def test_covariance_aliases_share_native_axis():
    c=make('covariance')
    axes=[a for a in c['axes'] if any(x['computation']=='mean_div' for x in a['aliases'])]
    assert len(axes)==1 and {'mean_div','mean_init'} <= {x['computation'] for x in axes[0]['aliases']}
    assert len({json.dumps(a['native_node_id']) for a in c['axes']})==len(c['axes'])

def test_cholesky_nonrectangular_relations_preserved():
    c=make('cholesky');rows=[b for b in c['bounds'] if b['condition'] in ('c3 < c1','c5 < c3')]
    assert len(rows)>=2
    assert all(b['classification']=='ITERATOR_DEPENDENT_NON_RECTANGULAR' and b['dependent_axes'] and b['extent']=='UNKNOWN' for b in rows)
    assert 'c5 < c3' in json.dumps(compact(c))

@pytest.mark.parametrize('field',['recommended_action','best_action','action_priority','optimization_score','next_action','recommendation','ranked_actions','action_score','preferred_transform','suggested_transform','chosen_action'])
def test_decision_field_scan_rejects(field):
    with pytest.raises(ValueError):scan({'nested':{field:None}})

def test_fingerprint_leak_rejected():
    with pytest.raises(ValueError):scan({'value':'state-'+'a'*64})
    with pytest.raises(ValueError):scan({'elf_sha256':'hidden'})

def test_switch_is_pure_and_off_bytes_identical(root):
    from r3.pipeline import Foundations
    f=Foundations(root);base=f.request();before=deepcopy(base)
    c=build_cse(root,serial=0,program_id='fixture',workload_size='MEDIUM')
    assert augment_request(base,cse_enabled=False,cse=c)==base
    on=augment_request(base,cse_enabled=True,cse=c)
    assert on.pop('compiler_semantic_environment')==compact(c) and on==base==before
    assert f.budget.candidates==0 and f.manager.active_state==root.state_id

def test_nonroot_does_not_inherit_root_probes(root):
    child=parallel_state(root)
    c=build_cse(child,serial=1,program_id='fixture',workload_size='MEDIUM')
    assert c['identity']['state_id']=='S1' and c['history']['prefix']
    assert all(p['coverage']['tested']==0 for p in c['primitives'])
    assert c['history']['duplicate_facts']


def test_metadata_for_other_state_rejected():
    state,record=case('gemm');record['semantics']['tree']={}
    with pytest.raises(ValueError):build_cse(state,serial=0,program_id='gemm',workload_size='MEDIUM',record=record)


def test_unknown_access_never_promoted(root):
    c=build_cse(root,serial=0,program_id='fixture',workload_size='MEDIUM')
    assert c['access']['dependence_status']=='UNKNOWN' and c['access']['proven_dependences']=='UNKNOWN'
    assert all(x['read_buffers']=='UNKNOWN' for r in c['receivers'] for x in r['computations'])


def test_inconsistent_native_owners_fail_closed():
    state,_=case('covariance');tree=state.tree
    tree['comp00']['mean_div']['levels'][0]['members']=['mean_div']
    from r3.grounding import axis_proof
    fake=type('Fake',(),{'tree':tree})()
    roles=[r for g in state.prompt_contract(0)['SCOPE_GROUPS'] for r in g['roles'] if r['receiver']=='comp00']
    with pytest.raises(ValueError):axis_proof(fake,roles)


@pytest.mark.parametrize('name',['covariance','cholesky','fdtd-2d','jacobi-2d','seidel-2d'])
def test_access_and_conditions_are_local_detail_not_claims(name):
    c=make(name);before=deepcopy(c)
    for item in c['access']['relations']:
        assert detailed(c,'access',item['computation_id'])==item
    for p in c['primitives']:
        assert detailed(c,'primitive',p['operation'])==p
        assert p['coverage']['tested']+p['coverage']['omitted']==len(p['targets'])
        for t in p['targets']:
            if t['native_binder_status']=='CERTIFIED':assert t['feasibility']=='PROVEN_FEASIBLE'
    v=compact(c);v['identity']['state_id']='changed';assert c==before


def test_nested_string_decision_annotations_rejected():
    with pytest.raises(ValueError):scan({'feedback':json.dumps({'best_action':'Tile2D'})})


def test_bad_switch_and_missing_cse():
    with pytest.raises(ValueError):augment_request({},cse_enabled='false')
    with pytest.raises(ValueError):augment_request({},cse_enabled=True)


def test_conflicting_alias_bounds_not_rectangular():
    state,_=case('covariance');tree=state.tree
    tree['comp00']['mean_div']['levels'][0]['upper']=999
    synthetic=State.issued('fixture',0,tree,dict(operation='legality',legality=True,isl_ast='mock',schedule=''))
    c=build_cse(synthetic,serial=0,program_id='fixture',workload_size='MEDIUM')
    conflicts=[b for b in c['bounds'] if 'conflicting_alias_bounds' in b]
    assert conflicts and all(b['extent']=='UNKNOWN' and b['classification']=='MIXED_OR_UNKNOWN' for b in conflicts)
    assert compact(c)['bounds']['conflicting_alias_bounds']==conflicts


def test_native_label_without_witness_cannot_prove_feasibility():
    state,record=case('gemm');p=next(p for p in record['probes'] if p['raw']['status']=='CERTIFIED')
    p['raw']['calls']=[]
    c=build_cse(state,serial=0,program_id='gemm',workload_size='MEDIUM',record=record)
    t=next(t for op in c['primitives'] for t in op['targets'] if t['dsl']==p['target']['dsl'])
    assert t['feasibility']=='UNKNOWN' and t['native_witness_path']=='UNKNOWN'


def test_frozen_request_serialization_keeps_switch_isolation(root):
    from r3.pipeline import Foundations
    from phase2_g.messages import _serialize_request
    base=Foundations(root).request()
    c=build_cse(root,serial=0,program_id='fixture',workload_size='MEDIUM')
    off=_serialize_request(augment_request(base,cse_enabled=False,cse=c))
    assert off.encode()==_serialize_request(base).encode()
    on=json.loads(_serialize_request(augment_request(base,cse_enabled=True,cse=c)))
    assert on.pop('compiler_semantic_environment')==compact(c) and on==base
