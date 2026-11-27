"""Fresh generation vs load, buffer-wise memcmp and independent complete process pairs."""
import csv,fcntl,hashlib,json,os,subprocess,sys,time
from inputs import V,D,inputs,generate,np,digest
ROOT=V.parents[1];seed=20261127
specs=[s for s in json.loads((V/'specs.json').read_text()).values() if s['size']=='LARGE' and s['kernel'] in ('cholesky','ludcmp')]
subprocess.run([sys.executable,V/'prepare_cache.py'],check=True)
if '--bytes-only' in sys.argv:sys.exit(0)
rows=[]
for s in specs:
    k=s['kernel'];stem=s['stem']
    for mode in (('generated','cached') if k=='cholesky' else ('cached','generated')):
        cmd=[sys.executable,V/'verify.py',k,'LARGE',V/'bin'/(stem+'.so')]
        if mode=='generated':cmd+=['--regenerate']
        with (ROOT/'configs/timing.lock').open('r') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            t=time.perf_counter();p=subprocess.run(['taskset','-c','23',*cmd],capture_output=True,text=True);wall=time.perf_counter()-t
        rec=json.loads(p.stdout);(V/'raw'/f'{stem}-verify-{mode}.json').write_text(json.dumps(rec,indent=2))
        rows.append(dict(kernel=k,size='LARGE',mode=mode,process_wall_s=wall,reference_s=rec.get('reference_s'),status=rec['status'],input_sha256=json.dumps(rec.get('input_sha256')),rc=p.returncode))
        with (V/'cache-verify-process-raw.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
        p.check_returncode()
