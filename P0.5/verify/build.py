"""Build original-inventory libraries, official input bridges and independent PolyBench/C oracles."""
import csv, hashlib, json, re, subprocess
from pathlib import Path
V=Path(__file__).resolve().parent
ROOT=V.parents[1]
D=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/verify')
BIN=D/'bin'; SRC=V/'generated'
for p in (BIN,SRC,V/'raw',D/'cache',D/'tmp'):
    p.mkdir(exist_ok=True,parents=True)
if not (V/'bin').exists(): (V/'bin').symlink_to(BIN,target_is_directory=True)
U=ROOT/'dependencies/polybench-tiramisu/utilities'
P=ROOT/'dependencies/polybench-c-4.2.1-beta'
I=D.parents[1]/'inventory'
specs={}
commands=[]
def run(args):
    commands.append(list(map(str,args)))
    subprocess.run(commands[-1],check=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
refs={
 'gemm': 'NI,NJ,NK,1.5,1.2,C,A,B',
 '2mm': 'NI,NJ,NK,NL,1.5,1.2,T:NI*NJ,A,B,C,D',
 '3mm': 'NI,NJ,NK,NL,NM,T:NI*NJ,A,B,T:NJ*NL,C,D,E',
 'atax': 'M,N,A,x,y,T:M',
 'mvt': 'N,x1,x2,y1,y2,A',
 'covariance': 'M,N,(double)N,data,cov,T:M',
 'jacobi-2d':'steps,N,A,B',
 'fdtd-2d':'steps,NX,NY,ex,ey,hz,fict',
 'seidel-2d':'steps,N,A',
 'cholesky':'N,A',
 'durbin':'N,r,y',
 'ludcmp':'N,A,b,x,y'
}
for r in csv.DictReader((ROOT/'working_set_report.csv').open()):
    k,size=r['kernel'],r['size']
    gen=ROOT/r['generator']; stem=gen.name.removesuffix('_generator.cpp')
    wrapper=gen.with_name(stem+'_wrapper.cpp'); init=gen.with_name(stem+'_init.h')
    buf=re.findall(r'Halide::Buffer<double>\s+b_(\w+)\(c_b_\w+,\s*([\d, ]+)\)',wrapper.read_text())
    names=[x[0] for x in buf]; shapes=[list(reversed(list(map(int,x[1].split(','))))) for x in buf]
    assert names and len(names)==len(set(names))
    csrc=next(P.rglob(k+'.c')); obj=I/stem/(stem+'.o')
    times=0
    if k=='fdtd-2d': times=shapes[-1][0]
    elif k in ('jacobi-2d','seidel-2d'):times=100 if size=='MEDIUM' else 500
    specs[stem]=dict(kernel=k,size=size,stem=stem,names=names,shapes=shapes,steps=times,object=str(obj),object_sha256=sha(obj),reference=str(csrc),reference_sha256=sha(csrc),initializer=str(init),initializer_sha256=sha(init))
    bridge=SRC/(stem+'_init.cc')
    args=', '.join('p[%d]' % i for i in range(len(names)))
    bridge.write_text(f'#include "polybench.h"\n#include "polybench.c"\n#include "{init}"\nextern "C" void initialize(double **p) {{ tiralib_polybench_init_arrays({args}); }}\n')
    run(['g++','-std=c++17','-O3','-shared','-fPIC','-I'+str(U),bridge,'-o',BIN/(stem+'_init.so')])
    ref=SRC/(stem+'_ref.c')
    params=[];temps=[]
    for arg in refs[k].split(','):
        if arg in names: params.append('p[%d]' % names.index(arg))
        elif arg.startswith('T:'):
            name='tmp%d'%len(temps);temps.append((name,arg[2:]));params.append(name)
        else: params.append(arg)
    declarations=''.join('void *%s=calloc(%s,sizeof(double)); if (!%s) return 1;\n'%(n,s,n) for n,s in temps)
    frees=''.join('free(%s);\n'%n for n,s in temps)
    cfn='kernel_'+k.replace('-','_')
    ref.write_text(f'#include <stdlib.h>\n#define main polybench_original_main\n#include "{csrc}"\n#undef main\nint reference(void **p, int steps) {{\n{declarations}{cfn}({",".join(params)});\n{frees}return 0;\n}}\n')
    run(['gcc','-std=gnu11','-O3','-ffp-contract=off','-D'+size+'_DATASET','-I'+str(P/'utilities'),'-shared','-fPIC',ref,P/'utilities/polybench.c','-lm','-o',BIN/(stem+'_ref.so')])
    run(['g++','-shared',obj,'-lpthread','-ldl','-lm','-o',BIN/(stem+'.so')])
(V/'specs.json').write_text(json.dumps(specs,indent=2))
with (V/'specs.tsv').open('w') as f:
    for s in specs.values():
        f.write('\t'.join([s['kernel'],s['size'],s['stem'],*['x'.join(map(str,shape)) for shape in s['shapes']]])+'\n')
run(['g++','-std=c++17','-O3','-I'+str(U),'-I'+str(ROOT/'dependencies/halide14/include'),V/'time_kernel.cc','-ldl','-o',BIN/'time_kernel'])
(V/'build-commands.json').write_text(json.dumps(commands,indent=1))
