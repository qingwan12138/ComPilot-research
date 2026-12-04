"""Read-only resource census; native probing requires explicit --execute on Linux.

No model client, parameter search, performance selection, or historical timing reuse.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack, contextmanager
from functools import lru_cache
import csv
import hashlib
import importlib
import itertools
import json
import os
import posixpath
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import time
import traceback
from types import SimpleNamespace

sys.dont_write_bytecode=True
REPO=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(REPO/'m3m4-sandbox'))
BASE='ceba5820121d73514ec2004f230620a25974a21a'
DEVELOPMENT=('gemm','3mm','atax','covariance','jacobi-2d','fdtd-2d','seidel-2d','cholesky')
HOLDOUT=('2mm','mvt','durbin','ludcmp')
OPS=('Parallelize','Tile2D','Tile3D','Unroll','Interchange','Reverse','Skew','Fuse')
CAP=8
WORKER_TIMEOUT=1800


def require(ok,message):
    if not ok:raise ValueError(message)


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False,default=str)+'\n')
        f.flush();os.fsync(f.fileno())


def relative_resource(path):
    path=str(path).replace('\\','/')
    if '/feasibility-v1.1/' in path:path=path.split('/feasibility-v1.1/',1)[1]
    require(not Path(path).is_absolute() and '..' not in Path(path).parts and ':' not in path,'unsafe resource path')
    return path


def resource(root,relative,expected=None):
    rel=relative_resource(relative);path=Path(root)/rel
    if not path.resolve().is_relative_to(Path(root).resolve()):
        check_external_resource(rel,path.resolve())
    exists=path.is_file();actual=sha(path) if exists else None
    return dict(path=rel,status='MISSING' if not exists else ('HASH_MISMATCH' if expected and actual!=expected else 'PRESENT'),
                sha256=actual,expected_sha256=expected,bytes=path.stat().st_size if exists else None)


@lru_cache(maxsize=1)
def approved_external_files():
    # The reviewed inventory already verified the bundle's directory symlink and
    # each target's bytes. Never accept an arbitrary link or a mutable report.
    raw=subprocess.check_output(['git','show','aa6583a9dd2eadfe0aa0d7dccf1d31577533bd8e:m3m4-sandbox/reports/r3-0c-resources.json'],cwd=REPO)
    report=json.loads(raw)
    require(report['environment_bundle']['sha256']=='03502a2bb1cd02a1307ca93144f9c5866868c30049a81ad61c9f8acaa34c5871','unapproved environment bundle')
    approved={};target='root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/verify/bin/'
    for case in report['cases']:
        for item in case['resources'].values():
            if not item['path'].startswith('P0.5/verify/bin/'):continue
            proof=item.get('environment_bundle',{})
            require(proof.get('status')=='VERIFIED' and proof.get('member')==target+Path(item['path']).name,'unverified external resource')
            approved[item['path']]=dict(path='/'+proof['member'],sha256=proof['sha256'])
    return approved


def check_external_resource(relative,resolved):
    proof=approved_external_files().get(relative)
    require(proof is not None and Path(proof['path'])==resolved,'resource escapes source root outside sealed allowlist')
    require(resolved.is_file() and sha(resolved)==proof['sha256'],'external resource fingerprint mismatch')


def inventory(root):
    root=Path(root)
    with (root/'working_set_report.csv').open(encoding='utf8') as f:rows=list(csv.DictReader(f))
    specs=json.loads((root/'P0.5/verify/specs.json').read_bytes())
    with (root/'P0.6.1/scope/coverage/index.csv').open(encoding='utf8') as f:scopes=list(csv.DictReader(f))
    cases=[]
    for kernel in DEVELOPMENT+HOLDOUT:
        for size in ('MEDIUM','LARGE'):
            row=next((r for r in rows if (r['kernel'],r['size'])==(kernel,size)),None)
            spec=next((s for s in specs.values() if (s['kernel'],s['size'])==(kernel,size)),None)
            scope=next((s for s in scopes if (s['kernel'],s['size'])==(kernel,size)),None)
            case=dict(kernel=kernel,size=size,split='development' if kernel in DEVELOPMENT else 'holdout',
                      native_status='UNKNOWN',spec=spec,metadata_status='PRESENT' if row and spec and scope else 'MISSING')
            files={}
            if row:files['generator']=resource(root,row['generator'],row['generator_sha256'])
            if spec:
                for name in ('initializer','reference'):
                    files[name]=resource(root,spec[name],spec.get(name+'_sha256'))
                files['generated_reference']=resource(root,'P0.5/verify/generated/'+spec['stem']+'_ref.c')
                for name in ('inputs.py','oracle.py','verify.py','specs.json','specs.tsv'):
                    files[name]=resource(root,'P0.5/verify/'+name)
                for name in (spec['stem']+'_init.so',spec['stem']+'_ref.so','time_kernel'):
                    files[name]=resource(root,'P0.5/verify/bin/'+name)
                if size=='LARGE' and kernel in ('cholesky','ludcmp'):
                    manifest=json.loads((root/'P0.5/verify/cache-manifest.json').read_bytes())
                    entries=[e for e in manifest['files'] if e.get('kernel')==kernel and e.get('size')==size]
                    case['heavy_input_manifest']=entries
                    case['heavy_input_local_status']='NOT_CHECKED_EXTERNAL_CACHE'
            if scope:
                files['annotations']=resource(root,scope['annotation_file'],scope['annotation_file_sha256'])
                files['scope_summary']=resource(root,'P0.6.1/scope/coverage/'+scope['summary'],scope['summary_sha256'])
            case.update(resources=files,generator=files.get('generator'),scope_metadata=scope,
                        missing=[k for k,v in files.items() if v['status']=='MISSING'],
                        mismatches=[k for k,v in files.items() if v['status']=='HASH_MISMATCH'])
            case['source_input_ready']=bool(spec and row and all(files[k]['status']=='PRESENT' for k in
                ('generator','initializer','reference','inputs.py','oracle.py','verify.py')))
            case['historical_semantics']=historical_structure(root,case)
            cases.append(case)
    return dict(schema='r3-0c-v1',mode='OFFLINE_INVENTORY',http_requests=0,native_status='UNKNOWN',
                cases=cases,policy=dict(development=list(DEVELOPMENT),holdout=list(HOLDOUT),
                primitive_order=list(OPS),max_targets_per_primitive=CAP,fixed_probe_factor=2,
                worker_timeout_seconds=WORKER_TIMEOUT,performance_filter=False,large_default='resource_only',
                alternative_parameter_measurements=0,holdout_use='compatibility_only_not_tuning'))


def historical_structure(root,case):
    item=case['resources'].get('annotations')
    if not item or item['status']!='PRESENT':return dict(status='UNKNOWN',reason='missing or unverified annotations')
    data=json.loads((Path(root)/item['path']).read_bytes());ann=data.get('annotations',data)
    iters=ann.get('iterators',{});comps=ann.get('computations',{})
    symbolic=[]
    for name,axis in iters.items():
        bounds=[axis.get('lower_bound'),axis.get('upper_bound')]
        if any(not re.fullmatch(r'-?\d+',str(v)) for v in bounds):symbolic.append(dict(axis=name,bounds=bounds))
    return dict(status='HISTORICAL_ONLY',source=item,iterator_count=len(iters),computation_count=len(comps),
                symbolic_or_dynamic_axes=symbolic,annotations=ann,
                dependence_information=dict(status='ACCESS_METADATA_ONLY',
                    note='Read/write/access fields are not a certified dependence relation.'))


def bundle_evidence(plan,bundle):
    """Stream selected original members; never extract or write into an archive."""
    bundle=Path(bundle);manifest=json.loads(Path(str(bundle)+'.json').read_bytes())
    require(sha(bundle)==manifest['archive_sha256'],'environment bundle SHA mismatch')
    prefix='root/ComPilot-research/feasibility-v1.1/'
    original={prefix+v['path']:v for c in plan['cases'] for v in c['resources'].values()}
    resolved={};used_links={}
    for name in original:
        current=name
        for _ in range(16):
            parts=current.split('/');link=None
            for i in range(1,len(parts)+1):
                ancestor='/'.join(parts[:i]);entry=manifest['entries'].get(ancestor,{})
                if entry.get('kind')=='symlink':link=(ancestor,entry['target'],'/'.join(parts[i:]));break
            if link is None:break
            ancestor,target,tail=link;used_links[ancestor]=target
            current=posixpath.normpath(posixpath.join(target.lstrip('/') if target.startswith('/') else posixpath.join(posixpath.dirname(ancestor),target),tail))
            require(any(current==p or current.startswith(p+'/') for p in manifest['allowed_prefixes']),'bundle symlink escapes allowed paths')
        else:raise ValueError('bundle symlink cycle')
        resolved[name]=current
    wanted=set(resolved.values());found={};verified_links=set()
    with tarfile.open(bundle,'r|gz') as tar:
        for member in tar:
            name=member.name.removeprefix('./')
            if name in used_links:
                require(member.issym() and member.linkname==used_links[name],'bundle symlink differs from manifest')
                verified_links.add(name)
            if name not in wanted or not member.isfile():continue
            stream=tar.extractfile(member);actual=hashlib.file_digest(stream,'sha256').hexdigest()
            entry=manifest['entries'].get(name,{})
            require(actual==entry.get('sha256'),'bundle member differs from manifest: '+name)
            found[name]=dict(status='VERIFIED',sha256=actual,member=name)
    require(verified_links==set(used_links),'missing symlink evidence')
    for c in plan['cases']:
        for v in c['resources'].values():
            v['environment_bundle']=dict(found.get(resolved[prefix+v['path']],dict(status='MISSING')))
            if v.get('expected_sha256') and v['environment_bundle'].get('sha256') and v['expected_sha256']!=v['environment_bundle']['sha256']:
                v['environment_bundle']['status']='HASH_MISMATCH'
    plan['environment_bundle']=dict(archive_name=bundle.name,sha256=manifest['archive_sha256'],verified_members=len(found),
                                   verified_symlinks=sorted(verified_links),
                                   note='Availability in sealed bundle is separate from local working tree readiness.')


def structure(tree,annotations,contract):
    axes=[];computations=[]
    for receiver,block in sorted(tree.items()):
        for name,spec in sorted(block.items()):
            computations.append(dict(receiver=receiver,name=name,pieces=spec.get('pieces'),uncertainty=spec.get('uncertainty')))
            for depth,node in enumerate(spec.get('levels',[])):
                lo,hi=node.get('lower'),node.get('upper')
                axes.append(dict(receiver=receiver,computation=name,level=depth,node=node,
                    bound_kind='STATIC_NUMERIC' if type(lo) is int and type(hi) is int else 'SYMBOLIC_OR_DYNAMIC',
                    ownership='shared' if len(node.get('members',[]))>1 else 'private'))
    symbolic=[a for a in axes if a['bound_kind']!='STATIC_NUMERIC']
    annotation_bounds=[];iterator_names=set(annotations.get('iterators',{}))
    for name,node in sorted(annotations.get('iterators',{}).items()):
        lo,hi=node.get('lower_bound'),node.get('upper_bound')
        mentions=set(re.findall(r'\b[A-Za-z_]\w*\b',str(lo)+' '+str(hi))) & iterator_names
        kind='ITERATOR_DEPENDENT_NON_RECTANGULAR' if mentions else (
            'STATIC_NUMERIC' if all(re.fullmatch(r'-?\d+',str(v)) for v in (lo,hi)) else 'SYMBOLIC_OR_DYNAMIC')
        annotation_bounds.append(dict(axis=name,lower=lo,upper=hi,bound_kind=kind,depends_on=sorted(mentions)))
    rectangularity=('ITERATOR_DEPENDENT_NON_RECTANGULAR' if any(a['depends_on'] for a in annotation_bounds) else
                    'NON_RECTANGULAR_OR_SYMBOLIC' if symbolic or any(a['bound_kind']=='SYMBOLIC_OR_DYNAMIC' for a in annotation_bounds) else
                    'UNKNOWN_NUMERIC_EXTREMA_DO_NOT_PROVE_RECTANGULAR')
    access={name:{k:v for k,v in comp.items() if any(s in k.lower() for s in ('access','depend','reduc','write','read'))}
            for name,comp in annotations.get('computations',{}).items()}
    return dict(tree=tree,loop_depth=max((a['level']+1 for a in axes),default=0),
        computation_count=len(computations),region_count=len(tree),region_definition='compiler computation receiver groups, not hand-labeled semantic phases',
        computations=computations,axes=axes,symbolic_or_dynamic_axes=symbolic,
        annotation_bounds=annotation_bounds,rectangularity=rectangularity,
        SCOPE_GROUPS=contract.get('SCOPE_GROUPS',[]) if contract else [],
        dependence_information=dict(status='ACCESS_METADATA_ONLY' if any(access.values()) else 'UNKNOWN',
                                    data=access,certified_dependence_relation='UNKNOWN'))


def all_targets(state):
    targets=[];tree=state.tree
    for receiver,block in sorted(tree.items()):
        rank=max((len(s.get('levels',[])) for s in block.values()),default=0)
        for op in OPS:
            if op in ('Parallelize','Unroll','Reverse'):levels=[(i,) for i in range(rank)]
            elif op in ('Tile2D','Tile3D','Skew'):
                width=3 if op=='Tile3D' else 2;levels=[tuple(range(i,i+width)) for i in range(max(0,rank-width+1))]
            elif op=='Interchange':levels=list(itertools.combinations(range(rank),2))
            else:levels=[(i,) for i in range(rank)]
            others=[o for o in sorted(tree) if o!=receiver] if op=='Fuse' else [None]
            for level in levels:
                for other in others:
                    if other and not any(len(s.get('levels',[]))>level[0] for s in tree[other].values()):continue
                    factors=[2]*(3 if op=='Tile3D' else 2 if op=='Tile2D' else 1 if op=='Unroll' else 0)
                    args=([other] if other else [])+['L'+str(i) for i in level]+list(map(str,factors))
                    targets.append(dict(op=op,receiver=receiver,levels=list(level),other=other,factors=factors,
                        dsl=receiver+'.'+op+'('+','.join(args)+')',base_state_id=state.state_id))
    return targets


def probe_plan(state):
    all_rows=all_targets(state);result={}
    for op in OPS:
        byreceiver=defaultdict(list)
        for t in all_rows:
            if t['op']==op:byreceiver[t['receiver']].append(t)
        ordered=[]
        for i in range(max(map(len,byreceiver.values()),default=0)):
            ordered.extend(v[i] for _,v in sorted(byreceiver.items()) if i<len(v))
        result[op]=dict(total=len(ordered),selected=ordered[:CAP],omitted=max(0,len(ordered)-CAP),
                       no_target_status='NO_GEOMETRIC_TARGET' if not ordered else None)
    return result


def response(target):
    return dict(control='APPLY_DELTA',base_state_id='S0',state_version=0,deltas=[target['dsl']])


def interface(state,target):
    from r2.core import normalize
    from phase2_g.transition import native_submission,_resolve_external
    result=dict(status='REJECTED',stage='G11')
    try:
        norm,mapping=normalize(state,0,response(target),enabled=True,expected_base_id=state.state_id)
        result.update(normalized=norm,mapping=mapping,stage='G2')
        _resolve_external(state,native_submission(state,0,{k:v for k,v in norm.items() if k!='control'}))
        result.update(status='PASS')
    except ValueError as e:result.update(error=str(e),code=getattr(e,'status',type(e).__name__))
    return result


def parameter_domain(state,target):
    from r2.core import normalize,extents
    from r3.parameters import instantiate
    result=dict(target=target,native_parameter_validity='UNKNOWN')
    try:
        norm,mapping=normalize(state,0,response(target),enabled=True,expected_base_id=state.state_id)
        plans,receipt=instantiate(state,0,norm,remaining=4)
        result.update(plans=plans,mapping=mapping,receipt=receipt,status=receipt['status'],
                      generated_nonoriginal_count=max(0,len(plans)-1))
        if receipt['status']=='FALLBACK_ORIGINAL':result['status']='EXPECTED_SAFE_FALLBACK'
        try:
            action=state.candidate(target['receiver'],target['op'],tuple(target['levels']),target['other'])
            result['static_extents']=list(extents(state,action))
        except ValueError as e:result['extents_rejection']=str(e)
    except ValueError as e:result.update(status='INTERFACE_REJECTED',error=str(e),plans=[])
    except Exception as e:result.update(status='EXCEPTION',error=repr(e),traceback=traceback.format_exc())
    return result


def classify(raw):
    calls=raw.get('calls',[])
    if any(c.get('legality') is False for c in calls):return 'NATIVE_LEGALITY_REJECTED'
    if any(c.get('exception') for c in calls) or raw.get('exception'):return 'RUNTIME_OR_COMPILE_ERROR'
    if raw.get('status')=='CERTIFIED':return 'NATIVE_CERTIFIED'
    errors=' '.join(str(c.get('error','')) for c in raw.get('steps',[]))+' '+str(raw.get('reason',''))
    if re.search(r'CalledProcessError|TimeoutExpired|FileNotFoundError|PermissionError|Segmentation fault|exit status|compiler exited',errors):
        return 'RUNTIME_OR_COMPILE_ERROR'
    return 'BINDING_SCOPE_REJECTED'


def diagnosis(front,raw):
    if front['status']=='PASS':return 'NO_INTERFACE_REJECTION'
    if raw.get('status')=='CERTIFIED':return 'CONFIRMED_INTERFACE_REJECTION'
    return 'UNKNOWN_NOT_PROVEN_FALSE_REJECTION'


def run_probe(runtime,target,folder):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    state=runtime.root_state;before=state.to_dict();row=dict(target=target,phase='STARTED')
    require(target['base_state_id']==state.state_id and not state.prefix,'probe must use this exact ROOT')
    write(folder/'attempt.json',row);start=time.monotonic()
    try:
        row['interface']=interface(state,target)
        # Diagnostic bypass of G2 uses the SAME frozen binder, never a permissive replacement.
        raw=runtime.binder(state,target['dsl']);write(folder/'native-receipt.json',raw)
        row.update(raw=raw,classification=classify(raw),diagnosis=diagnosis(row['interface'],raw))
    except Exception as e:
        error=dict(exception=repr(e),traceback=traceback.format_exc(),receipt=getattr(e,'receipt',None))
        write(folder/'error.json',error);row.update(classification='RUNTIME_OR_COMPILE_ERROR',error=error)
    finally:
        row.update(seconds=time.monotonic()-start,root_unchanged=state.to_dict()==before,phase='FINISHED')
        require(row['root_unchanged'],'ROOT mutated by probe');write(folder/'result.json',row)
    return row


def fresh_output(path,protected):
    path=Path(path).resolve()
    require(not path.exists(),'output must be fresh')
    for p in protected:
        p=Path(p).resolve();require(not(path.is_relative_to(p) or p.is_relative_to(path)),'output overlaps frozen inputs')


def require_linux():require(sys.platform=='linux','native census requires Linux')


def check_frozen(clean=False):
    def git(*a):return subprocess.check_output(['git',*a],cwd=REPO,text=True).strip()
    changed=git('diff','--name-only',BASE,'--').splitlines()
    allowed={'m3m4-sandbox/scripts/check_r3_isolation.py','m3m4-sandbox/scripts/run_r3_0b_replay.py',
             'm3m4-sandbox/tests/test_r3_0b_replay.py'}
    require(all(n in allowed or n=='m3m4-sandbox/scripts/run_r3_0c_census.py' or
                n.startswith(('m3m4-sandbox/tests/test_r3_0c','m3m4-sandbox/reports/r3-0c-')) for n in changed),'protected files changed')
    require(git('hash-object','m3m4-sandbox/r3/parameters.py')=='75bb78d53bbd2ba4dce83e8a23d3a5e711e91628','P v2 changed')
    if clean:require(not git('status','--porcelain'),'native execution requires a clean checkout')
    return dict(commit=git('rev-parse','HEAD'),base=BASE,status='PASS')


def native_args(args,kernel,size,out):
    return SimpleNamespace(snapshot=args.snapshot,pilot=args.pilot,kernel=kernel,size=size,out=out,
        seed=5,arm='A+G',run_id='r3-0c-'+kernel+'-'+size,resume=False,budget_limit=1,budget_axis='T',context_cap=8192)


@contextmanager
def large_root(args):
    """Frozen backend server + root binder only; never NativeRuntime's baseline/timer."""
    from unittest.mock import patch
    from phase2_g.native_runner import PINNED_NATIVE_SOURCES,_pilot_classes,BoundSchedules
    from phase2_g.transition import FrozenBinder
    snap,pilot=args.snapshot,args.pilot;where=args.out/'native';where.mkdir(parents=True)
    for rel,expected in PINNED_NATIVE_SOURCES.items():require(sha(snap/rel)==expected,'native source mismatch '+rel)
    paths=[snap/'P0.6-final/vg',snap/'P0.5/evaluator',snap/'P0.5/planner',snap/'reference/src',snap/'observed',pilot/'native-work/pydeps',pilot/'deps']
    with ExitStack() as stack:
        stack.enter_context(patch.object(sys,'path',[*map(str,paths),*sys.path]))
        stack.enter_context(patch.dict(os.environ,dict(PYTHONDONTWRITEBYTECODE='1',USE_RESPONSE_LOOKUP='0',LOOKUP_DIR_SUFFIX='r3c',OPENAI_API_KEY='no-model')))
        backend=importlib.import_module('backend');measure=importlib.import_module('measure');binding=importlib.import_module('binding')
        for module,origin in ((backend,paths[1]),(measure,paths[1]),(binding,paths[0])):
            require(Path(module.__file__).resolve().parent==origin,'incorrect native module origin')
        require(backend.ROOT.resolve()==snap and measure.ROOT.resolve()==snap,'incorrect native ROOT')
        cls,measurement=_pilot_classes(pilot,backend,measure)
        data=where/'evaluator';data.mkdir()
        for module,name,value in ((backend,'P05',where),(backend,'DATA',data),(measure,'DATA',data),
                                  (binding.coordinates,'CACHE',where/'witnesses'),(backend,'Measurement',measurement)):
            stack.enter_context(patch.object(module,name,value))
        native=cls(args.kernel,args.seed,where/'run',size=args.size,profile=pilot/'native-work/execution_profile.yaml')
        stack.callback(native.close)
        binder=FrozenBinder(BoundSchedules(binding),native.p,native.ids,'r3c-large-'+args.kernel)
        yield SimpleNamespace(root_state=binder.root(),b=native,binder=binder)


def native_case(args,kernel,size):
    from phase2_g.native_runner import open_native
    out=args.out;record=dict(kernel=kernel,size=size,status='RUNNING',root=dict(status='UNKNOWN'),probes=[],parameters=[],
        probe_status='UNKNOWN_ROOT_NOT_YET_CERTIFIED',parameter_status='UNKNOWN_ROOT_NOT_YET_CERTIFIED')
    write(out/'result.json',record)
    try:
        options=native_args(args,kernel,size,out)
        with (open_native(options) if size=='MEDIUM' else large_root(options)) as runtime:
            root=runtime.root_state;write(out/'root-state.json',root.to_dict())
            ann=runtime.b.p.annotations
            record['semantics']=structure(root.tree,ann,root.prompt_contract(0))
            record['root']=dict(status='CERTIFIED',receipt=root.receipt)
            record['native_libraries']=library_records(runtime.b.server)
            if size=='MEDIUM':
                build,validation,timing=runtime.baseline
                require(validation['validation_status']=='VALID','ROOT numerical validation failed')
                require(Path(timing['measurement_ref']).is_file(),'ROOT timing file missing')
                record['root'].update(status='PASS',elf_sha256=build.key.artifact.so_sha256,
                    elf_path=str(build.path),elf_bytes=build.path.stat().st_size,validation=validation,timing=timing)
                require(sha(build.path)==build.key.artifact.so_sha256,'ROOT ELF hash mismatch')
                plan=probe_plan(root);write(out/'probe-plan.json',plan)
                record['probe_coverage']={k:{n:v for n,v in e.items() if n!='selected'} for k,e in plan.items()}
                for op in OPS:
                    for i,t in enumerate(plan[op]['selected']):
                        record['probes'].append(run_probe(runtime,t,out/'probes'/op/str(i)))
                        write(out/'result.json',record)
                for target in all_targets(root):
                    if target['op'] in ('Tile2D','Tile3D','Unroll'):record['parameters'].append(parameter_domain(root,target))
                record.update(probe_status='COMPLETED_BOUNDED_PROBES',parameter_status='COMPLETED_ALL_GEOMETRIC_TARGETS')
            else:
                record['root'].update(build_verify_timing='NOT_REQUESTED_LARGE_STATIC_ONLY')
                record.update(probe_status='NOT_REQUESTED_LARGE',parameter_status='NOT_REQUESTED_LARGE')
            record['physical_certification_cost']=runtime.binder.cost_snapshot()
            record['status']='COMPLETE_WITH_ERRORS' if any(p['classification']=='RUNTIME_OR_COMPILE_ERROR' for p in record['probes']) or any(p['status']=='EXCEPTION' for p in record['parameters']) else 'COMPLETE'
    except Exception as e:
        record.update(status='FAILED',error=repr(e),traceback=traceback.format_exc())
        # Frozen runtime can fail after its baseline or annotations were emitted.
        program=out/'native/run/program.json'
        if program.is_file():record['partial_program']=json.loads(program.read_bytes())
        base=out/'native/run/unscheduled/candidate.json'
        if base.is_file():record['partial_baseline']=json.loads(base.read_bytes())
        write(out/'error.json',dict(error=record['error'],traceback=record['traceback']))
    finally:write(out/'result.json',record)
    return record


def library_records(server):
    output=subprocess.check_output(['ldd',str(server)],text=True)
    libraries={name:dict(path=path,sha256=sha(path)) for name,path in re.findall(r'^\s*(\S+) => (/\S+)',output,re.M)}
    return dict(ldd=output,libraries=libraries)


def seal(folder):
    files={p.relative_to(folder).as_posix():dict(sha256=sha(p),bytes=p.stat().st_size) for p in sorted(folder.rglob('*'))
           if p.is_file() and p.name!='evidence-inventory.json'}
    write(folder/'evidence-inventory.json',dict(files=files,file_count=len(files)))


def worker(args):
    require_linux()
    require(args.out.is_dir() and not (args.out/'result.json').exists(),'worker output must be a new case directory')
    for protected in (REPO,args.snapshot,args.pilot):
        require(not args.out.is_relative_to(protected) and not protected.is_relative_to(args.out),'worker output overlaps inputs')
    from scripts.stage2b1_native_recovery import bootstrap,ExecutionFence
    bootstrap(args.snapshot);sys.addaudithook(ExecutionFence(args.out,[],execute_native=True))
    row=native_case(args,args.kernel,args.size);seal(args.out)
    return 0 if row['status']=='COMPLETE' else 1


def execute_cases(args,plan,boot):
    report=dict(mode='NATIVE',status='RUNNING',http_requests=0,cases=[],performance_filter=False)
    for case in plan['cases']:
        if case['size']=='LARGE' and not args.large_root:continue
        kernel,size=case['kernel'],case['size'];folder=args.out/(kernel+'-'+size);folder.mkdir()
        if Path('/proc/sys/kernel/random/boot_id').read_text().strip()!=boot:
            report['cases'].append(dict(kernel=kernel,size=size,status='NOT_RUN_BOOT_CHANGED'));continue
        generator=case.get('generator') or {}
        if generator.get('status')!='PRESENT':
            row=dict(kernel=kernel,size=size,split=case['split'],status='MISSING_OR_CHANGED_SOURCE',generator=generator)
            write(folder/'result.json',row);report['cases'].append(row);continue
        command=[sys.executable,'-B',str(Path(__file__).resolve()),'--execute','--worker','--kernel',kernel,'--size',size,
                 '--snapshot',str(args.snapshot),'--pilot',str(args.pilot),'--out',str(folder)]
        write(folder/'launch.json',dict(command=command,timeout_seconds=WORKER_TIMEOUT))
        with (folder/'stdout.log').open('wb') as stdout,(folder/'stderr.log').open('wb') as stderr:
            try:
                child=subprocess.Popen(command,stdout=stdout,stderr=stderr,start_new_session=True)
                try:code=child.wait(timeout=WORKER_TIMEOUT)
                except subprocess.TimeoutExpired:
                    import signal
                    os.killpg(child.pid,signal.SIGKILL);child.wait();code='TIMEOUT'
            except Exception as e:code=repr(e)
        result=folder/'result.json'
        row=json.loads(result.read_bytes()) if result.is_file() else dict(kernel=kernel,size=size,status='FAILED_NO_RESULT')
        row['process_exit']=code
        if code!=0:row['status']='INCOMPLETE_OR_FAILED'
        row['split']=case['split'];report['cases'].append(row);write(args.out/'census.json',report)
    report['status']='COMPLETE' if all(c['status']=='COMPLETE' for c in report['cases']) else 'COMPLETE_WITH_ERRORS'
    return report


def execute(args,plan):
    require_linux();require(args.snapshot and args.pilot and args.out,'execute needs snapshot, pilot and out')
    protected=[REPO,args.snapshot,args.pilot]
    fresh_output(args.out,protected);args.out.mkdir(parents=True)
    write(args.out/'inventory.json',plan)
    report=dict(mode='NATIVE',status='FAILED',http_requests=0,cases=[]);before=None
    from phase2_g.stage1d_environment import hardware,flock_check,toolchain_identity,frozen_input_identity
    try:
        before=frozen_input_identity(args)
        boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        environment=dict(boot_id=boot,hardware=hardware(),toolchain=toolchain_identity(args.snapshot),
            driver_affinity=sorted(os.sched_getaffinity(0)),flock=flock_check(args.out/'flock',pilot_lock=args.pilot/'timing.lock'),inputs=before,
            target_profile=resource(args.snapshot,'target_profile.yaml'))
        write(args.out/'environment.json',environment)
        require(environment['driver_affinity']==[1,3,5,7],'launch with taskset -c 1,3,5,7')
        report=execute_cases(args,plan,boot)
        require(Path('/proc/sys/kernel/random/boot_id').read_text().strip()==boot,'boot changed')
    except Exception as e:
        report.update(status='FAILED',error=repr(e),traceback=traceback.format_exc())
        done={(c['kernel'],c['size']) for c in report['cases']}
        for case in plan['cases']:
            if (case['kernel'],case['size']) not in done and (case['size']=='MEDIUM' or args.large_root):
                report['cases'].append(dict(kernel=case['kernel'],size=case['size'],split=case['split'],status='NOT_RUN_PREFLIGHT_OR_DRIVER_ERROR'))
    finally:
        try:
            if before is not None:require(before==frozen_input_identity(args),'native frozen inputs changed')
            require(inventory(args.snapshot)['cases']==plan['cases'],'snapshot resources changed')
            report['frozen_check']=check_frozen(clean=True)
        except Exception as e:report.update(status='FAILED',integrity_error=repr(e))
        write(args.out/'census.json',report)
        (args.out/'census.md').write_text(native_markdown(report),encoding='utf8')
        seal(args.out)
    return 0 if report['status']=='COMPLETE' else 1


def native_markdown(report):
    lines=['# R3.0C native compatibility census','',
           'No performance cutoff, LLM, parameter tuning or operator removal. COMPLETE means observations were collected, not that every action was legal.','',
           '| Operator | Split | Size | Run | ROOT | Certified | Native illegal | Binding/scope rejected | Runtime error | P generated / fallback / interface rejection / exception |',
           '|---|---|---|---|---|---:|---:|---:|---:|---|']
    for row in report['cases']:
        counts=Counter(p['classification'] for p in row.get('probes',[]));params=Counter(p['status'] for p in row.get('parameters',[]))
        numbers=[counts[k] for k in ('NATIVE_CERTIFIED','NATIVE_LEGALITY_REJECTED','BINDING_SCOPE_REJECTED','RUNTIME_OR_COMPILE_ERROR')]
        if not row.get('probes'):numbers=['UNKNOWN']*4
        p=' / '.join(str(params[k]) for k in ('INSTANTIATED','EXPECTED_SAFE_FALLBACK','INTERFACE_REJECTED','EXCEPTION')) if row.get('parameters') else 'UNKNOWN / NOT_REQUESTED'
        lines.append('| '+' | '.join(map(str,[row['kernel'],row.get('split','UNKNOWN'),row['size'],row['status'],row.get('root',{}).get('status','UNKNOWN'),*numbers,p]))+' |')
    lines+=['','Raw source/roles/dependence access metadata, each proposal, G1.1/G2 result, native receipt and exceptions are in census.json and per-case folders. ELF and timing records are sealed in evidence-inventory.json. No parameter candidate performance is measured.','']
    return '\n'.join(lines)


def markdown(plan):
    lines=['# R3.0C 资源清单（仅离线）','','原生结果均为 UNKNOWN；本清单不代表原生兼容性已通过。',
           '开发集与留出集使用同一普查规则，未按性能筛除任何算子。','',
           '| 算子 | 分组 | 规模 | 元数据 | 本地源码/输入就绪 | 缺件数 | 环境包生成器 |',
           '|---|---|---|---|---|---:|---|']
    for c in plan['cases']:
        b=(c.get('generator') or {}).get('environment_bundle',{}).get('status','NOT_CHECKED')
        lines.append(f"| {c['kernel']} | {c['split']} | {c['size']} | {c['metadata_status']} | {c['source_input_ready']} | {len(c['missing'])} | {b} |")
    lines+=['','## 逐项缺件（完整相对路径和 SHA-256 见 JSON）','']
    for c in plan['cases']:
        lines.append(f"- {c['kernel']}/{c['size']}: 缺失 {', '.join(c['missing']) or '无'}；哈希异常 {', '.join(c['mismatches']) or '无'}。")
    lines+=['','## 口径与用法','',
        '历史 annotations/作用域文本仅供资源与语义可提取性登记，不能替代本轮 ROOT 认证。',
        '输入由冻结 initializer + inputs.py/oracle.py/specs 确定；缺少已编译 init/ref.so 属于原生部署缺件。',
        'LARGE Cholesky/LUDCMP 的外部缓存单列，当前不宣称已就绪；可选 LARGE ROOT 模式不验对或计时。',
        '每原语最多 8 个目标，按 receiver 轮转、轴深度顺序；未覆盖目标不记作非法。P v2 对所有可构造目标只生成不测量。',
        '原生异常不会使算子从清单消失；逐项保留错误且最终返回非零。接口误拒只有完整冻结 binder CERTIFIED 才确认。',
        '', '```text',
        'python -B m3m4-sandbox/scripts/run_r3_0c_census.py',
        'python -B m3m4-sandbox/scripts/run_r3_0c_census.py --bundle <环境包.tar.gz> --report-out <新目录>',
        '# 未来 CPU 上，先运行 R3.0B，再在同一开机环境单独运行：',
        'taskset -c 1,3,5,7 python -B m3m4-sandbox/scripts/run_r3_0c_census.py --execute --snapshot <冻结快照> --pilot <冻结pilot> --out <全新外部目录>',
        '# 可加 --large-root，仅增加 LARGE ROOT 认证/静态树，不做 LARGE 测速。', '```','']
    return '\n'.join(lines)


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--resources',type=Path,default=REPO);p.add_argument('--bundle',type=Path)
    p.add_argument('--report-out',type=Path);p.add_argument('--execute',action='store_true')
    p.add_argument('--snapshot',type=Path);p.add_argument('--pilot',type=Path);p.add_argument('--out',type=Path)
    p.add_argument('--large-root',action='store_true')
    p.add_argument('--worker',action='store_true',help=argparse.SUPPRESS)
    p.add_argument('--kernel',choices=DEVELOPMENT+HOLDOUT,help=argparse.SUPPRESS)
    p.add_argument('--size',choices=['MEDIUM','LARGE'],help=argparse.SUPPRESS)
    return p


def main(argv=None):
    args=parser().parse_args(argv)
    require(not(args.execute and args.bundle),'--bundle is offline inventory only; execute uses deployed snapshot')
    for name in ('resources','snapshot','pilot','out','report_out'):
        if getattr(args,name):setattr(args,name,getattr(args,name).resolve())
    checked=check_frozen(clean=True) if args.execute else check_frozen()
    if args.worker:
        require(args.execute and args.kernel and args.size and args.snapshot and args.pilot and args.out,'worker requires explicit execute and inputs')
        return worker(args)
    plan=inventory(args.snapshot if args.execute and args.snapshot else args.resources);plan['code']=checked
    if args.bundle:bundle_evidence(plan,args.bundle)
    if args.report_out:
        fresh_output(args.report_out,[args.resources,*([args.snapshot,args.pilot] if args.execute else [])])
        write(args.report_out/'resources.json',plan);(args.report_out/'resources.md').write_text(markdown(plan),encoding='utf8')
    if args.execute:return execute(args,plan)
    print(json.dumps(plan,ensure_ascii=False,indent=2));return 0


if __name__=='__main__':raise SystemExit(main())
