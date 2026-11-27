"""Native server execution wrapper. Emits validated kernel timings to the server."""
import fcntl,sys,json,os,time,subprocess,hashlib,resource,shutil
from pathlib import Path
root=Path('/root/ComPilot-research/feasibility-v1.1')
start=time.time(); k,seed,stem=sys.argv[1:4]; seed=int(seed)
ev=Path(os.environ['P0_EVIDENCE']); so=Path(stem+'.o.so').resolve()
rec=dict(wrapper_start=start,object_sha256=hashlib.sha256(Path(stem+'.o').read_bytes()).hexdigest(),library_sha256=hashlib.sha256(so.read_bytes()).hexdigest())
def save(): (ev/'measure.json').write_text(json.dumps(rec,indent=1))
try:
 rec['wait_start']=time.perf_counter()
 with open(root/'configs/timing.lock','a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX);rec['queue_s']=time.perf_counter()-rec.pop('wait_start')
  t=time.perf_counter()
  r=subprocess.run(['taskset','-c','0-3','/root/miniconda3/bin/python',str(root/'observed/verify_object.py'),k,str(so),str(seed)],capture_output=True,text=True,timeout=60)
  rec['verify_s']=time.perf_counter()-t;rec['verify_rc']=r.returncode
  if r.returncode:
   rec['status']='UNKNOWN';rec['error']=r.stderr[-1800:];save();sys.exit(1)
  rec['verification']=json.loads(r.stdout);rec['status']=rec['verification']['status']
  if rec['status']!='VALID':save();sys.exit(1)
  rec['raw_ms']=[];t=time.perf_counter()
  for i in range(3):
   r=subprocess.run(['taskset','-c','0-3','./measure','--single-run'],capture_output=True,text=True,check=True,timeout=30)
   rec['raw_ms'].append(float(r.stdout.strip()))
  rec['timing_wall_s']=time.perf_counter()-t
 rec['maxrss_children_kib']=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
 sha=rec['library_sha256']; dst=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/objects');dst.mkdir(exist_ok=True)
 if not (dst/sha).exists():shutil.copy2(so,dst/sha)
 save(); print(' '.join(map(str,rec['raw_ms'])))
except Exception as e:
 rec.update(status='UNKNOWN',error=repr(e));save();raise
