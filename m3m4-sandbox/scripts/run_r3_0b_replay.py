"""R3.0B: five sealed same-parent P-v1/v2 cohorts, no model transport.

Default: verify inputs and print an offline plan. --execute is Linux-only and
binds the frozen native executor directly. No alternate backend/Mock CLI exists.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

sys.dont_write_bytecode=True
REPO=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(REPO/'m3m4-sandbox'))
BASE='02456f49622d091c9305ea5e1f75b6320856c844'
PARAMETER_BLOB='75bb78d53bbd2ba4dce83e8a23d3a5e711e91628'
CASES=(('01-gemm-MEDIUM-s17-C','c10'),('08-gemm-MEDIUM-s89-C','c1'),
       ('08-gemm-MEDIUM-s89-C','c7'),('08-gemm-MEDIUM-s89-C','c13'),('24-3mm-MEDIUM-s17-C','c6'))


def require(condition,message):
    if not condition:raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    data=json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False,default=lambda v:v.to_dict())+'\n'
    with path.open('w',encoding='utf8',newline='\n') as f:f.write(data);f.flush();os.fsync(f.fileno())


def instantiate_pair(parent,response,serial):
    from r2.core import normalize,instantiate as v1
    from r3.parameters import instantiate as v2
    from phase2_g.transition import native_submission,_resolve_external
    normalized,mapping=normalize(parent,serial,response,enabled=True,expected_base_id=parent.state_id)
    slots=[];receipts={}
    for arm,fn in (('v1',v1),('v2',v2)):
        kw={'enabled':True} if arm=='v1' else {}
        plans,receipts[arm]=fn(parent,serial,normalized,remaining=4,**kw)
        require(1<=len(plans)<=4 and plans[0]==normalized,'original or four-slot constraint changed')
        for index,plan in enumerate(plans):
            actions=_resolve_external(parent,native_submission(parent,serial,{k:v for k,v in plan.items() if k!='control'}))
            full=[*parent.prefix,*(action.render(parameters) for action,parameters in actions)]
            slots.append(dict(arm=arm,index=index,original=index==0,proposal=plan,full_schedule=full,
                candidate_id=digest(full),parent_state_id=parent.state_id,native_status='UNKNOWN'))
    return dict(slots=slots,unique_candidates=len({s['candidate_id'] for s in slots}),mapping=mapping,instantiation=receipts)


def prepare_plan(archive):
    from scripts.regress_r3_offline import inventory
    from phase2_g.state import State
    root,seal=inventory(archive);groups=[]
    for run,cohort in CASES:
        source=root/'runs'/run/'events.jsonl'
        states={};incumbent=None;initial=None;found=None
        for line,text in enumerate(source.read_text(encoding='utf8').splitlines(),1):
            row=json.loads(text)
            for field in ('root_state','certified_state'):
                if isinstance(row.get(field),dict):
                    state=State.from_dict(row[field]);states[state.state_id]=state
                    if field=='root_state':initial=state;incumbent=state.state_id
            if row['status']=='COHORT_COMPLETE':incumbent=row['incumbent']
            if row['status']=='PARAMETER_COHORT' and row['cohort_id']==cohort:
                parent=states[row['base_state_id']];original=row['original_response'];serial=original['state_version']
                pair=instantiate_pair(parent,original,serial)
                require([s['proposal'] for s in pair['slots'] if s['arm']=='v1']==row['planned_proposals'],'P v1 differs from sealed proposals')
                found=dict(id=run+'/'+cohort,run=run,cohort=cohort,kernel=run.split('-')[1],seed=int(run.split('-')[3][1:]),
                    parent=parent.to_dict(),root=initial.to_dict(),historical_incumbent=states[incumbent].to_dict(),
                    original_response=original,raw_model_text=row['raw_model_text'],serial=serial,
                    source=dict(path=source.relative_to(root).as_posix(),line=line,sha256=sha(source)),**pair)
                break
        require(found is not None,'missing frozen cohort '+run+'/'+cohort);groups.append(found)
    require(sum(len(g['slots']) for g in groups)<=40,'candidate slot budget exceeded')
    return dict(schema='r3-0b-v1',mode='OFFLINE_PLAN',native_results='UNKNOWN',http_requests=0,
        baseline=BASE,archive=seal,groups=groups,planned_slots=sum(len(g['slots']) for g in groups),
        unique_candidates=sum(g['unique_candidates'] for g in groups),
        policy=dict(arms=['v1','v2'],max_candidates_per_arm_cohort=4,driver_affinity=[1,3,5,7],
            timing_affinity=[4,2,6,0],threads=4,share='identical complete schedule within one cohort only',
            elf_policy='measure distinct schedules independently; report ELF equivalence without state merging',
            confirmation='parent, original, each arm best VALID measured candidate, all non-original improvements, same-machine historical incumbent',
            native_retry=False,automatic_resume=False,noise_gates=4,cohort_order=[r+'/'+c for r,c in CASES]))


def valid(row):
    return (row.get('validation_status')=='VALID' and row.get('measurement_status') in ('CONFIRMED','UNCONFIRMED')
            and type(row.get('speedup')) in (int,float) and math.isfinite(row['speedup']) and row['speedup']>0)


def confirmation_selection(slots,rows,parent_speed):
    chosen=defaultdict(list)
    for arm in ('v1','v2'):
        arm_slots=[s for s in slots if s['arm']==arm]
        original=next((s['candidate_id'] for s in arm_slots if s['original']),None)
        if original and valid(rows[original]):chosen[original].append('original:'+arm)
        eligible=[s['candidate_id'] for s in arm_slots if valid(rows[s['candidate_id']])]
        if eligible:chosen[max(eligible,key=lambda k:rows[k]['speedup'])].append('arm_best:'+arm)
        for slot in arm_slots:
            key=slot['candidate_id'];r=rows[key]
            if slot['original'] or not valid(r):continue
            if r['speedup']>parent_speed:chosen[key].append('above_parent:'+arm)
            if original and valid(rows[original]) and r['speedup']>rows[original]['speedup']:
                chosen[key].append('above_original:'+arm)
    return dict(chosen)


def comparisons(group):
    def final(key):
        r=group.get('finalizers',{}).get(key,{}).get('result',{})
        return r.get('final_confirmed_speedup') if r.get('status')=='PASS' else None
    parent=group['controls']['parent'];inc=group['controls']['historical_incumbent']
    result={}
    for arm in ('v1','v2'):
        slots=[s for s in group['slots'] if s['arm']==arm]
        original=next(s['candidate_id'] for s in slots if s['original'])
        rows=group['candidates'];others={s['candidate_id'] for s in slots if not s['original']}
        def above_search(reference):
            if not valid(reference):return 'UNKNOWN'
            return any(valid(rows[k]) and rows[k]['speedup']>reference['speedup'] for k in others)
        def above_final(reference):
            threshold=final(reference)
            if threshold is None:return 'UNKNOWN'
            return any(final(k) is not None and final(k)>threshold for k in others)
        result[arm]=dict(planned_slots=len(slots),unique_candidates=len({s['candidate_id'] for s in slots}),
            non_original_search_above_original=above_search(rows[original]),
            non_original_search_above_parent=above_search(parent['receipt']),
            non_original_final_above_original=above_final(original),
            non_original_final_above_parent=above_final(parent['candidate_id']),
            non_original_final_above_historical_incumbent=above_final(inc['candidate_id']))
        incumbent_final=final(inc['candidate_id'])
        result[arm]['incumbent_refresh_evidence']=('UNKNOWN' if incumbent_final is None else any(
            final(k) is not None and final(k)>1.02*incumbent_final and
            rows[k].get('elf_sha256')!=inc['receipt'].get('elf_sha256') for k in others))
    return result


def render_result(report):
    lines=['# R3.0B native replay', '', 'Status: '+report['status'],
        'Fresh same-boot measurements only. Strict greater-than comparisons are point estimates, not significance claims.',
        '', '| Cohort | Arm / slot | Delta | Status | ELF / bytes | Search speedup | Final speedup |', '|---|---|---|---|---|---:|---:|']
    for group in report.get('groups',[]):
        for slot in group['slots']:
            key=slot['candidate_id'];row=group['candidates'].get(key,{})
            final=group.get('finalizers',{}).get(key,{}).get('result',{})
            lines.append(f"| {group['id']} | {slot['arm']}/{slot['index']} | {'; '.join(slot['proposal']['deltas'])} | {row.get('status','UNKNOWN')} | {row.get('elf_sha256','UNKNOWN')} / {row.get('elf_bytes','UNKNOWN')} | {row.get('speedup','UNKNOWN')} | {final.get('final_confirmed_speedup','NOT_CONFIRMED')} |")
    lines+=['','| Cohort | Independent Finalizer roles | Status | Speedup | Raw result |','|---|---|---|---:|---|']
    for group in report.get('groups',[]):
        for key,row in group.get('finalizers',{}).items():
            lines.append(f"| {group['id']} | {', '.join(row['reasons'])} | {row['result'].get('status','UNKNOWN')} | {row['result'].get('final_confirmed_speedup','UNKNOWN')} | {row.get('receipt',{}).get('path','partial evidence')} |")
    return '\n'.join(lines)+'\n'


def check_output(out,protected):
    out=Path(out).resolve()
    require(not out.exists(),'output exists: no automatic resume or rerun')
    for p in protected:
        p=Path(p).resolve()
        require(not(out.is_relative_to(p) or p.is_relative_to(out)),'output overlaps protected input')


def evidence_reference(path,out):
    path=Path(path).resolve();out=Path(out).resolve()
    require(path.is_file() and path.is_relative_to(out),'receipt is not a fresh run-local file')
    return dict(path=path.relative_to(out).as_posix(),sha256=sha(path),bytes=path.stat().st_size)


def seal(out):
    rows=[evidence_reference(p,out) for p in sorted(Path(out).rglob('*')) if p.is_file() and p.name!='evidence-inventory.json']
    write(Path(out)/'evidence-inventory.json',dict(files=rows,inventory_sha256=digest(rows)))
    return len(rows)


def require_linux():require(sys.platform=='linux','--execute requires Linux CPU')


def no_network(event,args):
    if event.startswith(('socket.connect','socket.getaddrinfo','socket.gethostbyname','socket.sendto')):
        raise PermissionError('R3.0B forbids network/model access')
    if event=='subprocess.Popen' and Path(os.fsdecode(args[0])).name in {'ssh','scp','curl','wget'}:
        raise PermissionError('R3.0B forbids remote commands')


def check_code(clean=False):
    def git(*args):return subprocess.check_output(['git',*args],cwd=REPO,text=True).strip()
    require(git('hash-object','m3m4-sandbox/r3/parameters.py')==PARAMETER_BLOB,'P v2 changed')
    paths=git('ls-tree','-r','--name-only',BASE,'--','m3m4-sandbox/r2','m3m4-sandbox/phase2_g',
              'm3m4-sandbox/phase2_stage1a','m3m4-sandbox/m3_search','m3m4-sandbox/m4_static',
              'm3m4-sandbox/configs','m3m4-sandbox/r3','m3m4-sandbox/stage2a_manifest.frozen.json',
              'm3m4-sandbox/scripts/stage2b1_native_recovery.py','m3m4-sandbox/scripts/regress_r3_offline.py').splitlines()
    require(not git('diff',BASE,'--',*paths),'frozen native/framework inputs changed')
    if clean:require(not git('status','--porcelain'),'native execution requires clean committed code')
    return git('rev-parse','HEAD')


def source_fingerprints():
    paths=subprocess.check_output(['git','ls-tree','-r','--name-only',BASE,'--','m3m4-sandbox/r2',
        'm3m4-sandbox/r3','m3m4-sandbox/phase2_g','m3m4-sandbox/phase2_stage1a',
        'm3m4-sandbox/m3_search','m3m4-sandbox/m4_static','m3m4-sandbox/configs',
        'm3m4-sandbox/stage2a_manifest.frozen.json','m3m4-sandbox/scripts/stage2b1_native_recovery.py',
        'm3m4-sandbox/scripts/regress_r3_offline.py'],cwd=REPO,text=True).splitlines()
    return {name:sha(REPO/name) for name in paths}


def native_args(args,out,kernel,seed):
    return SimpleNamespace(out=out,snapshot=args.snapshot,pilot=args.pilot,kernel=kernel,size='MEDIUM',seed=seed,
          arm='A+G',resume=False,run_id='r3-0b-'+out.name,budget_axis='T',budget_limit=1,context_cap=8192)


def assert_boot(boot):
    require(Path('/proc/sys/kernel/random/boot_id').read_text().strip()==boot,'boot changed during replay')


class NativeMeter:
    """Transparent observers delegate to the original frozen physical methods."""
    def __init__(self,runtime,folder):
        self.runtime=runtime;self.folder=folder;self.phase='setup';self.counts=defaultdict(Counter);self.originals=[]
    def __enter__(self):
        for owner,name,metric in ((self.runtime.b,'compile','B'),(self.runtime.b.measure,'verify','V'),
                                  (self.runtime.b.measure,'paired','E'),(self.runtime.b.measure,'read','kernel_samples')):
            original=getattr(owner,name);self.originals.append((owner,name,original))
            def wrapped(*args,_fn=original,_metric=metric,**kwargs):
                self.counts[self.phase][_metric]+=1;start=time.monotonic();error=None;returned=None
                self.folder.mkdir(parents=True,exist_ok=True)
                with (self.folder/'physical-calls.jsonl').open('a',encoding='utf8') as f:
                    f.write(json.dumps(dict(phase=self.phase,metric=_metric,status='STARTED'))+'\n');f.flush();os.fsync(f.fileno())
                write(self.folder/'physical-ledger.json',dict(self.counts))
                try:returned=_fn(*args,**kwargs);return returned
                except Exception as exc:error=repr(exc);raise
                finally:
                    self.folder.mkdir(parents=True,exist_ok=True)
                    with (self.folder/'physical-calls.jsonl').open('a',encoding='utf8') as f:
                        f.write(json.dumps(dict(phase=self.phase,metric=_metric,status='ERROR' if error else 'RETURNED',seconds=time.monotonic()-start,error=error,
                            raw=returned if _metric in ('V','kernel_samples') else None))+'\n');f.flush();os.fsync(f.fileno())
                    write(self.folder/'physical-ledger.json',dict(self.counts))
            setattr(owner,name,wrapped)
        return self
    def __exit__(self,*args):
        for owner,name,original in reversed(self.originals):setattr(owner,name,original)


def preflight(args,root):
    import yaml
    from phase2_g import stage1d_environment as env
    from phase2_g.native_runner import open_native,PINNED_NATIVE_SOURCES
    from scripts.stage2b1_native_recovery import target_probe_3mm
    from phase2_g.stage1d_native_checks import noise_check
    reference=json.loads((root/'environment-fingerprint.json').read_bytes());report={}
    try:
        for name,expected in PINNED_NATIVE_SOURCES.items():require(sha(args.snapshot/name)==expected,'frozen native input changed: '+name)
        actual=env.hardware();report['hardware']=env.check_hardware(actual,yaml.safe_load((args.snapshot/'target_profile.yaml').read_text())['target_profile'])
        report['libraries']=env.library_identity(args)
        require(report['libraries']==reference['libraries'],'library fingerprints differ from sealed environment')
        report['execution_profile']=yaml.safe_load((args.pilot/'native-work/execution_profile.yaml').read_text())['execution_profile']
        require(report['execution_profile']==reference['execution_profile'],'execution profile changed')
        require(shutil.disk_usage(args.out).free>=args.minimum_free_gib*2**30,'insufficient free disk')
        report['toolchain']=env.toolchain_identity(args.snapshot);report['inputs']=env.frozen_input_identity(args)
        report['flock']=env.flock_check(args.out,pilot_lock=args.pilot/'timing.lock')
        report['target']={'gemm':env.target_probe(args),'3mm':target_probe_3mm(args)}
        @contextmanager
        def observed_noise(case):
            assert_boot(actual['boot_id'])
            with open_native(case) as runtime, NativeMeter(runtime,case.out) as meter:
                meter.phase='noise'
                try:yield runtime
                finally:
                    write(case.out/'root.json',runtime.root_state.to_dict())
                    write(case.out/'certification-costs.json',runtime.engine.cost_snapshot())
        report['noise']=noise_check(SimpleNamespace(**vars(args),max_model_len=8192),open_runtime=observed_noise)
        require(set(report['noise']['groups'])=={'gemm/1T','gemm/4T','3mm/1T','3mm/4T'},'4/4 noise gates required')
        report.update(status='PASS',boot_id=actual['boot_id'],noise_gates_passed=4)
        return report
    finally:write(args.out/'preflight.json',report)


def record_product(runtime,state,folder,out):
    """Fresh parent/control B/V/E through the frozen runtime, never archived timing."""
    row=dict(B=0,V=0,E=0,certified_state=state.to_dict())
    try:
        row['B']=1;build=runtime.build(state)
        require(hasattr(build,'intact') and build.intact(),'control compilation failed')
        row['elf_sha256']=build.key.artifact.so_sha256;row['elf']=evidence_reference(build.path,out)
        row['V']=1;row['validation']=runtime.verify(build);row['validation_status']=row['validation']['validation_status']
        require(row['validation_status']=='VALID','control validation failed')
        row['E']=1;row['measurement']=runtime.measure(build,row['validation'])
        row.update(measurement_status=row['measurement']['measurement_status'],speedup=row['measurement'].get('paired_speedup'),state=state)
        require(valid(row),'control measurement unavailable')
        runtime._check_before_use(row['validation'],row['measurement'])
        return row,build
    finally:write(folder/'product.json',row)


def run_cohort(args,group,boot):
    from phase2_g.native_runner import open_native
    from phase2_g.state import State
    from phase2_stage1a.lexical import protocol
    from r2.native import NativeExecutor
    from scripts.stage2b1_native_recovery import check_bridge
    folder=args.out/(group['run']+'-'+group['cohort']);folder.mkdir()
    result=dict(id=group['id'],status='RUNNING',slots=group['slots'],controls={},candidates={},finalizers={})
    runtime=None;rows={};control_ids={}
    try:
        with open_native(native_args(args,folder,group['kernel'],group['seed'])) as runtime, NativeMeter(runtime,folder) as meter:
            require(runtime.root_state.tree==group['root']['tree'],'fresh root tree differs')
            states={};builds={};rows={};control_ids={}
            for role,old in (('parent',group['parent']),('historical_incumbent',group['historical_incumbent'])):
                assert_boot(boot);meter.phase='control:'+role;key='control-'+digest(old['prefix']);control_ids[role]=key
                if key in rows:continue
                state=runtime.certify_complete(protocol.parse_reply('+'.join(old['prefix']))) if old['prefix'] else runtime.root_state
                require(state.tree==old['tree'] and state.receipt['canonical']==old['receipt']['canonical'],'control reconstruction differs')
                if role=='parent':
                    result['bridge']=check_bridge(dict(historical_parent=old,wire_serial=group['serial']),state)
                write(folder/'controls'/key/'state.json',state.to_dict())
                rows[key],builds[key]=record_product(runtime,state,folder/'controls'/key,args.out);states[key]=state
            parent=states[control_ids['parent']]
            require(instantiate_pair(parent,group['original_response'],group['serial'])['slots']==[
                dict(s,parent_state_id=parent.state_id) for s in group['slots']], 'fresh parent instantiation changed')
            parent_snapshot=parent.to_dict()
            for slot in group['slots']:
                assert_boot(boot);key=slot['candidate_id'];meter.phase='candidate:'+key
                if key in rows:continue
                dest=folder/'candidates'/key;dest.mkdir(parents=True)
                write(dest/'attempt.json',dict(status='STARTED',candidate_id=key,parent_state_id=parent.state_id,
                    proposal=slot['proposal'],certification_cost_before=runtime.engine.cost_snapshot()))
                executor=NativeExecutor(runtime)  # fresh canonical set: distinct schedules get physical comparison
                try:
                    row=executor(parent,slot['proposal']);rows[key]=row
                    require(parent.to_dict()==parent_snapshot,'candidate mutated common parent')
                    if row.get('state') is not None:
                        states[key]=row['state'];builds[key]=executor.builds[row['state'].state_id]
                        row['elf']=evidence_reference(builds[key].path,args.out)
                        row['elf_bytes']=builds[key].path.stat().st_size
                        runtime._check_before_use(row.get('validation'),row.get('measurement'))
                except Exception as error:
                    rows[key]=dict(getattr(error,'r2_receipt',{}),execution_status='ERROR',execution_error=repr(error));raise
                finally:write(dest/'receipt.json',rows.get(key,{}))
            chosen=confirmation_selection(group['slots'],rows,rows[control_ids['parent']]['speedup'])
            for role,key in control_ids.items():chosen.setdefault(key,[]).append(role)
            write(folder/'locked-confirmations.json',chosen)
            for key,reasons in chosen.items():
                assert_boot(boot);meter.phase='finalizer:'+key;executor=NativeExecutor(runtime);executor.builds[states[key].state_id]=builds[key]
                dest=folder/'finalizers'/key
                try:
                    final=executor.finalize(states[key],rows[key]['speedup'],dest)
                    result['finalizers'][key]=dict(reasons=reasons,result=final,receipt=evidence_reference(dest/'result.json',args.out))
                except Exception as error:
                    result['finalizers'][key]=dict(reasons=reasons,result=getattr(error,'r2_finalizer',{}));raise
            result['controls']={role:dict(candidate_id=key,receipt=rows[key]) for role,key in control_ids.items()}
            result['candidates']={s['candidate_id']:rows[s['candidate_id']] for s in group['slots']}
            result['certification_costs']=runtime.engine.cost_snapshot()
            result['search_hook_calls']={k:sum(r.get(k,0) for r in rows.values()) for k in ('B','V','E')}
            owners=defaultdict(set)
            for slot in group['slots']:owners[slot['candidate_id']].add(slot['arm'])
            buckets={name:dict(B=0,V=0,E=0) for name in ('v1_only','v2_only','shared')}
            for key,arms in owners.items():
                bucket='shared' if len(arms)>1 else next(iter(arms))+'_only'
                for metric in ('B','V','E'):buckets[bucket][metric]+=rows[key].get(metric,0)
            result['candidate_physical_buckets']=buckets
            result['shared_slots']=len(group['slots'])-len(result['candidates'])
            by_elf=defaultdict(list)
            for key,row in result['candidates'].items():
                if row.get('elf_sha256'):by_elf[row['elf_sha256']].append(key)
            result['elf_equivalence']={k:v for k,v in by_elf.items() if len(v)>1}
            result['comparisons']=comparisons(result)
            result['status']='PASS'
            return result
    except Exception as error:result.update(status='FAIL',error=repr(error));raise
    finally:
        result['candidates']={s['candidate_id']:rows[s['candidate_id']] for s in group['slots'] if s['candidate_id'] in rows}
        result['controls']={role:dict(candidate_id=key,receipt=rows[key]) for role,key in control_ids.items() if key in rows}
        if runtime is not None:result['certification_costs']=runtime.engine.cost_snapshot()
        write(folder/'result.json',result)


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,default=REPO.parent/'ComPilot-R22-Pilot-d77c013-20261204')
    p.add_argument('--plan-out',type=Path);p.add_argument('--execute',action='store_true')
    p.add_argument('--out',type=Path);p.add_argument('--snapshot',type=Path);p.add_argument('--pilot',type=Path)
    p.add_argument('--minimum-free-gib',type=float,default=8.)
    return p


def main(argv=None):
    args=parser().parse_args(argv);args.archive=args.archive.resolve()
    commit=check_code(clean=args.execute)
    if args.execute:
        require_linux();require(args.out and args.snapshot and args.pilot,'--execute needs out/snapshot/pilot')
        args.out=args.out.resolve();args.snapshot=args.snapshot.resolve();args.pilot=args.pilot.resolve()
        check_output(args.out,[REPO,args.archive,args.snapshot,args.pilot])
        from scripts.stage2b1_native_recovery import bootstrap
        bootstrap(args.snapshot)
    plan=prepare_plan(args.archive);plan['execution_commit']=commit
    plan['entry_sha256']=sha(Path(__file__));plan['frozen_source_sha256']=source_fingerprints()
    if args.plan_out:
        check_output(args.plan_out,[args.archive,*([args.snapshot,args.pilot] if args.execute else [])])
        write(args.plan_out,plan)
    if not args.execute:
        public=deepcopy(plan)
        for group in public['groups']:
            for field in ('parent','root','historical_incumbent'):
                group[field]={k:group[field][k] for k in ('state_id','prefix')}
        print(json.dumps(public,indent=2));return 0
    args.out.mkdir();sys.addaudithook(no_network)
    from scripts.stage2b1_native_recovery import ExecutionFence
    sys.addaudithook(ExecutionFence(args.out,[],execute_native=True))
    report=dict(status='RUNNING',mode='NATIVE',http_requests=0,groups=[])
    write(args.out/'plan.json',plan)
    from scripts.regress_r3_offline import inventory
    try:
        root,_=inventory(args.archive);environment=preflight(args,root)
        for group in plan['groups']:
            report['active_cohort']=group['id']
            report['groups'].append(run_cohort(args,group,environment['boot_id']))
        assert_boot(environment['boot_id']);require(inventory(args.archive)[1]==plan['archive'],'archive changed')
        report['status']='PASS'
    except Exception as error:
        report.update(status='FAIL',error=repr(error))
        if report.get('active_cohort'):
            failed=args.out/report['active_cohort'].replace('/','-')/'result.json'
            if failed.is_file():report['groups'].append(json.loads(failed.read_bytes()))
    finally:
        try:require(inventory(args.archive)[1]==plan['archive'],'archive changed');report['archive_unchanged']=True
        except Exception as error:report.update(status='FAIL',archive_unchanged=False,integrity_error=repr(error))
        try:
            require(all(sha(REPO/name)==value for name,value in plan['frozen_source_sha256'].items()),'frozen sources changed')
            if (args.out/'preflight.json').exists():
                from phase2_g.stage1d_environment import frozen_input_identity
                previous=json.loads((args.out/'preflight.json').read_bytes()).get('inputs')
                if previous is not None:require(frozen_input_identity(args)==previous,'native inputs changed')
            report['frozen_sources_unchanged']=True
        except Exception as error:report.update(status='FAIL',frozen_sources_unchanged=False,source_error=repr(error))
        write(args.out/'result.json',report)
        (args.out/'report.md').write_text(render_result(report),encoding='utf8')
        seal(args.out)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
