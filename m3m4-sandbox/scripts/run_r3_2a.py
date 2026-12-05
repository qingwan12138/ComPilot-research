"""Frozen 24-run entry. Default offline; execute only after native acceptance/review."""
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'m3m4-sandbox'))
from r3 import pilot


def parser():
    p=pilot.parser()
    p.add_argument('--execute',action='store_true')
    p.add_argument('--pilot-reviewed',action='store_true')
    for name in ('snapshot','pilot','tokenizer','gpu-receipt','reference-environment','native-acceptance'):
        p.add_argument('--'+name,type=Path)
    p.add_argument('--receipt-nonce')
    p.add_argument('--minimum-free-gib',type=float,default=8.)
    return p


def admission(a,config):
    if not a.pilot_reviewed:raise ValueError('formal R3.2A review release required')
    record=json.loads(a.native_acceptance.read_bytes())
    if (record.get('status')!='PASS' or record.get('config_sha256')!=pilot.config_hash(config)
            or record.get('certification_version')!=config['certification']['version']
            or record.get('boot_id')!=Path('/proc/sys/kernel/random/boot_id').read_text().strip()):
        raise ValueError('matching same-boot native acceptance required')
    return dict(record=record,sha256=pilot.file_hash(a.native_acceptance))


def main(argv=None):
    a=parser().parse_args(argv);config=pilot.effective_config(a);digest=pilot.require_frozen(config)
    if not a.execute:
        result=dict(config_sha256=digest,effective_config=config,execute=False)
        if a.out:a.out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
        else:print(json.dumps(result,indent=2))
        return
    if sys.platform!='linux':raise ValueError('provisioned Linux required')
    if subprocess.check_output(['git','status','--porcelain'],cwd=ROOT).strip():raise ValueError('clean reviewed commit required')
    for name in ('snapshot','pilot','tokenizer','gpu_receipt','reference_environment','native_acceptance'):
        value=getattr(a,name)
        if value is None:raise ValueError('missing '+name)
        setattr(a,name,value.resolve(strict=True))
    if a.out is None or not a.receipt_nonce:raise ValueError('fresh output and nonce required')
    a.out=a.out.resolve()
    if a.out.exists() or any(a.out.is_relative_to(p) or p.is_relative_to(a.out) for p in (ROOT,a.snapshot,a.pilot,a.tokenizer,a.native_acceptance)):
        raise ValueError('fresh isolated external output required')
    accepted=admission(a,config)
    from r3.tokenizer import load
    tokenizer,tokenizer_info=load(a.tokenizer)
    if tokenizer is None:raise ValueError('hash-pinned tokenizer unavailable')
    from scripts.stage2b1_native_recovery import bootstrap
    bootstrap(a.snapshot)
    from phase2_g import stage1d_environment as env
    from phase2_g.runner import _exclusive_native_run
    from phase2_g.messages import WindowedPost,read_bdouble
    from r3.runtime_v2 import open_native_v2,validate_runtime
    from r3.native import NativeBackend
    from r3.session import Journal
    m=config['model'];a.base_url='http://127.0.0.1:17604/v1'
    a.model=m['service_name'];a.revision=m['revision'];a.max_model_len=8192;a.timeout=120.
    a.out.mkdir();journal=Journal(a.out/'experiment.jsonl')
    def session_factory(spec,cfg):
        # run_batch owns policy; this wrapper owns the native lifetime.
        class NativeSession:
            def run(self):
                folder=a.out/spec['run_id'];folder.mkdir();sink=Journal(folder/'events.jsonl')
                args=SimpleNamespace(**dict(vars(a),kernel=spec['operator'],size=spec['size'],seed=spec['seed'],
                    out=folder,arm='A+G',run_id=spec['run_id'],resume=False,budget_axis='T',budget_limit=15,context_cap=8192))
                with open_native_v2(args) as runtime:
                    sink(dict(status='BASELINE_AND_ROOT_READY',certification=validate_runtime(runtime),
                        baseline=runtime.baseline[1:],certification_costs=runtime.binder.cost_snapshot()))
                    backend=NativeBackend(runtime,folder,sink)
                    if backend.root_access.audit.get('status')!='BOUND':raise ValueError('ROOT access binding missing')
                    from r3.cse import build_cse,compact
                    root_context=compact(build_cse(runtime.root_state,serial=0,program_id=spec['operator'],workload_size=spec['size'],
                        record=backend.root_access.record_for(runtime.root_state)))
                    access=root_context['access'];primitives=root_context['primitives']
                    tested=[r[primitives['columns'].index('tested')] for r in primitives['rows']]
                    if not (access['expressions'] and access['proven_dependences']=='UNKNOWN' and tested
                            and all(type(n) is int and n==0 for n in tested)):
                        raise ValueError('ROOT factual context assertions failed before any POST')
                    sink(dict(status='FIRST_POST_ROOT_ASSERTION',ROOT_ACCESS_BINDING='BOUND',
                        expression_count=len(access['expressions']),proven_dependences='UNKNOWN',native_tested=tested))
                    post=WindowedPost(arm='A+G',program=runtime.program_description,bdouble=read_bdouble(),tokenizer=tokenizer,
                        base_url=a.base_url,model=a.model,seed=spec['seed'],max_model_len=8192,reserved_output_tokens=512,
                        temperature=1.,top_p=1.,timeout=a.timeout)
                    session=pilot.make_session(spec,cfg,runtime.root_state,backend,post,sink=sink,root_access=backend.root_access)
                    return session.run()
        return NativeSession()
    with _exclusive_native_run(a.out):
        try:
            journal(dict(status='EXPERIMENT_STARTED',config_sha256=digest,effective_config=config,
                commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                native_acceptance=accepted,tokenizer=tokenizer_info))
            reference=json.loads(a.reference_environment.read_bytes())
            if env.library_identity(a)!=reference['libraries']:raise ValueError('library mismatch')
            flock=env.flock_check(a.out,pilot_lock=a.pilot/'timing.lock')
            environment=env.environment_check(a)
            if environment['actual_target']['targets']!=reference['actual_target']['targets']:raise ValueError('Target mismatch')
            if environment['model']['weight_sha256']!=m['fingerprints']:raise ValueError('model receipt differs from effective frozen model')
            journal(dict(status='PREFLIGHT_PASS',environment=environment,flock=flock,scope='outside search budgets'))
            results=pilot.run_batch(config,session_factory,journal)
            gate=dict(status='PASS',config_sha256=digest,runs=results,automatic_next_experiment=False)
        except BaseException as exc:
            gate=dict(status='FAIL',config_sha256=digest,error=repr(exc),automatic_next_experiment=False)
            raise
        finally:
            (a.out/'r3-2a-gate.json').write_text(json.dumps(gate,indent=2)+'\n',encoding='utf8')
            journal(dict(status='EXPERIMENT_FINISHED',gate=gate))
    print('Complete; paused for manual archive review')


if __name__=='__main__':main()
