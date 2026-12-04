"""R3.1C staged smoke; default is offline plan, native/HTTP requires --execute."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'m3m4-sandbox'))
CONFIG=ROOT/'m3m4-sandbox/r3/smoke.json'

def plan(stage,seed=None,kernels=None):
    config=json.loads(CONFIG.read_bytes())
    available=config['stages'][stage]
    if kernels is not None and (len(kernels)!=len(set(kernels)) or not set(kernels)<=set(available)):
        raise ValueError('subset must contain unique kernels from the selected stage')
    return dict(stage=stage,execute=False,config_sha256=sha256(CONFIG.read_bytes()).hexdigest(),
        runs=[dict(kernel=k,size=config['size'],seed=config['seed'] if seed is None else seed,cse_enabled=True,
            max_http_requests=config['max_http_requests'],max_candidate_attempts=config['max_candidate_attempts']) for k in available if kernels is None or k in kernels],
        automatic_next_stage=False)

def assert_root_before_post(session,backend,sink):
    receipt=dict(event='FIRST_POST_ROOT_ASSERTION',status='FAIL')
    try:
        request=session.request();c=request['compiler_semantic_environment']
        binding=backend.root_access.audit['status'];access=c['access'];p=c['primitives']
        tested=[row[p['columns'].index('tested')] for row in p['rows']]
        expressions=access['expressions'];dependences=access['proven_dependences']
        receipt.update(ROOT_ACCESS_BINDING=binding,expression_count=len(expressions),
            proven_dependences=dependences,native_tested=tested)
        if not (binding=='BOUND' and expressions and dependences=='UNKNOWN' and tested
                and all(type(n) is int and n==0 for n in tested)):
            raise RuntimeError('first POST ROOT CSE assertions failed')
        prepared=session.post.prepare(request,post_index=0)
        receipt.update(input_tokens=prepared['input_tokens'],
            payload_sha256=sha256(json.dumps(prepared['payload'],sort_keys=True,separators=(',',':')).encode()).hexdigest(),status='PASS')
    except Exception as exc:
        receipt['error']=repr(exc);raise RuntimeError('first POST blocked: '+str(exc)) from exc
    finally:sink(receipt)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',choices=['sentinel','remaining'],default='sentinel')
    p.add_argument('--execute',action='store_true');p.add_argument('--sentinel-reviewed',action='store_true')
    for k in ('out','snapshot','pilot','tokenizer','gpu-receipt','reference-environment','sentinel-gate'):p.add_argument('--'+k,type=Path)
    p.add_argument('--receipt-nonce');p.add_argument('--minimum-free-gib',type=float,default=8.)
    p.add_argument('--seed',type=int,default=101)
    p.add_argument('--kernels',nargs='+',help='Explicit subset in frozen stage order')
    a=p.parse_args(argv);planned=plan(a.stage,a.seed,a.kernels)
    if not a.execute:print(json.dumps(planned,indent=2));return
    if sys.platform!='linux':raise ValueError('--execute requires provisioned Linux')
    if subprocess.check_output(['git','status','--porcelain'],cwd=ROOT).strip():raise ValueError('clean reviewed commit required')
    for k in ('snapshot','pilot','tokenizer','gpu_receipt','reference_environment'):
        v=getattr(a,k)
        if v is None:raise ValueError('missing '+k)
        setattr(a,k,v.resolve(strict=True))
    if not a.receipt_nonce or a.out is None:raise ValueError('fresh nonce and output required')
    a.out=a.out.resolve()
    if a.out.exists() or any(a.out.is_relative_to(x) for x in (ROOT,a.snapshot,a.pilot)):
        raise ValueError('fresh external output directory required')
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    if a.stage=='remaining':
        if not a.sentinel_reviewed or not a.sentinel_gate:raise ValueError('manual Sentinel approval and gate required')
        gate=json.loads(a.sentinel_gate.read_bytes())
        accepted_commit=head
        if a.kernels and gate.get('commit')!=head:
            parent=subprocess.check_output(['git','rev-parse','HEAD^'],cwd=ROOT,text=True).strip()
            changed=set(subprocess.check_output(['git','diff','--name-only',parent,head],cwd=ROOT,text=True).splitlines())
            if gate.get('commit')==parent and changed<= {'m3m4-sandbox/scripts/run_r3_1c.py','m3m4-sandbox/tests/test_r3_subset_cli.py'}:
                accepted_commit=parent
        if gate.get('status')!='PASS' or gate.get('stage')!='sentinel' or gate.get('commit')!=accepted_commit or gate.get('config_sha256')!=planned['config_sha256']:
            raise ValueError('Sentinel gate does not match current reviewed execution')
    config=json.loads(CONFIG.read_bytes());m=config['model']
    a.base_url='http://127.0.0.1:17604/v1';a.model=m['model'];a.revision=m['revision'];a.max_model_len=m['max_model_len'];a.timeout=120.
    from scripts.stage2b1_native_recovery import bootstrap
    bootstrap(a.snapshot)
    from phase2_g import stage1d_environment as env
    from phase2_g.native_runner import open_native
    from phase2_g.runner import _exclusive_native_run
    from phase2_g.messages import WindowedPost,load_tokenizer,read_bdouble
    from r3.session import Session,Journal
    from r3.native import NativeBackend
    a.out.mkdir();journal=Journal(a.out/'experiment.jsonl');results=[];failure=None
    with _exclusive_native_run(a.out):
        try:
            journal(dict(status='PREFLIGHT_STARTED',online_candidates=0,llm_requests=0,
                noise_controls=['gemm/MEDIUM/1T','gemm/MEDIUM/4T','3mm/MEDIUM/1T','3mm/MEDIUM/4T'],
                planned_physical_timer_calls=300,physical_bve_counts='UNKNOWN until frozen raw receipts',scope='environment-only, separate from online candidate budget'))
            reference=json.loads(a.reference_environment.read_bytes())
            if env.library_identity(a)!=reference['libraries']:raise ValueError('frozen libraries differ')
            flock=env.flock_check(a.out,pilot_lock=a.pilot/'timing.lock');environment=env.environment_check(a)
            if environment['actual_target']['targets']!=reference['actual_target']['targets']:raise ValueError('Target mismatch')
            journal(dict(status='PREFLIGHT_PASS',environment=environment,flock=flock))
            tokenizer=load_tokenizer(a.tokenizer)
            for spec in planned['runs']:
                folder=a.out/spec['kernel'];folder.mkdir();sink=Journal(folder/'events.jsonl')
                args=SimpleNamespace(**dict(vars(a),**spec,out=folder,arm='A+G',run_id=str(folder),resume=False,budget_axis='T',budget_limit=6,context_cap=8192))
                with open_native(args) as runtime:
                    backend=NativeBackend(runtime,folder,sink)
                    post=WindowedPost(arm='A+G',program=runtime.program_description,bdouble=read_bdouble(),tokenizer=tokenizer,
                        base_url=a.base_url,model=m['model'],seed=spec['seed'],max_model_len=8192,reserved_output_tokens=m['max_output_tokens'],
                        temperature=m['temperature'],top_p=m['top_p'],timeout=a.timeout)
                    session=Session(runtime.root_state,backend,post,program_id=spec['kernel'],cse_enabled=True,
                        http_limit=spec['max_http_requests'],candidate_limit=spec['max_candidate_attempts'],sink=sink,root_access=backend.root_access)
                    assert_root_before_post(session,backend,sink)
                    result=session.run();coverage=any(r.get('validation_status')=='VALID' and r.get('E',0)>0 for r in session.f.log)
                    results.append(dict(kernel=spec['kernel'],native_coverage=coverage,**result))
                    if not coverage:raise RuntimeError('native coverage UNKNOWN; stop without selective retry')
        except BaseException as exc:failure=repr(exc)
        finally:
            complete=len(results)==len(planned['runs']) and all(r.get('status')=='PASS' and r.get('native_coverage') for r in results)
            if not complete and failure is None:failure='incomplete stage evidence'
            gate=dict(status='FAIL' if failure else 'PASS',error=failure,commit=head,config_sha256=planned['config_sha256'],
                stage=a.stage,runs=results,automatic_next_stage=False)
            (a.out/'r3-1c-gate.json').write_bytes((json.dumps(gate,indent=2)+'\n').encode());journal(dict(status='EXPERIMENT_FINISHED',gate=gate))
    if failure:raise SystemExit(failure)
    print('PASS; paused for manual review, no next stage started')

if __name__=='__main__':main()
