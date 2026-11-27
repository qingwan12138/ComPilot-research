"""Marked MEDIUM backend integration check; excluded from Gate observations."""
from pathlib import Path
import json
import sys
from backend import Backend
from measure import P05, policy, write
from tiralib.tiramisu import Schedule

def run():
    out=P05/'evaluator'/('smoke-MEDIUM-frozen' if '--frozen' in sys.argv else 'smoke-MEDIUM')
    b=Backend('gemm', 11, out)
    try:
        assert [policy(x)[1] for x in (99,100,1000,1001)]==[[11,24,40],[7,11],[7,11],[5,7]]
        if '--native-only' in sys.argv:
            b.current=out
            rec={}
            path=b.compile(Schedule(b.p),rec,'probe')
            assert path.stat().st_size>0
            write(out/'native-build.json',dict(rec,bytes=path.stat().st_size,gc=b.cleanup()))
            return
        rec=b.baseline()
        assert rec['outcome']=='ran',rec
        from compilot_utils import llm_sched_str_to_sched
        schedule=llm_sched_str_to_sched('comp00.Parallelize(L0)',b.p,b.p.annotations,b.ids)
        candidate=b.evaluate_bound(schedule,out/'parallel','comp00.Parallelize(L0)')
        assert candidate['outcome']=='ran',candidate
        assert len(candidate['raw_ms'])==len(candidate['baseline_raw_ms'])==3
        r=b.confirm()
        assert r['tier']=='short' and r['blocks'] in (11,24,40)
        bad=b.record_reject(out/'reject','probe','invalid','intentional smoke record')
        assert not list(b.work.glob('*.cpp')) and not list(b.work.glob('*.so')) and not list(b.work.glob('*.o'))
        assert len(list(b.objects.iterdir()))<=3
        print(json.dumps(dict(status='PASS',searched=candidate['paired_speedup'],confirmed=r['paired_speedup'],
                              blocks=r['blocks'],rejected=bad['outcome'])))
    finally:
        b.close()

if __name__=='__main__':
    run()
