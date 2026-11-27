"""Matched fresh-process audit. Serialize each timed process with the shared lock."""
import csv,fcntl,hashlib,json,os,random,statistics,subprocess,time
from pathlib import Path
V=Path(__file__).resolve().parent; ROOT=V.parents[1]
D=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/verify')
specs=json.loads((V/'specs.json').read_text())
entries=[s for s in specs.values() if s['size']=='LARGE' and s['kernel'] in ('cholesky','ludcmp')]
os.environ.update(OMP_NUM_THREADS='1',HL_NUM_THREADS='1',OMP_PROC_BIND='close',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
for s in entries:
    k=s['kernel'];stem=s['stem'];target=D/'cache'/(stem+'.timing.bin')
    if not target.is_file():raise RuntimeError(str(target))
    runner=[V/'bin/time_kernel',k,'LARGE',V/'bin'/(stem+'.so')]
    roundtrip=D/'tmp'/(k+'-roundtrip.bin');fresh=D/'tmp'/(k+'-fresh.bin')
    for mode,path in [('--export',fresh),('--roundtrip',roundtrip)]:
        subprocess.run(['taskset','-c','6',*runner,mode,path],check=True)
    comparisons=[]
    with fresh.open('rb') as fa,roundtrip.open('rb') as fb,target.open('rb') as fc:
        for name,shape in zip(s['names'],s['shapes']):
            import math
            nbytes=8*math.prod(shape)
            a,b,c=[f.read(nbytes) for f in (fa,fb,fc)]
            comparisons.append(dict(buffer=name,bytes=nbytes,byte_equal=a==b==c and len(a)==nbytes,generated_sha256=hashlib.sha256(a).hexdigest(),loaded_sha256=hashlib.sha256(b).hexdigest()))
        assert all(f.read(1)==b'' for f in (fa,fb,fc))
    assert all(x['byte_equal'] for x in comparisons)
    (V/'raw'/(stem+'-timing-bytes.json')).write_text(json.dumps(comparisons,indent=1))
    roundtrip.unlink();fresh.unlink()
rng=random.Random(20261127)
rows=[]
for block in range(3):
    order=[(s,m) for s in entries for m in ['inventory','cached']]
    rng.shuffle(order)
    for pos,(s,mode) in enumerate(order):
        k=s['kernel'];stem=s['stem']
        cmd=([str(Path(s['object']).parent/'run'),'--single-run'] if mode=='inventory' else [str(V/'bin/time_kernel'),k,'LARGE',str(V/'bin'/(stem+'.so'))])
        if mode=='cached':os.environ['P05_CPU_REPORT']=str(V/'raw'/f'{k}-cpu-{block}.json')
        else:os.environ.pop('P05_CPU_REPORT',None)
        with (ROOT/'configs/timing.lock').open('r') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            t=time.perf_counter();p=subprocess.run(['taskset','-c','23',*cmd],capture_output=True,text=True,timeout=180);wall=time.perf_counter()-t
        rows.append(dict(kernel=k,size='LARGE',block=block+1,order=pos+1,mode=mode,cpu=23,threads=1,rc=p.returncode,kernel_ms=float(p.stdout) if p.returncode==0 else None,process_wall_s=wall,command=json.dumps(cmd),stdout=p.stdout.strip(),stderr=p.stderr.strip()))
        with (V/'cache-process-raw.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
        p.check_returncode()
summary=[]
for s in entries:
    k=s['kernel']; item=dict(kernel=k,size='LARGE',pairs=3)
    for mode in ['inventory','cached']:
        sub=[x for x in rows if x['kernel']==k and x['mode']==mode]
        for field in ['kernel_ms','process_wall_s']:
            item[mode+'_'+field]=statistics.median(x[field] for x in sub)
    item['process_wall_reduction_pct']=100*(1-item['cached_process_wall_s']/item['inventory_process_wall_s'])
    summary.append(item)
with (V/'cache-process-summary.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=summary[0]);w.writeheader();w.writerows(summary)
