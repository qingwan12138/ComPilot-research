import csv,subprocess,random,time,sys,os,json
from pathlib import Path
base=Path('analyses/P0')
snapshot=sys.argv[1];native=base/snapshot
data=(Path('dependencies/apt/sysroot/usr').resolve())
os.environ['LD_LIBRARY_PATH']+=f':{data}/lib/llvm-14/lib'
rng=random.Random(1927)
with (native/'paired.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['block','kernel','order','toolchain','ms','stdout','wall_s'])
 for n in range(11):
  kernels=['gemm','2mm','jacobi2d','cholesky'];rng.shuffle(kernels)
  for k in kernels:
   methods=['clang','tiramisu']
   if (n+['gemm','2mm','jacobi2d','cholesky'].index(k))%2:methods.reverse()
   for o,m in enumerate(methods):
    cmd=[str(base/'clang'/('jacobi-2d' if k=='jacobi2d' else k))] if m=='clang' else [str(native/k/'native_run'),'--single-run']
    start=time.perf_counter();r=subprocess.run(['taskset','-c','0-3',*cmd],capture_output=True,text=True,check=True,timeout=120)
    value=r.stdout.strip();w.writerow([n+1,k,o+1,m,float(value)*(1000 if m=='clang' else 1),value,time.perf_counter()-start]);f.flush()
