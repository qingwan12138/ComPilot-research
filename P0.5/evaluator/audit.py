"""Read-only replay of a completed run: timing rows, CPU IDs, .zst logs and physical GC."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys

HERE=Path(__file__).resolve().parent
P05=HERE.parent
ROOT=P05.parent
ZSTD='/root/miniconda3/bin/zstd'


def read(path):
    return json.loads(path.read_text())


def hashfile(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(run):
    report=dict(run=str(run),raw_rows=0,measured_rows=0,log_files=0,log_events=0)
    cpus={'serial':set(),'multi':set()}
    setup=read(run/'backend-setup.json')
    profile=setup['cpus']
    parent=Path(setup['objects']).parent
    assert not any(p.is_dir() and p.name.startswith('scratch') for p in parent.iterdir())
    assert not (parent/'pending.json').exists()
    for f in run.rglob('*.zst'):
        decoded=subprocess.check_output([ZSTD,'-dc',str(f)])
        rows=[json.loads(line) for line in decoded.splitlines()]
        assert rows, f
        report['log_files']+=1
        report['log_events']+=len(rows)
    top=read(run/'top3.json')['winners']
    stored={p.name:p.stat().st_size for p in (parent/'objects').iterdir()}
    assert len(stored)<=3 and set(stored)=={r['object'] for r in top}
    assert all(hashfile(parent/'objects'/k)==k for k in stored)
    report.update(physical_store=str(parent),objects=stored,retained_bytes=sum(stored.values()),
                  scratch_survivors=[],unfinished_retention=False)
    scans=[str(p) for d in [run,parent] for p in d.rglob('*') if p.is_file() and p.suffix in ('.cpp','.o','.so')]
    assert not scans, scans
    report['temporary_cpp_o_so']=scans
    report['outcomes']=Counter()
    for f in sorted(run.glob('*/candidate.json')):
        rec=read(f)
        report['outcomes'][rec['outcome']]+=1
        if rec['outcome']=='ran':
            assert rec['V']==rec['B']==rec['E']==1
            assert rec['verification']['status']=='VALID' and rec['verification']['seed']==setup['seed']
    base=read(run/'unscheduled/candidate.json')
    for f in run.rglob('times.jsonl'):
        rows=[json.loads(line) for line in f.read_text().splitlines()]
        result=read(f.parent/('result.json' if f.parent.name=='confirmation' else 'candidate.json'))
        if result.get('outcome','ran')!='ran':
            continue
        assert len(rows)==2*(result['blocks']+1)
        assert [r['phase'] for r in rows[:2]]==['warmup','warmup']
        arm_series={'baseline':[],'candidate':[]}
        for i in range(0,len(rows),2):
            pair=rows[i:i+2]
            assert {r['arm'] for r in pair}==set(arm_series)
            assert [r['position'] for r in pair]==[1,2]
            assert all(r['block']==i//2 for r in pair)
            for r in pair:
                if r['arm']=='baseline':
                    assert r['sha256']==base['object']
                else:
                    assert r['sha256']==result.get('selected_sha',result.get('object'))
                if len(r['allowed_cpus'])==1:
                    assert r['actual_cpus']==r['allowed_cpus']==[setup['primary_cpu']]
                    cpus['serial'].update(r['actual_cpus'])
                else:
                    assert set(r['allowed_cpus'])==set(profile)
                    assert set(r['actual_cpus'])<=set(profile)
                    cpus['multi'].update(r['actual_cpus'])
                assert set([r['main_cpu_before'],r['main_cpu_after'],*r['thread_cpus_after'].values()])==set(r['actual_cpus'])
                if i:
                    assert r['phase']=='measured'
                    arm_series[r['arm']].append(r['ms'])
        med=statistics.median
        b,c=arm_series['baseline'],arm_series['candidate']
        assert b==result['baseline_raw_ms'] and c==result['raw_ms']
        assert med(c)==result['latency_ms'] and med(x/y for x,y in zip(b,c))==result['paired_speedup']
        if f.parent.name=='confirmation':
            assert result['base_verify']['seed']==result['selected_verify']['seed']==47000+setup['seed']
            assert result['base_verify']['status']==result['selected_verify']['status']=='VALID'
            assert result['selected_sha']==top[0]['object']
            report.update(confirmation_blocks=result['blocks'],confirmation_tier=result['tier'],
                          confirmation_speedup=result['paired_speedup'],selected_sha=result['selected_sha'])
        else:
            assert len(c)==3
        report['raw_rows']+=len(rows)
        report['measured_rows']+=len(rows)-2
    report['actual_cpus']={k:sorted(v) for k,v in cpus.items()}
    return report


def historical():
    lines=(ROOT/'manifest.sha256').read_text().splitlines()
    bad=[]
    for line in lines:
        digest,name=line.split(maxsplit=1)
        p=ROOT/name
        if not p.is_file() or hashfile(p)!=digest:
            bad.append(name)
    assert not bad,bad
    cmd=['git','--no-optional-locks','-C',str(ROOT/'reference')]
    assert not subprocess.check_output([*cmd,'status','--porcelain'])
    return dict(baseline_manifest_count=len(lines),baseline_manifest_mismatches=bad,
                reference_commit=subprocess.check_output([*cmd,'rev-parse','HEAD'],text=True).strip(),
                reference_status='clean')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('--historical',action='store_true')
    args=parser.parse_args()
    result=audit(args.run.resolve())
    if args.historical:
        result.update(historical())
    print(json.dumps(result,indent=2))
