"""Deterministic policy checks. No Gate candidates or real kernel timings."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from backend import Backend, sha
from measure import DATA, Measurement, policy, write


def check():
    DATA.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=DATA,prefix='policy-check-') as tmp:
        root=Path(tmp)
        b=Backend.__new__(Backend)
        b.run=root/'run'
        b.storage=root/'storage'
        b.objects=b.storage/'objects'
        b.objects.mkdir(parents=True)
        b.run.mkdir()
        for i in range(5):
            so=root/'test-blob'
            so.write_bytes(bytes([i+1]))
            record=dict(object=sha(so),canonical=str(i),latency_ms=1,
                        normalized_latency=1.0/(i+1),paired_speedup=i+1,parallel=False)
            folder=b.run/f'p{i}'
            folder.mkdir()
            b.commit(record,so,folder,i==0)
        winners=b.winners()
        assert [r['folder'] for r in winners]==['p4','p3','p2']
        assert {p.name for p in b.objects.iterdir()}=={r['object'] for r in winners}
        b.commit(dict(record,normalized_latency=.00001),so,folder,False)
        assert b.winners()==winners
        (b.objects/'orphan').write_bytes(b'x')
        event=dict(folder='p4',record=record,winners=winners)
        write(b.storage/'pending.json',event)
        b.recover()
        assert not (b.objects/'orphan').exists() and not (b.storage/'pending.json').exists()
        # Simulate native failure after emitting all three candidate artifact classes.
        b.work = root/'scratch'
        b.work.mkdir()
        (b.work/'tmp').mkdir()
        def fail_compile(schedule,rec,label):
            for name in ['failed.cpp','failed.o','failed.so','tmp/compiler.s']:
                (b.work/name).write_text('injected')
            raise RuntimeError('intentional native failure after partial write')
        b.compile = fail_compile
        sf=b.run/'fail'
        rec=b._evaluate(SimpleNamespace(optims_list=[]),sf,'test','failure',False)
        assert rec['outcome']=='crash' and len(rec['gc_deleted'])==3
        assert not any(p.is_file() for p in b.work.rglob('*'))
        m=Measurement('test','MEDIUM',root,[0,1,2,3],0,1,print)
        m.read=lambda arm,item,phase,block,pos:dict(arm=arm,phase=phase,block=block,position=pos,ms=1.0)
        for anchor,cap,tier in [(99,40,'short'),(100,11,'middle'),(1000,11,'middle'),(1001,7,'slow')]:
            result=m.paired(root,('','a',False),('','b',False),'smoke',anchor)
            assert result['blocks']==cap and result['tier']==tier
            assert result['terminal_reason']=='tier_cap_within_noise_band'
            assert len((root/'times.jsonl').read_text().splitlines())==2*(cap+1)
        m.read=lambda arm,item,phase,block,pos:dict(arm=arm,phase=phase,block=block,position=pos,
                                                   ms=2.0 if arm=='baseline' else 1.0)
        for anchor,lo in [(99,11),(100,7),(1001,5)]:
            result=m.paired(root,('','a',False),('','b',False),'smoke',anchor)
            assert result['blocks']==lo and result['paired_speedup']==2
        m.read=lambda arm,item,phase,block,pos:dict(arm=arm,phase=phase,block=block,position=pos,
                                                   ms=2.0 if arm=='baseline' and block>11 else 1.0)
        middle_check=m.paired(root,('','a',False),('','b',False),'smoke',99)
        assert middle_check['blocks']==24 and middle_check['terminal_reason']=='outside_prespecified_noise_band'
        assert policy(1000)[0]=='middle'
    print('PASS: five hashes evict two, duplicate preserves rank, transaction replay removes orphan, injected cpp/o/so failure cleans scratch, slow/middle/short min/max, 24-block checkpoint and 40-block noise cap keep all raw rows')

if __name__=='__main__':
    check()
