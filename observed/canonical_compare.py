from pathlib import Path
import subprocess as sp,os,re,sys,json,time,numpy as np
root=Path.cwd();native=root/'analyses/P0/native-current';base=root/'dependencies/polybench-c-4.2.1-beta';tools=root/'dependencies/apt/sysroot/usr';cl=str(tools/'bin/clang-14')
os.environ['LD_LIBRARY_PATH']+=':'+str(tools/'lib/llvm-14/lib')
for k in ['gemm','2mm','jacobi2d','cholesky']:
 t=time.perf_counter();ref='jacobi-2d' if k=='jacobi2d' else k;src=next(base.rglob(ref+'.c'));stem='function_'+k+'_MEDIUM';work=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/canonical')/k;work.mkdir(exist_ok=True,parents=True)
 def local(file):
  text=file.read_text().replace('%0.2lf','%.17g').replace('%0.2f','%.17g');(work/file.name).write_text(text)
 for f in [src,src.with_suffix('.h'),native/k/(stem+'_wrapper.cpp'),native/k/(stem+'_wrapper.h'),native/k/(stem+'_init.h')]:local(f)
 c=[cl,'-O3','-march=native','-fopenmp','-DPOLYBENCH_DUMP_ARRAYS','-DMEDIUM_DATASET','-I'+str(base/'utilities'),str(work/src.name),str(base/'utilities/polybench.c'),'-L'+str(tools/'lib/llvm-14/lib'),'-lm','-o',str(work/'clang')]
 cc=['g++','-O3','-std=c++17','-fno-rtti','-I'+str(root/'dependencies/polybench-tiramisu/utilities'),str(work/(stem+'_wrapper.cpp')),str(native/k/(stem+'.o')),'-ltiramisu','-lHalide','-lpthread','-ldl','-lm','-o',str(work/'tiramisu')]
 for command in [c,cc]:sp.run(['taskset','-c','4-7',*command],check=True,capture_output=True,timeout=90)
 def dump(args):
  res=sp.run(['taskset','-c','0-3',*map(str,args)],capture_output=True,text=True,check=True,timeout=90)
  block=re.search(r'begin dump:\s*\w+\s+(.*?)\s*end\s+dump:',res.stderr,re.S|re.I)
  if not block:raise RuntimeError(res.stderr[:100])
  return np.fromstring(block[1],sep=' ')
 a=dump([work/'clang']);b=dump([work/'tiramisu','--single-run','--dump'])
 expected={'gemm':200*220,'2mm':180*220,'jacobi2d':250**2,'cholesky':400*401//2}[k]
 # PolyBench/C cholesky may print a full matrix depending on the exact release.
 if k=='cholesky' and len(a)==400**2:expected=400**2
 atol={'gemm':2e-11,'2mm':1e-9,'jacobi2d':1e-11,'cholesky':1e-7}[k]
 same=len(a)==len(b)==expected and np.isfinite(a).all() and np.isfinite(b).all() and np.allclose(a,b,atol=atol,rtol=1e-9)
 rec=dict(kernel=k,status='VALID' if same else 'INVALID',count_ref=len(a),count_native=len(b),expected=expected,max_abs=float(np.max(np.abs(a-b))) if len(a)==len(b) else None,atol=atol,rtol=1e-9,elapsed_s=time.perf_counter()-t)
 (native/k/'canonical.json').write_text(json.dumps(rec,indent=1));print(rec,flush=True)
