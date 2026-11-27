import csv,json,re,subprocess,os,time,concurrent.futures,fcntl,hashlib
from pathlib import Path
root=Path.cwd(); rows=list(csv.DictReader(open('working_set_report.csv')));store=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/inventory')
def check(row):
 name=row['kernel'];size=row['size'];src=(root/row['generator']);stem=src.name.replace('_generator.cpp','');folder=store/stem;folder.mkdir(exist_ok=True,parents=True)
 cdir=root/'dependencies/polybench-c-4.2.1-beta';ref=next(cdir.rglob(name+'.c'));out=root/'analyses/P0/workload-inventory';out.mkdir(exist_ok=True);start=time.perf_counter()
 rec=dict(kernel=name,size=size,reference=str(ref.relative_to(root)),reference_sha256=hashlib.sha256(ref.read_bytes()).hexdigest(),generator=row['generator'],buffers=row['buffers'],loop_declarations=[l.strip() for l in src.read_text().splitlines() if l.lstrip().startswith(('var ','computation '))],initialization=str(src.with_name(stem+'_init.h').relative_to(root)))
 try:
  def cmd(args,secs=90):
   r=subprocess.run(args,cwd=folder,capture_output=True,text=True,timeout=secs)
   if r.returncode:raise RuntimeError(r.stderr[-1400:])
   return r.stdout
  cmd(['taskset','-c','4-9','g++','-O3','-std=c++17','-fno-rtti',str(src),'-ltiramisu','-lHalide','-lisl','-o','gen']);cmd(['taskset','-c','4-9','./gen'])
  cmd(['taskset','-c','4-9','g++','-O3','-std=c++17','-fno-rtti','-I'+str(root/'dependencies/polybench-tiramisu/utilities'),str(src.with_name(stem+'_wrapper.cpp')),stem+'.o','-ltiramisu','-lHalide','-lpthread','-ldl','-lm','-o','run'])
  with open(root/'configs/timing.lock','a') as f:
   fcntl.flock(f,fcntl.LOCK_EX);rec['process_timing_ms_unverified']=float(cmd(['taskset','-c','0-3','./run','--single-run'],180).strip())
  rec['status']='EXECUTED';rec['correctness']='UNKNOWN (this inventory only)'
 except Exception as e:rec.update(status='FAILED',error=str(e))
 rec['wall_s']=time.perf_counter()-start;(out/(stem+'.json')).write_text(json.dumps(rec,indent=1));return stem,rec['status']
with concurrent.futures.ThreadPoolExecutor(3) as p:
 for result in p.map(check,rows):print(*result,flush=True)
