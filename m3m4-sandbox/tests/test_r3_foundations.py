import copy
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from r2.core import Budget, Exhausted
from r3.parameters import domain, coverage, instantiate
from r3.state import StateManager
from r3.filters import ElfCache, parallel_noop
from r3.prompt import payload_bytes

@pytest.mark.parametrize('bounds', [(220,), (240,220), (24,22,10), (2,), (2,3)])
def test_domain_priority_and_exclusions(bounds):
    rows=domain(bounds)
    assert not any(p==bounds for _,p in rows)
    assert [tier for tier,_ in rows]==sorted(tier for tier,_ in rows)
    assert len(rows)==len({p for _,p in rows})
    if len(bounds)>1 and max(bounds)>3:
        assert any(any(a==b for a,b in zip(p,bounds)) for _,p in rows)
    picks=coverage(bounds,tuple(2 for _ in bounds))
    assert len(picks)<=4 and picks[0]==tuple(2 for _ in bounds)
    assert picks==coverage(bounds,tuple(2 for _ in bounds))

def test_original_full_extent_retained_but_never_generated():
    assert coverage((12,), (12,))[0]==(12,)
    assert coverage((12,10),(12,10))[0]==(12,10)
    assert (12,) not in coverage((12,),(3,))[1:]

def state(name): return SimpleNamespace(state_id=name)

def test_severe_retained_explicit_exploration_is_bounded():
    m=StateManager(state('root'))
    assert m.observe('root',state('slow'),.5,changed=True)['decision']=='SEVERE_RETAINED'
    assert m.active_state=='root' and m.incumbent_state=='root'
    m.select('slow',remaining=2)
    m.observe('slow',state('slow2'),.51,changed=True)
    assert m.active_state=='root'  # second exploration depth expires
    with pytest.raises(Exhausted): m.select('slow',remaining=0)
    with pytest.raises(ValueError): m.select('absent',remaining=1)

def test_state_six_classes_and_branch_anchor():
    m=StateManager(state('root'))
    assert m.observe('root',state('fast'),2,changed=True)['decision']=='IMPROVED'
    assert m.incumbent_state=='fast'
    assert m.observe('fast',state('noise'),2,changed=True)['decision']=='EXPLORE_NOISE'
    assert m.observe('noise',state('mild'),1.9,changed=True)['decision']=='ROLLBACK_DEPTH'
    assert m.active_state=='fast'
    m.observe('fast',state('same'),4,changed=False)
    assert m.active_state=='fast' and m.incumbent_state=='fast'
    m.observe('fast',state('unknown'),3,changed=True,measurement='UNCONFIRMED')
    assert m.active_state=='fast'
    with pytest.raises(ValueError): m.select('unknown',remaining=1)

def test_elf_contract_and_state_identity_separate():
    c=ElfCache(); contract={k:'v' for k in ElfCache.REQUIRED}
    row=dict(validation_status='VALID',measurement_status='CONFIRMED',speedup=2,measurement={'blocks':[1,2]},evaluation_contract=contract)
    c.store('a'*64,contract,'state1',row)
    reused=c.lookup('a'*64,contract,'state2')
    assert reused['state_id']=='state2' and reused['reused_from_state']=='state1'
    assert c.lookup('a'*64,dict(contract,input='different'),'state3') is None
    assert c.lookup('a'*64,{},'state3') is None
    assert c.lookup('b'*64,contract,'state3') is None

def test_payload_bytes_and_hashes_kept_internal():
    h1='a'*64;h2='b'*64
    p1={'messages':[{'role':'user','content':json.dumps({'parent_id':'state-'+h1,'state_version':0,'elf_sha256':'c'*64,'reason':'failure '+h1})}],'seed':5}
    p2=copy.deepcopy(p1);p2['messages'][0]['content']=p2['messages'][0]['content'].replace(h1,h2)
    b1=payload_bytes(p1,{'state-'+h1:0});b2=payload_bytes(p2,{'state-'+h2:0})
    assert b1==b2 and h1.encode() not in b1 and b'elf_sha256' not in b1
    assert h1 in p1['messages'][0]['content']

@pytest.fixture
def root():
    from phase2_g.state import State
    return State.from_dict(json.loads((Path(__file__).parent/'fixtures/r2-root-state.json').read_bytes()))

def proposal(dsl,serial=0):
    return dict(control='APPLY_DELTA',base_state_id=f'S{serial}',state_version=serial,deltas=[dsl])

def parallel_state(root):
    from phase2_g.state import State
    receipt=dict(status='CERTIFIED',canonical='parallel',calls=[dict(operation='legality',legality=True,isl_ast='mock',schedule='parallel')],
        steps=[dict(action='comp00.Parallelize(L0)',affected_computations=['C_init','C_out'],before=root.tree,after=root.tree)])
    return State.issued(root.program,1,root.tree,receipt,prefix=['comp00.Parallelize(L0)'],base_state_id=root.state_id)

@pytest.mark.parametrize('receiver',['comp00','comp01'])
@pytest.mark.parametrize('token',['L0','@S1.{receiver}.i'])
def test_shared_parallel_proof(root,receiver,token):
    s=parallel_state(root);token=token.format(receiver=receiver)
    hit=parallel_noop(s,proposal(f'{receiver}.Parallelize({token})',1),1)
    assert hit and hit['owners']==['C_init','C_out']
    assert parallel_noop(root,proposal('comp00.Parallelize(L0)'),0)['status']=='UNKNOWN'
    assert parallel_noop(s,proposal('comp01.Parallelize(@S0.comp01.i)',1),1)['status']=='UNKNOWN'
    assert parallel_noop(s,proposal('comp00.Parallelize(L1)',1),1)['status']=='UNKNOWN'

def test_structure_interruption_does_not_guess(root):
    s=parallel_state(root)
    r=s.receipt;r['steps'].append(dict(action='comp01.Reverse(L0)',affected_computations=['C_init','C_out']))
    proxy=SimpleNamespace(tree=s.tree,receipt=r,prompt_contract=s.prompt_contract,state_id=s.state_id)
    assert parallel_noop(proxy,proposal('comp00.Parallelize(L0)',1),1)['status']=='UNKNOWN'

@pytest.mark.parametrize('remaining',[0,1,2,3,4,5])
def test_instantiate_cap_original_and_unknown_fallback(root,remaining):
    from r2.core import normalize
    p,_=normalize(root,0,proposal('comp01.Tile2D(L1,L2,7,9)'),enabled=True,expected_base_id=root.state_id)
    plans,receipt=instantiate(root,0,p,remaining=remaining)
    assert len(plans)==min(4,remaining)
    if remaining: assert plans[0]==p

def test_unknown_bounds_fallback(root,monkeypatch):
    from r3 import parameters
    from r2.core import normalize
    p,_=normalize(root,0,proposal('comp01.Tile2D(L1,L2,7,9)'),enabled=True,expected_base_id=root.state_id)
    def unknown(*args):raise ValueError('unknown/mixed static bounds')
    monkeypatch.setattr(parameters,'extents',unknown)
    plans,r=instantiate(root,0,p,remaining=4)
    assert plans==[p] and r['status']=='FALLBACK_ORIGINAL'

def test_same_parent_and_filtered_attempts_charged(root):
    from r3.pipeline import Foundations
    f=Foundations(root,candidate_limit=4);seen=[]
    def reject(parent,p):seen.append(parent.state_id);return dict(status='CERTIFICATION_REJECTED')
    rows=f.process(proposal('comp01.Tile2D(L1,L2,7,9)'),certify=reject,build=None,evaluate=None,contract={})
    assert len(rows)==4 and seen==[root.state_id]*4 and f.budget.candidates==4
    with pytest.raises(Exhausted):f.process(proposal('comp00.Parallelize(L0)'),certify=reject,build=None,evaluate=None,contract={})

def test_filter_never_calls_backend_and_charges(root):
    from r3.pipeline import Foundations
    f=Foundations(root,candidate_limit=2);s=parallel_state(root)
    f.manager.observe(root.state_id,s,2,changed=True);f.serials[s.state_id]=1
    def forbidden(*args):pytest.fail('no backend after proof')
    for receiver in ('comp00','comp01'):
        rows=f.process(proposal(f'{receiver}.Parallelize(L0)',1),certify=forbidden,build=forbidden,evaluate=forbidden,contract={})
        assert rows[0]['status']=='IDEMPOTENT_SCOPE'
    assert f.budget.candidates==2 and f.manager.active_state==s.state_id

@pytest.mark.parametrize('status',['HOOK_ERROR','ARTIFACT_UNAVAILABLE','INVALID'])
def test_fail_stop(root,status):
    from r3.pipeline import Foundations
    f=Foundations(root)
    with pytest.raises(RuntimeError):
        f.process(proposal('comp00.Parallelize(L0)'),certify=lambda *args:dict(status=status),build=None,evaluate=None,contract={})
    assert f.stopped and f.budget.candidates==1

def test_actual_frozen_first_request_equal_for_distinct_run_identity(root):
    from phase2_g.state import State
    from r3.pipeline import Foundations
    other=State.issued('another-run',0,root.tree,root.receipt)
    a,b=Foundations(root),Foundations(other)
    assert a.bytes({'messages':[{'role':'user','content':json.dumps(a.request())}]})==b.bytes({'messages':[{'role':'user','content':json.dumps(b.request())}]})
    assert root.state_id in json.dumps(a.log)

def test_branch_attempt_limit_includes_severe_and_noop():
    m=StateManager(state('root'));m.observe('root',state('mild'),.95,changed=True)
    m.observe('mild',state('severe'),.4,changed=True)
    assert m.active_state=='root' and m.branch is None

def test_certified_layer_parallel_scope_not_dsl_equality(root):
    from r3.filters import CertifiedFilter
    from phase2_g.state import State
    s=parallel_state(root);receipt=s.receipt
    receipt['steps'].append(dict(receipt['steps'][0],action='comp01.Parallelize(L0)'))
    receipt['canonical']='parallel-twice';receipt['calls'][-1]['schedule']='parallel-twice'
    child=State.issued(s.program,2,s.tree,receipt,prefix=[*s.prefix,'comp01.Parallelize(L0)'],base_state_id=s.state_id)
    f=CertifiedFilter();f.observe(s)
    hit=f.observe(child)
    assert hit and hit['layer']=='CERTIFIED_STATE' and hit['state_id']==child.state_id

def test_pipeline_elf_reuse_keeps_distinct_compiler_states(root):
    from r3.pipeline import Foundations
    from phase2_g.state import State
    f=Foundations(root,candidate_limit=4);certifications=[];builds=[];evaluations=[]
    def certify(parent,p):
        assert parent.state_id==root.state_id
        number=len(certifications);canonical=f'mock-native-{number}'
        child=State.issued(root.program,1,root.tree,dict(operation='legality',legality=True,isl_ast='mock',schedule=canonical),prefix=p['deltas'],base_state_id=root.state_id)
        certifications.append(child.state_id)
        return dict(status='CERTIFIED',state=child)
    def build(child):builds.append(child.state_id);return dict(elf_sha256='a'*64,B=1)
    def evaluate(child,artifact):
        evaluations.append(child.state_id)
        return dict(status='CONFIRMED',validation_status='VALID',measurement_status='CONFIRMED',speedup=2,V=1,E=1,evaluation_contract={k:'fixed' for k in ElfCache.REQUIRED})
    rows=f.process(proposal('comp01.Tile2D(L1,L2,7,9)'),certify=certify,build=build,evaluate=evaluate,contract={k:'fixed' for k in ElfCache.REQUIRED})
    assert len(set(certifications))==4 and len(builds)==4 and len(evaluations)==1
    assert sum(r.get('evaluation_reused',False) for r in rows)==3
    assert len(f.manager.states)==5 and f.budget.candidates==4
    assert f.budget.costs['B']==4 and f.budget.costs['V']==1 and f.budget.costs['E']==1

@pytest.mark.parametrize('value',[.90,.98,1.02,1.021])
def test_frozen_threshold_boundaries(value):
    m=StateManager(state('root'))
    expected={.90:'EXPLORE_MILD',.98:'EXPLORE_NOISE',1.02:'EXPLORE_NOISE',1.021:'IMPROVED'}
    assert m.observe('root',state('x'),value,changed=True)['decision']==expected[value]

@pytest.mark.parametrize('value',[float('nan'),float('inf'),0,-1,None])
def test_invalid_performance_never_advances(value):
    m=StateManager(state('root'));m.observe('root',state('x'),value,changed=True)
    assert m.active_state=='root' and 'x' not in m.scores

def test_unknown_contract_never_cache_invalid_validation():
    c=ElfCache();contract={k:'v' for k in c.REQUIRED}
    c.store('a'*64,contract,'x',dict(validation_status='INVALID',measurement_status='CONFIRMED',speedup=2))
    assert c.lookup('a'*64,contract,'y') is None

def test_advertised_controls_and_rejection_feedback(root):
    from r3.pipeline import Foundations
    f=Foundations(root);s=parallel_state(root)
    f.manager.observe(root.state_id,s,2,changed=True);f.serials[s.state_id]=1
    f.process(proposal('comp01.Parallelize(L0)',1),certify=None,build=None,evaluate=None,contract={})
    assert f.request()['last_outcome']['status']=='IDEMPOTENT_SCOPE'
    f.process({'control':'RESET_ROOT'},certify=None,build=None,evaluate=None,contract={})
    assert f.manager.active_state==root.state_id
    f.process({'control':'REVERT_INCUMBENT'},certify=None,build=None,evaluate=None,contract={})
    assert f.manager.active_state==s.state_id and f.budget.candidates==1

def test_compile_rejection_is_billed_not_infrastructure_failure(root):
    from r3.pipeline import Foundations
    f=Foundations(root)
    rows=f.process(proposal('comp00.Parallelize(L0)'),
        certify=lambda *a:dict(status='CERTIFIED',state=parallel_state(root)),
        build=lambda *a:dict(status='COMPILE_REJECTED',B=1),evaluate=None,contract={})
    assert rows[0]['status']=='COMPILE_REJECTED' and not f.stopped
    assert f.budget.candidates==1 and f.budget.costs['B']==1
