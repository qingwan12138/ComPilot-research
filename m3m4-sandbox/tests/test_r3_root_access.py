from copy import deepcopy
from types import SimpleNamespace
import pytest
from test_r3_foundations import root,parallel_state
from r3.root_access import RootAccess
from r3.session import Session
from r3.cse import build_cse,compact,detailed


def inputs(root):
    ids={r:list(b) for r,b in root.tree.items()}
    ann={'computations':{n:dict(accesses=[dict(buffer_id=1,access_str='A[i,j]')],write_buffer_id=2,write_access_relation='C[i,j]',comp_is_reduction=False) for b in root.tree.values() for n in b}}
    program=dict(ids=ids,annotations=ann,renamed_loops={'a':'i'},nest='mock nest',tree='mock tree',source='/frozen/generator.cpp')
    key=SimpleNamespace(source='a'*64,execution_contract_fingerprint=root.program)
    provenance=dict(generator=program['source'],generator_sha256=key.source,scope=dict(contract=root.program))
    return program,key,provenance


def test_root_access_has_same_source_compact_and_detail(root):
    p,k,v=inputs(root);a=RootAccess.bind(root,p,k,v,root.to_dict())
    assert a.audit['status']=='BOUND'
    s=Session(root,None,None,program_id='gemm',root_access=a)
    c=s.request()['compiler_semantic_environment']
    assert c['access']['expressions'] and c['access']['dependence_status']=='ACCESS_METADATA_ONLY'
    assert c['access']['proven_dependences']=='UNKNOWN'
    assert all(row[2] for row in c['receivers']['rows'])
    full=build_cse(root,serial=0,program_id='gemm',workload_size='MEDIUM',record=a.record_for(root))
    assert detailed(full,'access','C_init')['metadata']['write_buffer_id']==2
    assert all(p['coverage']['tested']==0 for p in full['primitives'])

@pytest.mark.parametrize('fault',['source','hash','program','certificate','ids','annotations'])
def test_mismatched_source_rejected_to_unknown(root,fault):
    p,k,v=inputs(root);saved=root.to_dict()
    if fault=='source':p['source']='/wrong.cpp'
    elif fault=='hash':v['generator_sha256']='b'*64
    elif fault=='program':k.execution_contract_fingerprint='other'
    elif fault=='certificate':saved=parallel_state(root).to_dict()
    elif fault=='ids':p['ids']={}
    else:p['annotations']['computations']={}
    a=RootAccess.bind(root,p,k,v,saved)
    assert a.audit['status']=='UNKNOWN' and a.record_for(root) is None
    c=Session(root,None,None,program_id='gemm',root_access=a).request()['compiler_semantic_environment']
    assert c['access']['dependence_status']=='UNKNOWN' and not c['access']['expressions']


def test_same_tree_nonroot_never_reuses_and_off_switch_is_identical(root):
    p,k,v=inputs(root);a=RootAccess.bind(root,p,k,v,root.to_dict());child=parallel_state(root)
    assert child.tree==root.tree and a.record_for(child) is None
    on=Session(root,None,None,program_id='gemm',root_access=a)
    on.f.manager.observe(root.state_id,child,2.,changed=True);on.f.serials[child.state_id]=1
    assert on.request()['compiler_semantic_environment']['access']['dependence_status']=='UNKNOWN'
    b=Session(root,None,None,program_id='gemm',cse_enabled=False,root_access=a)
    assert b.request()==Session(root,None,None,program_id='gemm',cse_enabled=False).request()


def test_member_order_is_not_identity_but_duplicates_are(root):
    p,k,v=inputs(root)
    p['ids']={r:list(reversed(members)) for r,members in p['ids'].items()}
    assert RootAccess.bind(root,p,k,v,root.to_dict()).audit['status']=='BOUND'
    r=next(iter(p['ids']));p['ids'][r].append(p['ids'][r][0])
    assert RootAccess.bind(root,p,k,v,root.to_dict()).audit['status']=='UNKNOWN'


@pytest.mark.parametrize('fault',[None,'source_bytes','annotations','nest','tree','ids','renamed_loops','saved_root'])
def test_live_capture_checks_existing_files_without_native_calls(root,tmp_path,fault):
    import json
    from hashlib import sha256
    p,k,v=inputs(root);source=tmp_path/'generator.cpp';source.write_bytes(b'mock source bytes')
    p['source']=v['generator']=str(source);k.source=v['generator_sha256']=sha256(source.read_bytes()).hexdigest()
    def write(name,data):(tmp_path/name).write_text(json.dumps(data),encoding='utf8')
    write('program.json',p);write('stage1d-native.json',v);write('root-state.json',root.to_dict())
    b=SimpleNamespace(run=tmp_path,src=source,p=SimpleNamespace(annotations=deepcopy(p['annotations']),tree=p['tree']),ids=deepcopy(p['ids']),loop_names=p['renamed_loops'],nest=p['nest'])
    runtime=SimpleNamespace(b=b,root_state=root,baseline=[SimpleNamespace(key=k)],scope=SimpleNamespace(contract=root.program))
    if fault=='source_bytes':source.write_bytes(b'changed source')
    elif fault=='saved_root':write('root-state.json',parallel_state(root).to_dict())
    elif fault is not None:p[fault]='changed';write('program.json',p)
    result=RootAccess.capture(runtime)
    assert result.audit['status']==('UNKNOWN' if fault else 'BOUND')
    assert result.audit['native_probe_count']==0


def test_disabled_cse_does_not_consult_access_source(root):
    class Forbidden:
        def record_for(self,state):pytest.fail('CSE off must not consult metadata')
    a=Session(root,None,None,program_id='gemm',cse_enabled=False,root_access=Forbidden())
    assert a.request()==Session(root,None,None,program_id='gemm',cse_enabled=False).request()
