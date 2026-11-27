from pathlib import Path
import os, subprocess, time, csv, random, json, statistics, hashlib
out=Path('analyses/P0/clang');out.mkdir(exist_ok=True)
base=Path('dependencies/polybench-c-4.2.1-beta');util=base/'utilities'
tool=Path('dependencies/apt/sysroot/usr').resolve()
os.environ['LD_LIBRARY_PATH']=f'{tool}/lib/x86_64-linux-gnu:{tool}/lib/llvm-14/lib'
os.environ.update(OMP_NUM_THREADS='4',OMP_PROC_BIND='close',OMP_PLACES='cores')
clang=str(tool/'bin/clang-14'); names=['gemm','2mm','jacobi-2d','cholesky']
commands=[]
def call(cmd,cpus):
 prefix=['taskset','-c',cpus];start=time.perf_counter()
 p=subprocess.run(prefix+list(map(str,cmd)),capture_output=True,text=True,timeout=180)
 commands.append(dict(cmd=prefix+list(map(str,cmd)),status=p.returncode,seconds=time.perf_counter()-start,stderr=p.stderr))
 (out/'commands.json').write_text(json.dumps(commands,indent=1))
 p.check_returncode();return p.stdout
for name in names:
 src=next(base.rglob(name+'.c'))
 flags=['-O3','-march=native','-fopenmp','-DMEDIUM_DATASET','-DPOLYBENCH_TIME','-I'+str(util),'-I'+str(src.parent)]
 for typ,suffix in [(['-S','-emit-llvm'],'ll'),(['-S'],'s')]:
  call([clang,*flags,*typ,src,'-o',out/(name+'.'+suffix)],'4-7')
 call([clang,*flags,'-Rpass=loop-vectorize','-Rpass-missed=loop-vectorize',src,util/'polybench.c','-L'+str(tool/'lib/llvm-14/lib'),'-lm','-o',out/name],'4-7')
rng=random.Random(11)
with (out/'timings.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['kernel','shape','block','order','kernel_ms','fresh_process_wall_s'])
 for block in range(11):
  order=names.copy();rng.shuffle(order)
  for idx,name in enumerate(order):
   start=time.perf_counter();raw=call([out/name],'0-3').strip();w.writerow([name,'MEDIUM',block+1,idx+1,float(raw)*1000,time.perf_counter()-start]);f.flush()
print((out/'timings.csv').read_text()[:640])
