"""Execute every original object; write a fresh raw record and CSV after each process."""
import os,csv,fcntl,json,subprocess,sys,time
from pathlib import Path
from inputs import V
ROOT=V.parents[1]
specs=list(json.loads((V/'specs.json').read_text()).values())
# Medium first gives a fast ABI/semantics audit across all kernel families.
specs.sort(key=lambda x:(x['size']!='MEDIUM',x['kernel']))
rows=[]
for s in specs:
    stem=s['stem']; k=s['kernel'];so=V/'bin'/(stem+'.so')
    with (ROOT/'configs/timing.lock').open('r') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        start=time.perf_counter()
        p=subprocess.run(['taskset','-c','23',sys.executable,V/'verify.py',k,s['size'],so],capture_output=True,text=True,timeout=300)
        wall=time.perf_counter()-start
    rec=json.loads(p.stdout);rec['inventory_object_sha256']=s['object_sha256'];rec['fresh_process_wall_s']=wall;rec['process_rc']=p.returncode
    (V/'raw'/(stem+'.json')).write_text(json.dumps(rec,indent=2))
    rows.append(dict(kernel=k,size=s['size'],status=rec['status'],verify_wall_s=wall,reference_s=rec.get('reference_s'),public_buffers=' '.join(s['names']),steps=s['steps'],seed=rec['seed'],atol=rec.get('atol'),rtol=rec.get('rtol'),trials=len(rec.get('trials',[])),immutable_and_live=' '.join(a+':'+v['role'] for a,v in (rec['trials'][0]['buffers'].items() if rec.get('trials') else [])),residuals=json.dumps(rec['trials'][0]['residuals'] if rec.get('trials') else {}),object_sha256=s['object_sha256'],raw='raw/'+stem+'.json'))
    with (V/'oracle-summary.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    print(stem,rec['status'],wall,flush=True)
