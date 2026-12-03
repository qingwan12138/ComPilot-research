"""R2 smoke/pilot driver. Default is offline plan; --execute explicitly enables native/HTTP."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

sys.dont_write_bytecode=True
SANDBOX=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SANDBOX))
from r2.execution import plan,validate_waiver_options,validate_smoke_gate,experiment_record


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=('smoke','pilot'),required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--execute',action='store_true')
    p.add_argument('--allow-smoke-unknown-coverage',action='store_true')
    p.add_argument('--smoke-waiver-reason')
    p.add_argument('--max-http-requests',type=int)
    p.add_argument('--max-candidate-attempts',type=int)
    for name in ('snapshot','pilot','tokenizer','gpu-receipt','reference-environment','smoke-gate','smoke-supplement'):
        p.add_argument('--'+name,type=Path)
    p.add_argument('--receipt-nonce')
    p.add_argument('--minimum-free-gib',type=float,default=8.)
    return p


def main(argv=None):
    args=parser().parse_args(argv)
    validate_waiver_options(args.mode,args.allow_smoke_unknown_coverage,args.smoke_waiver_reason)
    from scripts.check_r2_freeze import verify
    manifest=json.loads((SANDBOX/'configs/r2-pilot.frozen.json').read_bytes());verify()
    rows=plan(args.mode,manifest,args.max_http_requests,args.max_candidate_attempts)
    if not args.execute:
        print(json.dumps(dict(experiment_mode=args.mode,execute=False,runs=rows),indent=2));return
    if sys.platform!='linux':raise ValueError('native execution requires provisioned Linux; default plan is offline')
    for name in ('snapshot','pilot','tokenizer','gpu_receipt','reference_environment'):
        value=getattr(args,name)
        if value is None:raise ValueError('missing --'+name.replace('_','-'))
        setattr(args,name,value.resolve(strict=True))
    if not args.receipt_nonce:raise ValueError('fresh model receipt nonce required')
    if args.mode=='pilot' and (args.smoke_gate is None or not args.smoke_gate.is_file()):
        raise ValueError('pilot requires an existing manually accepted --smoke-gate before preflight')
    args.out=args.out.resolve()
    protected=(SANDBOX.parent,args.snapshot,args.pilot,args.tokenizer,args.reference_environment.parent)
    if any(args.out.is_relative_to(p) for p in protected):raise ValueError('output must be outside repository, frozen inputs and reference evidence')
    if args.out.exists():raise ValueError('fresh output directory required; no automatic resume/rerun')
    if subprocess.check_output(['git','status','--porcelain'],cwd=SANDBOX.parent).strip():raise ValueError('code checkout must be clean')
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=SANDBOX.parent,text=True).strip()
    from scripts.stage2b1_native_recovery import bootstrap
    bootstrap(args.snapshot)
    from phase2_g import stage1d_environment as env
    from phase2_g.native_runner import open_native
    from phase2_g.runner import _exclusive_native_run
    from phase2_g.messages import WindowedPost,load_tokenizer,read_bdouble
    from r2.execution import run_one,write
    from r2.export import export_experiment,smoke_summary,p_coverage
    model=manifest['frozen_model']
    args.base_url='http://127.0.0.1:17604/v1';args.model=model['model'];args.revision=model['revision']
    args.max_model_len=model['max_model_len'];args.timeout=120.
    waiver=None
    if args.mode=='pilot':
        waiver=validate_smoke_gate(args.smoke_gate,head=head,manifest=manifest,hardware=env.hardware(),
            allow_unknown=args.allow_smoke_unknown_coverage,reason=args.smoke_waiver_reason,supplement=args.smoke_supplement)
    args.out.mkdir()
    index=experiment_record(args.mode,head,manifest,rows,waiver)
    write(args.out/'experiment.json',index)
    failure=None;ends=[]
    with _exclusive_native_run(args.out):
        try:
            flock=env.flock_check(args.out,pilot_lock=args.pilot/'timing.lock')
            reference=json.loads(args.reference_environment.read_bytes())
            # Fail before compilation/noise/model POST if installed libraries differ.
            if env.library_identity(args)!=reference['libraries']:raise ValueError('native libraries differ from accepted reference')
            environment=env.environment_check(args)
            if environment['actual_target']['targets']!=reference['actual_target']['targets']:
                raise ValueError('actual Target differs from accepted reference')
            write(args.out/'preflight.json',dict(status='PASS',environment=environment,flock=flock))
            if args.mode=='pilot':
                checked=validate_smoke_gate(args.smoke_gate,head=head,manifest=manifest,hardware=environment['hardware']['actual'],
                    allow_unknown=args.allow_smoke_unknown_coverage,reason=args.smoke_waiver_reason,supplement=args.smoke_supplement)
                if checked!=waiver:raise ValueError('smoke waiver changed during preflight')
            tokenizer=load_tokenizer(args.tokenizer)
            for spec in rows:
                folder=args.out/'runs'/spec['id']
                native=SimpleNamespace(**dict(vars(args),out=folder,kernel=spec['kernel'],size=spec['size'],seed=spec['seed'],
                    arm='A+' if spec['arm']=='A' else 'A+G',run_id=spec['id'],resume=False,
                    budget_axis='T',budget_limit=spec['max_http_requests'] or 30,context_cap=args.max_model_len))
                with open_native(native) as runtime:
                    post=None if spec['arm']=='D' else WindowedPost(arm=native.arm,program=runtime.program_description,
                        bdouble=read_bdouble(),tokenizer=tokenizer,base_url=args.base_url,model=args.model,seed=spec['seed'],
                        max_model_len=args.max_model_len,reserved_output_tokens=model['max_output_tokens'],
                        temperature=model['temperature'],top_p=model['top_p'],timeout=args.timeout)
                    end=run_one(spec,folder,runtime,post,mode=args.mode)
                    ends.append(end)
                    if end['result']!='PASS':raise RuntimeError('run failed; no selective rerun: '+spec['id'])
        except Exception as exc:failure=repr(exc)
        finally:
            result=dict(status='FAIL' if failure else 'PASS',error=failure,completed_runs=len(ends))
            if waiver is not None:result['smoke_waiver']=waiver
            write(args.out/'experiment-end.json',result)
            exported=export_experiment(args.out)
            write(args.out/'normalized-evidence.json',exported)
    if args.mode=='smoke':
        result=smoke_summary(exported['runs'])
        native_ok=all(any(e['g3_status']=='CERTIFIED' and e['validation_status']=='VALID' and e.get('E',0)>0
                         for e in r['attempts']) for r in exported['runs'])
        p_ok=True;p_receipts={}
        for spec in rows:
            if spec['arm']=='C':
                path=args.out/'runs'/spec['id']/'events.jsonl'
                events=[json.loads(line) for line in path.read_text(encoding='utf8').splitlines()] if path.exists() else []
                p_receipts[spec['id']]=p_coverage(events)
                p_ok &= p_receipts[spec['id']]['status']=='PASS'
        tokens_ok=all(r['input_tokens'] is not None and r['output_tokens'] is not None for r in exported['runs'])
        gate=dict(status='FAIL' if failure else ('PASS' if result['status']=='PASS' and native_ok and p_ok and tokens_ok else 'UNKNOWN'),
                  commit=head,manifest_sha256=manifest['sha256'],hardware=environment['hardware']['actual'] if not failure else None,
                  native_coverage=native_ok,p_expansion_coverage=p_ok,token_accounting=tokens_ok,
                  p_execution_receipts=p_receipts,
                  automatic_pilot_start=False)
        write(args.out/'r2-smoke-gate.json',gate)
        if gate['status']!='PASS':failure=failure or 'smoke native coverage UNKNOWN'
        write(args.out/'experiment-end.json',dict(status='FAIL' if failure else 'PASS',error=failure,
            completed_runs=len(ends),smoke_gate_status=gate['status']))
        exported=export_experiment(args.out)
        write(args.out/'normalized-evidence.json',exported)
    # Same statistics entry point used by local tests; no automatic next experiment.
    command=[sys.executable,'-B',str(SANDBOX/'scripts/summarize_r2.py'),'--input',str(args.out/'normalized-evidence.json'),
             '--out',str(args.out/'summary')]
    subprocess.run(command,check=True)
    subprocess.run(command+['--check'],check=True)
    if failure:raise SystemExit('STOP: '+failure)
    print('PASS: '+args.mode+' finished; paused for manual review')


if __name__=='__main__':main()
