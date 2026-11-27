"""Clang 14 references. Both executables use identical source and reference harness."""
from pathlib import Path
import csv, json, os, subprocess as sp, random, statistics, time, fcntl
import yaml
root=Path('/root/ComPilot-research/feasibility-v1.1')
d=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/platform/clang')
d.mkdir(exist_ok=True,parents=True)
out=root/'P0.5/platform'
tool=(root/'dependencies/apt/sysroot/usr').resolve()
base=root/'dependencies/polybench-c-4.2.1-beta'; util=base/'utilities';clang=str(tool/'bin/clang-14')
env=dict(os.environ,LD_LIBRARY_PATH=f"{tool}/lib/x86_64-linux-gnu:{tool}/lib/llvm-14/lib",TMPDIR=str(d),OMP_NUM_THREADS='4',OMP_PROC_BIND='close',OMP_PLACES='cores')
logs=[]; kernels=['gemm','2mm','jacobi-2d','cholesky']
targets={'avx32':['-march=x86-64','-msse4.1','-mavx','-mno-avx2','-mno-avx512f','-mno-fma'],'native':['-march=native']}
for k in kernels:
 src=next(base.rglob(k+'.c'))
 for name,isa in targets.items():
  cmd=[clang,'-O3',*isa,'-fopenmp','-DMEDIUM_DATASET','-DPOLYBENCH_TIME','-I'+str(util),'-I'+str(src.parent),str(src),str(util/'polybench.c'),'-L'+str(tool/'lib/llvm-14/lib'),'-lm','-o',str(d/(k+name))]
  p=sp.run(['taskset','-c','4-7',*cmd],env=env,text=True,capture_output=True)
  logs.append(dict(cmd=cmd,rc=p.returncode,stderr=p.stderr))
  (out/'clang-commands.json').write_text(json.dumps(logs,indent=2))
  p.check_returncode()
primary=yaml.safe_load((root/'P0.5/execution_profile.yaml').read_text())['execution_profile']['primary_cpu']
lock=(root/'configs/timing.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX)
rng=random.Random(11)
with (out/'clang-reference.csv').open('w',newline='') as fp:
 w=csv.writer(fp);w.writerow(['block','order','kernel','shape','target','primary_cpu','ms','wall_s'])
 for b in range(12):
  for i,(k,t) in enumerate(rng.sample([(k,n) for k in kernels for n in targets],8)):
   start=time.perf_counter()
   p=sp.run(['taskset','-c',str(primary),str(d/(k+t))],env=env,capture_output=True,text=True,check=True)
   w.writerow([b,i+1,k,'MEDIUM',t,primary,float(p.stdout.strip())*1000,time.perf_counter()-start])
  fp.flush()
lines=list(csv.DictReader((out/'clang-reference.csv').open()))
with (out/'clang-summary.csv').open('w',newline='') as fp:
 w=csv.writer(fp);w.writerow(['kernel','size','target','median_ms','n'])
 for k in kernels:
  for t in targets:
   v=[float(x['ms']) for x in lines if x['kernel']==k and x['target']==t and x['block']!='0']
   w.writerow([k,'MEDIUM',t,statistics.median(v),len(v)])
