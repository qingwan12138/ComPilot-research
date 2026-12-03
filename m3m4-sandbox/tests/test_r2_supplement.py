import pytest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def test_pure_waiver_no_longer_admits():
    from r2.execution import validate_smoke_gate
    with pytest.raises(ValueError, match='supplement'):
        validate_smoke_gate('unused', head='new', manifest={}, hardware={},
                            allow_unknown=True, reason='reviewed')


def test_fixed_inputs_and_no_transport():
    from scripts.accept_r2_gemm_supplement import fixed_proposal, FIXED_A
    assert FIXED_A == '<schedule>comp00.Parallelize(L0)</schedule>'
    assert fixed_proposal(2, 'tile') == dict(control='APPLY_DELTA', base_state_id='S2',
        state_version=2, deltas=['comp01.Tile2D(L1,L2,8,16)'])


@pytest.mark.parametrize('field,value', [('status','FAIL'),('http_requests',1),
    ('excluded_from_performance_statistics',False)])
def test_supplement_rejects_bad_envelope(field,value):
    from scripts.accept_r2_gemm_supplement import validate_envelope
    row=dict(status='PASS',http_requests=0,excluded_from_performance_statistics=True,
             automatic_pilot_start=False,cases=[])
    row[field]=value
    with pytest.raises(ValueError):validate_envelope(row)
