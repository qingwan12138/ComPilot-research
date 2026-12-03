"""Two fixed-input native functional checks. No transport; never a search experiment."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

sys.dont_write_bytecode=True
SANDBOX=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SANDBOX))
FIXED_A='<schedule>comp00.Parallelize(L0)</schedule>'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fixed_proposal(serial,kind):
    return dict(control='APPLY_DELTA',base_state_id=f'S{serial}',state_version=serial,
        deltas=['comp00.Parallelize(L0)' if kind=='parallel' else 'comp01.Tile2D(L1,L2,8,16)'])


def validate_envelope(data):
    if (data.get('status')!='PASS' or data.get('http_requests')!=0
        or data.get('excluded_from_performance_statistics') is not True
        or data.get('automatic_pilot_start') is not False
        or [r.get('arm') for r in data.get('cases',[])]!=['A','C']):
        raise ValueError('supplement is not a complete zero-HTTP functional acceptance')
    for row in data['cases']:
        ledger=row.get('ledger',{})
        if (row.get('status')!='PASS' or row.get('finalizer',{}).get('status')!='PASS'
            or ledger.get('http')!=0 or not 1<=ledger.get('candidates',0)<=4):
            raise ValueError('supplement budget/Finalizer failed')


def validate_record(path,*,hardware,smoke_sha,head):
    from r2.export import p_coverage
    from r2.execution import ensure_safe_outcome
    path=Path(path);data=json.loads(path.read_bytes());validate_envelope(data)
    if data.get('hardware')!=hardware or data.get('smoke_gate_sha256')!=smoke_sha or data.get('commit')!=head:
        raise ValueError('supplement hardware/code/Smoke binding differs')
    root=path.parent
    for relative,digest in data.get('files',{}).items():
        p=(root/relative).resolve()
        if not p.is_relative_to(root.resolve()) or sha(p)!=digest:raise ValueError('supplement evidence seal differs')
    for case in data['cases']:
        result_name=case['arm']+'/result.json'
        if (result_name not in data.get('files',{}) or json.loads((root/result_name).read_bytes())!=case):
            raise ValueError('supplement case receipt differs')
        final_name=case['arm']+('/native/run/finalization/result.json' if case['arm']=='A' else '/finalization/result.json')
        if final_name not in data.get('files',{}) or json.loads((root/final_name).read_bytes())!=case['finalizer']:
            raise ValueError('supplement raw Finalizer receipt differs')
        name=case['arm']+'/events.jsonl'
        if name not in data.get('files',{}):raise ValueError('supplement raw events missing')
        events=[json.loads(line) for line in (root/name).read_text(encoding='utf8').splitlines()]
        if any(e.get('status') in ('POST_STARTED','POST_RECEIPT') for e in events):raise ValueError('unexpected HTTP')
        if case['arm']=='C':
            for event in events:
                if event.get('candidate_ordinal') is not None:ensure_safe_outcome(event)
                if event.get('status')=='FAILURE':raise ValueError('supplement native failure')
            if p_coverage(events)['status']!='PASS':raise ValueError('supplement P execution witness missing')
            if not any(e.get('mapping') for e in events):raise ValueError('supplement G11 mapping missing')
        else:
            rows=[e['row'] for e in events if e.get('status')=='A_FIXED_ATTEMPT']
            if len(rows)!=1 or rows[0]['response']!=FIXED_A:raise ValueError('fixed A input missing')
            row=rows[0];ensure_safe_outcome(row);delta=row['ledger_delta']
            if (delta['http_post']!=0 or delta['certified_transition']!=1
                or any(delta[k]<1 for k in ('B','V','E')) or row['validation']['validation_status']!='VALID'):
                raise ValueError('A native execution witness missing')
    return dict(path=path.name,sha256=sha(path),commit=data['commit'],status='PASS')


def run_case(arm,folder,runtime):
    from r2.core import Budget,Coordinator
    from r2.native import JsonlSink,NativeExecutor
    from r2.execution import ensure_safe_outcome,write
    from r2.export import p_coverage
    from phase2_g.runner import CompleteController
    sink=JsonlSink(folder/'events.jsonl');events=[]
    def log(row):
        sink(row);events.append(deepcopy(row))
    result=dict(arm=arm,status='FAIL');budget=Budget(0,4)
    try:
        if arm=='A':
            controller=CompleteController('A+',runtime.root_node,runtime.root_state,runtime.scope,runtime.config,
                folder/'controller',baseline=runtime.baseline)
            controller.runtime=runtime
            if hasattr(runtime,'guard_cache'):controller.cache=runtime.guard_cache(controller.cache)
            budget.candidate()
            row=controller.step(FIXED_A,http=0,engine=runtime.engine,build=runtime.build,
                verify=runtime.verify,measure=runtime.measure,bind_node=getattr(runtime,'bind_node',None))
            log(dict(status='A_FIXED_ATTEMPT',row=row));ensure_safe_outcome(row)
            delta=row['ledger_delta']
            if delta['certified_transition']!=1 or any(delta[k]<1 for k in ('B','V','E')):
                raise RuntimeError('fixed A did not complete native B/V/E')
            budget.record_cost(dict(B=delta['B'],V=delta['V'],E=delta['E'],physical_cost=delta))
            runtime.audit_evidence(controller)
            result['finalizer']=runtime.finalize(controller)
        else:
            driver=Coordinator('C',runtime.root_state,log,max_http_requests=0,max_candidate_attempts=4)
            budget=driver.budget;executor=NativeExecutor(runtime)
            for kind in ('parallel','tile'):
                proposal=fixed_proposal(driver.serials[driver.active.state_id],kind)
                rows=driver.process(proposal,executor,raw_text=json.dumps(proposal,sort_keys=True))
                if not rows or not all(r.get('validation_status')=='VALID' and r.get('E',0)>0 for r in rows):
                    raise RuntimeError('fixed C proposal did not complete native B/V/E')
            result['p_coverage']=p_coverage(events)
            if result['p_coverage']['status']!='PASS':raise RuntimeError('non-original P witness missing')
            result['finalizer']=executor.finalize(driver.incumbent,driver.best,folder/'finalization')
        if result['finalizer']['status']!='PASS':raise RuntimeError('FINALIZER_FAILED')
        result['status']='PASS'
    except Exception as exc:
        result['error']=repr(exc)
        if hasattr(exc,'r2_receipt'):log(dict(status='FAILURE',receipt=exc.r2_receipt))
        if hasattr(exc,'r2_finalizer'):result['finalizer']=exc.r2_finalizer
    result['ledger']=deepcopy(vars(budget));write(folder/'result.json',result)
    return result


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('out','snapshot','pilot','smoke-gate'):p.add_argument('--'+name,type=Path,required=True)
    args=p.parse_args(argv)
    from scripts.check_r2_freeze import verify
    verify()
    if sys.platform!='linux':raise ValueError('native Linux required')
    if subprocess.check_output(['git','status','--porcelain'],cwd=SANDBOX.parent).strip():raise ValueError('clean checkout required')
    args.out=args.out.resolve();args.snapshot=args.snapshot.resolve();args.pilot=args.pilot.resolve();args.smoke_gate=args.smoke_gate.resolve()
    if args.out.exists() or any(args.out.is_relative_to(x) for x in (SANDBOX.parent,args.snapshot,args.pilot,args.smoke_gate.parent)):
        raise ValueError('fresh isolated output required')
    from scripts.stage2b1_native_recovery import bootstrap
    bootstrap(args.snapshot)
    from phase2_g import stage1d_environment as env
    from phase2_g.native_runner import open_native
    from phase2_g.runner import _exclusive_native_run
    from r2.execution import write
    gate=json.loads(args.smoke_gate.read_bytes());preflight=json.loads((args.smoke_gate.parent/'preflight.json').read_bytes())
    anchor=json.loads((SANDBOX/'configs/r2-pilot.frozen.json').read_bytes())['smoke_coverage_waiver']
    if sha(args.smoke_gate)!=anchor['gate_sha256']:raise ValueError('original Smoke seal mismatch')
    hardware=env.hardware();libraries=env.library_identity(args)
    if hardware!=gate['hardware'] or libraries!=preflight['environment']['libraries']:
        raise ValueError('hot machine hardware/boot/libraries changed; stop')
    args.out.mkdir()
    result=dict(status='FAIL',commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=SANDBOX.parent,text=True).strip(),
        hardware=hardware,libraries=libraries,smoke_gate_sha256=sha(args.smoke_gate),http_requests=0,
        excluded_from_performance_statistics=True,automatic_pilot_start=False,cases=[],
        noise=dict(source='original Smoke same boot; not rerun',receipt=preflight['environment']['noise']))
    with _exclusive_native_run(args.out):
        try:
            result['flock']=env.flock_check(args.out,pilot_lock=args.pilot/'timing.lock')
            for arm in ('A','C'):
                folder=args.out/arm;folder.mkdir()
                native=SimpleNamespace(**dict(vars(args),out=folder,kernel='gemm',size='MEDIUM',seed=5,
                    arm='A+' if arm=='A' else 'A+G',run_id='gemm-functional-'+arm,resume=False,
                    budget_axis='T',budget_limit=3,context_cap=8192))
                with open_native(native) as runtime:case=run_case(arm,folder,runtime)
                result['cases'].append(case)
                if case['status']!='PASS':raise RuntimeError('functional case failed; no selective rerun')
            result['status']='PASS';validate_envelope(result)
        except Exception as exc:result.update(status='FAIL',error=repr(exc))
        result['files']={str(f.relative_to(args.out)).replace('\\','/'):sha(f) for f in sorted(args.out.rglob('*')) if f.is_file()}
        write(args.out/'supplement-gate.json',result)
    if result['status']=='PASS':validate_record(args.out/'supplement-gate.json',hardware=hardware,smoke_sha=sha(args.smoke_gate),head=result['commit'])
    (args.out/'supplement-report.md').write_text('# GEMM A/C supplemental functional acceptance\n\n'
        +'Excluded from performance statistics. HTTP/LLM = 0. Original Smoke remains UNKNOWN. Pilot requires human authorization.\n\n'
        +'```json\n'+json.dumps(result,ensure_ascii=False,indent=2)+'\n```\n',encoding='utf8')
    print(result['status']+': '+str(args.out),flush=True)
    return 0 if result['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
