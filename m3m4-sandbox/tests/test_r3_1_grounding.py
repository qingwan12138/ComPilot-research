import copy
import json
from pathlib import Path
import pytest
from phase2_g.state import State
from r2.core import normalize as frozen_normalize

DATA = Path(__file__).parent / 'test_r3_1_data'
COVARIANCE = ['comp00.Parallelize(L0)', 'comp03.Parallelize(L0)',
    'comp03.Parallelize(L1)', 'comp03.Tile2D(L0,L1,2,2)',
    'comp03.Interchange(L0,L1)', 'comp00.Reverse(L0)',
    'comp03.Reverse(L0)', 'comp03.Reverse(L1)']

def saved(kernel):
    return State.from_dict(json.loads((DATA / (kernel + '.json')).read_bytes()))

def proposal(dsl):
    return dict(control='APPLY_DELTA', base_state_id='S0', state_version=0, deltas=[dsl])

@pytest.mark.parametrize('dsl', COVARIANCE)
def test_covariance_certified_aliases(dsl):
    from r3 import grounding
    s = saved('covariance'); before = s.to_dict()
    with pytest.raises(ValueError):
        frozen_normalize(s, 0, proposal(dsl), enabled=True, expected_base_id=s.state_id)
    result, evidence = grounding.normalize(s, 0, proposal(dsl), enabled=True, expected_base_id=s.state_id)
    assert '@S0.' in result['deltas'][0] and evidence['axis_proofs']
    assert s.to_dict() == before
    for proof in evidence['axis_proofs']:
        assert len(proof['aliases']) > 1 and proof['native_node_id'] and proof['owners']

@pytest.mark.parametrize('kernel', ['fdtd-2d', 'jacobi-2d'])
def test_all_archived_cross_node_rejections_preserved(kernel):
    from r3 import grounding
    s = saved(kernel); count = 0
    for row in json.loads((DATA / (kernel+'-probes.json')).read_bytes()):
        if row['interface']['status'] == 'PASS': continue
        with pytest.raises(ValueError):
            grounding.normalize(s, 0, proposal(row['target']['dsl']), enabled=True, expected_base_id=s.state_id)
        count += 1
    assert count > 0

@pytest.mark.parametrize('mutation', ['node', 'owners', 'ancestor', 'missing'])
def test_unproven_alias_rejected(mutation):
    from r3 import grounding
    s = saved('covariance'); tree = s.tree
    entries = list(tree['comp03'].values()); node = entries[-1]['levels'][1]
    if mutation == 'node': node['node_id'] = ['different', 1]
    elif mutation == 'owners': node['members'] = ['different']
    elif mutation == 'ancestor': entries[-1]['levels'][0]['node_id'] = ['different', 0]
    else: node.pop('node_id')
    # Corrupted input is intentionally not re-issued as a certified state.
    class View:
        def __getattr__(self, key): return getattr(s, key)
    v=View(); v.tree=tree
    with pytest.raises(ValueError):
        grounding.normalize(v, 0, proposal('comp03.Reverse(L1)'), enabled=True, expected_base_id=s.state_id)

def test_stale_explicit_role_and_cross_receiver_rejected():
    from r3 import grounding
    s=saved('covariance')
    for dsl in ('comp00.Reverse(@S99.comp00.j)', 'comp00.Reverse(@S0.comp03.i)'):
        with pytest.raises(ValueError): grounding.normalize(s,0,proposal(dsl),enabled=True,expected_base_id=s.state_id)
