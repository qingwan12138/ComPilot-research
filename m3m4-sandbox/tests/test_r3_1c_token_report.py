"""Report-only context accounting; no native/model execution."""
import pytest
from scripts.validate_r3_1c import context_window

@pytest.mark.parametrize('count,status,remaining',[(7680,'PASS',0),(7681,'FAIL',-1),(7000,'PASS',680),(None,'UNKNOWN',None)])
def test_output_reservation_is_part_of_window(count,status,remaining):
    r=context_window(count,[dict(tokens=count)])
    assert r['status']==status and r['headroom_after_output']==remaining
    assert r['output_reserve']==512 and r['context_limit']==8192

def test_growth_peak_controls_window():
    r=context_window(6000,[dict(tokens=6500),dict(tokens=7800)])
    assert r['status']=='FAIL' and r['max_input_tokens']==7800

def test_missing_growth_does_not_claim_pass():
    assert context_window(6000,[dict(tokens=None)])['status']=='UNKNOWN'
