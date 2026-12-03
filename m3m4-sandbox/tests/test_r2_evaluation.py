"""Synthetic offline evidence only; never invokes search or a native backend."""
from copy import deepcopy
import math
import pytest
from r2.evaluation import best_of_k, summarize, curves


def run(arm='C',kernel='gemm',seed=17,speed=2.):
    return dict(id=f'{kernel}-{seed}-{arm}',arm=arm,kernel=kernel,seed=seed,size='MEDIUM',
        termination='STOP',finalizer_status='PASS',final_confirmed_speedup=speed,
        http_requests=0 if arm=='D' else 2,search_wall_seconds=3.,
        input_tokens=0 if arm=='D' else 10,output_tokens=0 if arm=='D' else 5,
        attempts=[dict(ordinal=1,http=0 if arm=='D' else 1,schedule_id='full-schedule-1',
                      g3_status='CERTIFIED',native_legality='LEGAL',validation_status='VALID',
                      measurement_status='CONFIRMED',speedup=2.,B=1,V=1,E=1,
                      g3_binder_calls=1,native_legality_calls=2,native_prefix_replay_steps=1,state_cert_seconds=.1),
                  dict(ordinal=2,http=0 if arm=='D' else 1,schedule_id='full-schedule-2',
                      g3_status='REJECTED',native_legality='ILLEGAL',validation_status=None,
                      measurement_status=None,speedup=None,B=0,V=0,E=0,
                      g3_binder_calls=1,native_legality_calls=1,native_prefix_replay_steps=1,state_cert_seconds=.2)])


def pilot():
    return [run(a,k,s,float(i+1)*(2 if a=='C' else 1))
            for a in 'ABCD' for k in ('gemm','3mm') for i,s in enumerate((17,41,89))]


def test_general_best_k_exact_subset_distribution():
    assert best_of_k([1,2,9],1)==2
    assert best_of_k([1,2,9],2)==9
    assert best_of_k([1,2,9],3)==9
    with pytest.raises(ValueError):best_of_k([1,2,9],5)


def test_pilot_only_best3_and_median():
    result=summarize(pilot())
    assert result['performance']['C']['gemm']['median_at30']==4
    assert result['performance']['C']['gemm']['best_of_3_at30']==6
    assert result['geomeans']['C']['median_at30']==pytest.approx(4)
    assert 'best_of_5' not in str(result)
    assert result['relative']['C/B']['median_at30']==pytest.approx(2)


def test_dual_curve_and_duplicates_not_free():
    r=run();r['attempts'][1].update(schedule_id='full-schedule-1',measurement_status='CONFIRMED',
        validation_status='VALID',speedup=3.)
    c=curves(r)
    assert c['candidate_attempts'][1]['speedup']==2
    assert c['candidate_attempts'][2]['speedup']==3
    assert c['distinct_schedules'][1]['speedup']==3
    assert c['http_requests'][1]['speedup']==3
    assert c['http_requests'][2]['speedup']==3
    assert c['candidate_attempts'][30]['carried_after_stop'] is True


def test_d_has_no_http_curve():
    assert curves(run('D'))['http_requests'] is None
    r=run('D');r['http_requests']=1
    with pytest.raises(ValueError):curves(r)


def test_failure_is_not_silently_dropped_or_clamped_to_one():
    rows=pilot();rows[0]['finalizer_status']='UNCONFIRMED'
    out=summarize(rows)
    assert out['performance']['A']['gemm']['median_at30'] is None
    assert out['geomeans']['A']['median_at30'] is None
    assert out['relative']['C/A']['median_at30'] is None
    assert out['costs']['A']['input_tokens']==60
    rows=pilot();rows[0]['final_confirmed_speedup']=.5
    assert summarize(rows)['performance']['A']['gemm']['per_seed'][0]['speedup']==.5


def test_incomplete_pilot_and_duplicate_seed_rejected():
    with pytest.raises(ValueError):summarize(pilot()[:-1])
    rows=pilot();rows[-1]=deepcopy(rows[-2])
    with pytest.raises(ValueError):summarize(rows)


def test_costs_and_rates_separate_denominators():
    out=summarize(pilot());c=out['costs']['C']
    assert c['candidate_attempts']==12 and c['B']==6
    assert c['native_legality_calls']==18 and c['state_cert_seconds']==pytest.approx(1.8)
    assert c['total_tokens']==90 and c['search_wall_seconds']==18
    d=out['diagnostics']['C']
    assert d['native_legality_rate']['value']==.5
    assert d['certification_rate']['value']==.5


def test_interrupted_tail_unknown_not_stop_plateau():
    r=run();r['termination']='INTERRUPTED'
    assert curves(r)['candidate_attempts'][3]['speedup'] is None
    assert curves(r)['http_requests'][3]['speedup'] is None


def test_unknown_identity_disables_unique_curve():
    r=run();r['attempts'][1]['schedule_id']=None
    assert curves(r)['distinct_schedules'] is None
    assert curves(r)['candidate_attempts'][2]['speedup']==2


@pytest.mark.parametrize('v',[0,-1,float('nan'),float('inf'),True])
def test_invalid_speedups_refused(v):
    with pytest.raises(ValueError):best_of_k([1,v],1)


def test_missing_cost_not_zero():
    rows=pilot();rows[0]['attempts'][0].pop('B')
    assert summarize(rows)['costs']['A']['B'] is None


def test_best_k_even_weighted_median():
    assert best_of_k([1,2,3,4],2)==3.5


def test_no_future_finalizer_leaks_into_curve():
    r=run(speed=100.)
    assert curves(r)['http_requests'][1]['speedup']==2
    r['attempts'][0]['measurement_status']='UNCONFIRMED'
    assert curves(r)['candidate_attempts'][30]['speedup']==1


def test_historical_max_auxiliary_not_current_best3():
    h=[dict(kernel='gemm',speedup=9.,source='old1'),dict(kernel='gemm',speedup=7.,source='old2')]
    out=summarize(pilot(),h)
    assert out['historical_reference']['max_by_kernel']['gemm']==9
    assert out['performance']['C']['gemm']['best_of_3_at30']==6


@pytest.mark.parametrize('change',[
    lambda r:r.update(http_requests=31),
    lambda r:r['attempts'][1].update(http=0),
    lambda r:r['attempts'][0].update(ordinal=2),
    lambda r:r['attempts'][0].update(validation_status='INVALID')])
def test_malformed_budget_or_confirmation_rejected(change):
    r=run();change(r)
    with pytest.raises(ValueError):curves(r)


def test_budget_end_requires_actual_cap():
    r=run();r['termination']='BUDGET_EXHAUSTED'
    with pytest.raises(ValueError):curves(r)


def test_cli_readonly_check_and_relocation(tmp_path,monkeypatch):
    import json,sys,shutil
    from scripts.summarize_r2 import main
    source=tmp_path/'input.json';source.write_text(json.dumps(dict(mode='synthetic',runs=pilot())),encoding='utf8')
    before=source.read_bytes();out=tmp_path/'result'
    monkeypatch.setattr(sys,'argv',['summary','--input',str(source),'--out',str(out)])
    main()
    assert source.read_bytes()==before
    moved=tmp_path/'moved';moved.mkdir();shutil.copyfile(source,moved/'input.json')
    monkeypatch.setattr(sys,'argv',['summary','--input',str(moved/'input.json'),'--out',str(out),'--check'])
    main()
    report=json.loads((out/'r2-evaluation.json').read_bytes())
    assert report['mode']=='synthetic' and report['costs']['D']['total_tokens']==0


def test_cli_real_requires_evidence(tmp_path,monkeypatch):
    import json,sys
    from scripts.summarize_r2 import main
    source=tmp_path/'input.json';source.write_text(json.dumps(dict(mode='real',runs=pilot())),encoding='utf8')
    monkeypatch.setattr(sys,'argv',['summary','--input',str(source),'--out',str(tmp_path/'out')])
    with pytest.raises(ValueError,match='fingerprints'):main()
    assert not (tmp_path/'out').exists()


def test_cli_detects_tampered_evidence(tmp_path,monkeypatch):
    import json,sys
    from scripts.summarize_r2 import main
    (tmp_path/'raw.jsonl').write_text('tampered',encoding='utf8')
    source=tmp_path/'input.json';source.write_text(json.dumps(dict(mode='real',runs=pilot(),
        evidence=[dict(path='raw.jsonl',sha256='0'*64)])),encoding='utf8')
    monkeypatch.setattr(sys,'argv',['summary','--input',str(source),'--out',str(tmp_path/'out')])
    with pytest.raises(ValueError,match='fingerprint'):main()
