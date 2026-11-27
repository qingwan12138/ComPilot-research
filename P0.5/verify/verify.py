"""Usage: verify.py KERNEL SIZE PATH.so [--seed N]. One JSON document, exit 0 only for VALID."""
import argparse,hashlib,json,os,subprocess,sys,time,traceback
from pathlib import Path
V=Path(__file__).resolve().parent
def child(args):
    from inputs import inputs,digest
    from oracle import expected,call_candidate,inspect,TOL
    k={'jacobi2d':'jacobi-2d','seidel2d':'seidel-2d','fdtd_2d':'fdtd-2d'}.get(args.kernel,args.kernel)
    specs=json.loads((V/'specs.json').read_text())
    s=next(x for x in specs.values() if x['kernel']==k and x['size']==args.size.upper())
    so=Path(args.library).resolve()
    data,mode=inputs(s,args.seed,args.regenerate)
    t=time.perf_counter();ref,last_step=expected(s,data);ref_s=time.perf_counter()-t
    outputs=[];results=[]
    for trial in range(2):
        # Reinitialize every buffer before each call, including writable inputs.
        arrays=[a.copy() for a in data]
        rc=call_candidate(so,s,arrays)
        checks,metrics,details=inspect(s,data,arrays,ref,last_step)
        checks['candidate_rc_zero']=rc==0
        outputs.append([digest(a) for a in arrays])
        results.append(dict(trial=trial+1,returncode=rc,checks=checks,residuals=metrics,buffers=details))
    stable=outputs[0]==outputs[1]
    return dict(status='VALID' if stable and all(all(x['checks'].values()) for x in results) else 'INVALID',kernel=k,size=s['size'],seed=args.seed,input_mode=mode,reference_sha256=s['reference_sha256'],reference_s=ref_s,library_sha256=hashlib.sha256(so.read_bytes()).hexdigest(),buffer_order=s['names'],input_sha256=[digest(a) for a in data],expected_sha256=[digest(a) for a in ref],output_sha256=outputs,deterministic=stable,atol=TOL[k][0],rtol=TOL[k][1],residual_relative_limit=2e-12,steps=s['steps'],last_step_max_change=last_step,trials=results)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel'); parser.add_argument('size');parser.add_argument('library')
    parser.add_argument('--seed',type=int,default=20261127)
    parser.add_argument('--regenerate',action='store_true',help='audit the same independent inputs without serialization')
    parser.add_argument('--worker',action='store_true',help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.worker:
        answer=child(args)
        print(json.dumps(answer,allow_nan=False));return
    t=time.perf_counter()
    try:
        env=dict(os.environ,OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
        p=subprocess.run([sys.executable,__file__,*sys.argv[1:],'--worker'],capture_output=True,text=True,timeout=int(os.environ.get('P05_VERIFY_TIMEOUT','240')),env=env)
        if p.returncode!=0:raise RuntimeError(f'worker rc={p.returncode}: {p.stderr[-1200:]}')
        answer=json.loads(p.stdout)
        if answer['status'] not in ('VALID','INVALID'):raise ValueError('unexpected status')
    except Exception as ex:
        answer=dict(status='UNKNOWN',kernel=args.kernel,size=args.size,seed=args.seed,error=repr(ex))
    answer['wall_s']=time.perf_counter()-t
    print(json.dumps(answer,allow_nan=False));sys.exit({'VALID':0,'INVALID':1,'UNKNOWN':2}[answer['status']])
if __name__=='__main__':main()
