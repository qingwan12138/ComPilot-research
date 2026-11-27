"""Repeat each original P0 unscheduled inventory executable in a fresh process."""
import csv
import fcntl
import hashlib
import json
import math
import os
import random
import resource
import statistics
import subprocess
import time
from pathlib import Path

ROOT = Path('/root/ComPilot-research/feasibility-v1.1')
OUT = ROOT / 'analyses/P0-followup/large'
INVENTORY = Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/inventory')
SEED = 20261127
N_BLOCKS = 11

def quantile(xs, p):
    xs = sorted(xs)
    pos = (len(xs) - 1) * p
    return xs[math.floor(pos)] + (pos % 1) * (xs[math.ceil(pos)] - xs[math.floor(pos)])

def throttled():
    counters = dict(line.split() for line in Path('/sys/fs/cgroup/cpu.stat').read_text().splitlines())
    return int(counters['nr_throttled'])

def write_summary(records):
    included = [r for r in records if r['block'] > 0 and r['rc'] == 0]
    groups = sorted(set((r['kernel'],r['size']) for r in included))
    summary = []
    for kernel, size in groups:
        part = [r for r in included if (r['kernel'],r['size']) == (kernel,size)]
        xs = [r['kernel_ms'] for r in part]
        med = statistics.median(xs)
        summary.append(dict(kernel=kernel,size=size,n=len(xs),median_ms=med,p10_ms=quantile(xs,.1),p90_ms=quantile(xs,.9),
                            min_ms=min(xs),max_ms=max(xs),rMAD_pct=100*1.4826*statistics.median(abs(x-med) for x in xs)/med,
                            process_wall_median_s=statistics.median(r['process_wall_s'] for r in part),
                            process_wall_p90_s=quantile([r['process_wall_s'] for r in part],.9),
                            process_wall_max_s=max(r['process_wall_s'] for r in part)))
    if summary:
        with (OUT/'timing-summary.csv.tmp').open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=summary[0]);writer.writeheader();writer.writerows(summary)
        (OUT/'timing-summary.csv.tmp').replace(OUT/'timing-summary.csv')

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    assert not (OUT/'fresh-process.csv').exists()
    items=[]
    hashes={}
    for inv in sorted((ROOT/'analyses/P0/workload-inventory').glob('*.json')):
        meta=json.loads(inv.read_text())
        binary=INVENTORY/inv.stem/'run'
        assert meta['status']=='EXECUTED' and binary.is_file()
        hashes[str(binary)]=hashlib.sha256(binary.read_bytes()).hexdigest()
        items.append((meta['kernel'],meta['size'],binary))
    assert len(items)==24
    os.sched_setaffinity(0,{0,1,2,3})
    assert all(os.environ[k]=='4' for k in ['OMP_NUM_THREADS','HL_NUM_THREADS'])
    cfg=dict(seed=SEED,blocks=N_BLOCKS,warmup_blocks=1,cpu=sorted(os.sched_getaffinity(0)),
             omp_places=os.environ['OMP_PLACES'],omp_bind=os.environ['OMP_PROC_BIND'],hashes=hashes,
             method='Each executable --single-run. Timing window and initialization unchanged from P0 inventory; OS affinity and env inherited. One random permutation of all 24 for warmup and each timed block.')
    (OUT/'configuration.json').write_text(json.dumps(cfg,indent=2))
    rng=random.Random(SEED)
    records=[]
    with (ROOT/'configs/timing.lock').open('a') as lock,(OUT/'fresh-process.csv').open('x',newline='') as out:
        fcntl.flock(lock,fcntl.LOCK_EX)
        for block in range(N_BLOCKS+1):
            order=items.copy();rng.shuffle(order)
            for idx,(k,size,binary) in enumerate(order):
                t=time.monotonic();epoch=time.time();nt=throttled()
                r=subprocess.run([str(binary),'--single-run'],capture_output=True,text=True,timeout=180)
                elapsed=time.monotonic()-t
                row=dict(block=block,order=idx+1,kernel=k,size=size,start_unix=epoch,kernel_ms=float(r.stdout.strip()) if r.returncode==0 else None,
                         process_wall_s=elapsed,rc=r.returncode,throttle_intervals=throttled()-nt,error=r.stderr[-250:] if r.returncode else '')
                if not records:
                    writer=csv.DictWriter(out,fieldnames=row);writer.writeheader()
                records.append(row);writer.writerow(row);out.flush()
                if r.returncode:raise RuntimeError(row)
            write_summary(records)
            print('completed block',block,'of',N_BLOCKS,flush=True)

if __name__=='__main__':main()
