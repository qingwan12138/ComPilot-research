"""Candidate-level negative controls. Every probe is linked separately from the oracle."""
import csv,fcntl,json,os,subprocess,sys
from inputs import V,D
ROOT=V.parents[1];B=V/'bin';G=V/'generated'
cases=[
 ('gemm','readonly_A','a[0][0]+=1.0;'),('2mm','D_nonfinite','a[3][0]=NAN;'),
 ('3mm','E_tail','a[4][180*210-1]+=1.0;'),('atax','y_tail','a[2][409]+=1.0;'),
 ('mvt','second_output','a[4][3]+=1.0;'),('covariance','centered_input','a[0][0]+=1.0;'),
 ('jacobi-2d','one_step_short','SHORT'),('seidel-2d','one_step_short','SHORT'),
 ('fdtd-2d','one_step_short','SHORT'),('fdtd-2d','ex_boundary','a[0][240]+=1.0;'),
 ('cholesky','lower_factor','a[0][400]+=1.0;'),('cholesky','untouched_upper','a[0][1]+=1.0;'),
 ('ludcmp','packed_L','a[0][400]+=1.0;'),('ludcmp','forward_y','a[2][0]+=1.0;'),
 ('durbin','recursion_output','a[1][24]+=1.0;')]
specs=list(json.loads((V/'specs.json').read_text()).values())
rows=[]
for k,fault,mutation in cases:
    s=next(s for s in specs if s['kernel']==k and s['size']=='MEDIUM');stem=s['stem'];n=len(s['names'])
    g=G/(stem+'_'+fault+'.cc');so=B/(stem+'_'+fault+'.so')
    args=', '.join('halide_buffer_t *b%d'%i for i in range(n));raw=', '.join('b%d'%i for i in range(n))
    ptrs=', '.join('(double*)b%d->host'%i for i in range(n))
    if mutation=='SHORT':
        body=f'using Fn=int(*)(void**,int); auto fn=(Fn)dlsym(dlopen("{B/(stem+"_ref.so")}",RTLD_NOW),"reference"); return fn((void**)a,{s["steps"]-1});'
    else:
        body=f'void *p[]={{ {raw} }}; using Fn=int(*)(void**); auto fn=(Fn)dlsym(dlopen("{B/(stem+".so")}",RTLD_NOW),"{stem}_argv"); int rc=fn(p); {mutation} return rc;'
    g.write_text(f'#include <dlfcn.h>\n#include <cmath>\n#include "HalideRuntime.h"\nextern "C" int {stem}({args}) {{double *a[]={{ {ptrs} }}; {body} }}\n')
    subprocess.run(['g++','-O2','-shared','-fPIC','-I'+str(ROOT/'dependencies/halide14/include'),g,'-ldl','-o',so],check=True)
    with (ROOT/'configs/timing.lock').open('r') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        p=subprocess.run(['taskset','-c','6',sys.executable,V/'verify.py',k,'MEDIUM',so],capture_output=True,text=True)
    r=json.loads(p.stdout)
    (V/'raw'/(stem+'-'+fault+'-negative.json')).write_text(json.dumps(r,indent=2))
    failed=[x for x,v in r.get('trials',[{'checks':{}}])[0]['checks'].items() if not v]
    rows.append(dict(kernel=k,fault=fault,expected='INVALID',observed=r['status'],rc=p.returncode,failed_checks=' '.join(failed)))
    with (V/'negative-controls.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    assert r['status']=='INVALID' and p.returncode==1,(k,fault,r)
