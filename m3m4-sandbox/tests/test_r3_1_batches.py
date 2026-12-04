from copy import deepcopy
from types import SimpleNamespace
import pytest
from test_r3_foundations import root, parallel_state
from r3.filters import CertifiedFilter

@pytest.mark.parametrize('repeat_last', [False, True])
def test_partial_batch_preserves_changed_result(root, repeat_last):
    parent=parallel_state(root); tree=parent.tree; changed=deepcopy(tree)
    changed['comp01']['C_out']['levels'][1]['role']='changed'
    repeated=dict(action='comp01.Parallelize(L0)', before=tree, after=tree,
                  affected_computations=['C_init','C_out'])
    mutation=dict(action='comp01.Reverse(L1)',before=tree,after=changed,affected_computations=['C_out'])
    if repeat_last:
        # Change a disjoint scope; the later parallel no-op must not erase it.
        mutation['affected_computations']=['unrelated']
        repeated.update(before=changed,after=changed)
    batch=[mutation,repeated] if repeat_last else [repeated,mutation]
    receipt=parent.receipt;receipt['steps']+=batch;receipt['canonical']='changed+repeat'
    child=SimpleNamespace(program=parent.program,state_id='child',base_state_id=parent.state_id,
        prompt_contract=parent.prompt_contract,tree=changed,receipt=receipt,prefix=(*parent.prefix,*(s['action'] for s in batch)))
    f=CertifiedFilter();f.observe(parent);result=f.observe(child)
    assert result is None or result['status']!='CERTIFIED_DUPLICATE'
    assert result and len(result['members'])==2
    assert result['members'][0 if not repeat_last else 1]['repeated'] is True

def test_all_duplicate_members_prove_whole_state(root):
    parent=parallel_state(root);receipt=parent.receipt
    step=deepcopy(receipt['steps'][0]);step['action']='comp01.Parallelize(L0)'
    receipt['steps'] += [step,deepcopy(step)];receipt['canonical']='three parallels'
    child=SimpleNamespace(program=parent.program,state_id='child',base_state_id=parent.state_id,
        prompt_contract=parent.prompt_contract,tree=parent.tree,receipt=receipt,prefix=(*parent.prefix,step['action'],step['action']))
    f=CertifiedFilter();f.observe(parent);r=f.observe(child)
    assert r['status']=='CERTIFIED_DUPLICATE' and len(r['members'])==2

def test_missing_step_state_never_proves_duplicate(root):
    parent=parallel_state(root);receipt=parent.receipt
    receipt['steps'].append(dict(action='comp01.Parallelize(L0)'))
    child=SimpleNamespace(program=parent.program,state_id='child',base_state_id=parent.state_id,
        prompt_contract=parent.prompt_contract,tree=parent.tree,receipt=receipt,prefix=(*parent.prefix,'comp01.Parallelize(L0)'))
    f=CertifiedFilter();f.observe(parent);r=f.observe(child)
    assert r is None or r['status']!='CERTIFIED_DUPLICATE'
