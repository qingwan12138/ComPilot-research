"""Offline-verifiable R3 runtime evidence boundary. No native or network backend.

The runtime owner pins the manifest digest out-of-band, before any proposal is
processed. A model/callback dictionary is not an authority for that manifest.
All files are run-local snapshots; library records refer to the actual loaded
bytes copied by the runtime owner. This module checks evidence, not host claims.
"""
from copy import deepcopy
import ast
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from statistics import median
from m3_search.keys import MeasurementCacheKey
from m3_search.selector import DEFAULT_MIN_PAIRED_BLOCKS

DIMENSIONS=('program','input','artifact','validation','measurement','hardware','libraries','target','affinity','threads')

def require(ok, message):
    if not ok: raise RuntimeError('UNKNOWN evidence: '+message)

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)

def positive(value):
    return type(value) in (int,float) and math.isfinite(value) and value>0

def validate_numerical_receipt(vr):
    """Validate the frozen verify.py/oracle.inspect receipt, never execute it.

    Scope and tolerances come from frozen specs/LIVE/TOL, not from the receipt.
    Only the eight approved development operators are admitted here.
    """
    folder=Path(__file__).resolve().parents[2]/'P0.5/verify'
    kernel=vr.get('kernel');size=vr.get('size')
    require(kernel in ('gemm','3mm','atax','covariance','jacobi-2d','fdtd-2d','seidel-2d','cholesky'),'unsupported verifier scope')
    specs=json.loads((folder/'specs.json').read_text())
    spec=next((s for s in specs.values() if s['kernel']==kernel and s['size']==size),None)
    require(spec is not None,'unknown verifier size')
    constants={}
    for node in ast.parse((folder/'oracle.py').read_text()).body:
        if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id in ('LIVE','TOL'):
            constants[node.targets[0].id]=ast.literal_eval(node.value)
    live=constants['LIVE'][kernel];names=spec['names'];tol=constants['TOL'][kernel]
    require(vr.get('buffer_order')==names and vr.get('steps')==spec['steps'],'incomplete verification scope')
    require(vr.get('reference_sha256')==spec['reference_sha256'],'reference source identity')
    require((vr.get('atol'),vr.get('rtol'))==tol and vr.get('residual_relative_limit')==2e-12,'verifier tolerances')
    hashes=lambda xs:isinstance(xs,list) and len(xs)==len(names) and all(isinstance(x,str) and re.fullmatch('[0-9a-f]{64}',x) for x in xs)
    require(hashes(vr.get('input_sha256')) and hashes(vr.get('expected_sha256')),'missing buffer hashes')
    outputs=vr.get('output_sha256')
    require(isinstance(outputs,list) and len(outputs)==2 and all(hashes(x) for x in outputs)
            and outputs[0]==outputs[1] and vr.get('deterministic') is True,'two deterministic trials required')
    expected={'candidate_rc_zero'}
    for name in names:expected.update((name+'_finite',name+('_all_values' if name in live else '_unchanged')))
    if kernel in ('jacobi-2d','seidel-2d'):expected.update(n+'_all_boundaries' for n in names)
    if kernel=='fdtd-2d':expected.update(('ex_first_column','ey_first_row_final_forcing','hz_last_row','hz_last_column'))
    if kernel=='covariance':expected.add('symmetry')
    if kernel=='cholesky':expected.update(('positive_diagonal','upper_unchanged','LLt_minus_A'))
    last=vr.get('last_step_max_change')
    require(isinstance(last,dict) and set(last)==(live if spec['steps'] else set()),'full iteration verification missing')
    require(all(positive(x) for x in last.values()),'invalid last-step evidence')
    expected.update(n+'_distinguish_one_short' for n in last)
    trials=vr.get('trials');require(isinstance(trials,list) and len(trials)==2,'exactly two verification trials required')
    for i,trial in enumerate(trials):
        require(isinstance(trial,dict) and trial.get('trial')==i+1 and type(trial.get('returncode')) is int and trial['returncode']==0,'trial identity/returncode')
        checks=trial.get('checks');require(isinstance(checks,dict) and set(checks)==expected and all(v is True for v in checks.values()),'incomplete/failed numerical checks')
        buffers=trial.get('buffers');require(isinstance(buffers,dict) and set(buffers)==set(names),'missing buffer coverage')
        for n,b in buffers.items():
            require(isinstance(b,dict) and b.get('role')==('mutable' if n in live else 'immutable'),'buffer role mismatch')
            if n in live:
                error=b.get('max_abs_error');require(type(error) in (int,float) and math.isfinite(error) and error>=0,'missing error metric')
            else:
                idx=names.index(n)
                require(b.get('byte_equal') is True and outputs[i][idx]==vr['input_sha256'][idx]==vr['expected_sha256'][idx],'immutable buffer mismatch')
        residuals=trial.get('residuals');require(isinstance(residuals,dict) and set(residuals)==({'LLt_minus_A'} if kernel=='cholesky' else set()),'residual coverage')
        require(all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=2e-12 for v in residuals.values()),'invalid residual')

@dataclass(frozen=True)
class RuntimeContract:
    root: Path
    manifest: Path
    manifest_sha256: str

    def __post_init__(self):
        object.__setattr__(self,'root',Path(self.root).resolve(strict=True))
        object.__setattr__(self,'manifest',Path(self.manifest))
        self.dimensions()

    def file(self,path,digest):
        try:
            p=Path(path);p=(p if p.is_absolute() else self.root/p).resolve(strict=True)
            require(p.is_relative_to(self.root) and p.is_file(),'path outside current experiment')
            require(isinstance(digest,str) and re.fullmatch('[0-9a-f]{64}',digest),'missing SHA-256')
            raw=p.read_bytes();require(sha256(raw).hexdigest()==digest,'file SHA-256 mismatch')
            return raw
        except (OSError,TypeError,ValueError) as exc:
            raise RuntimeError('UNKNOWN evidence: missing/invalid run-local file') from exc

    def json(self,path,digest):
        try:
            result=json.loads(self.file(path,digest),parse_constant=lambda x:require(False,'nonfinite JSON'))
            require(isinstance(result,dict),'receipt must be a JSON object');return result
        except (ValueError,UnicodeError) as exc:raise RuntimeError('UNKNOWN evidence: invalid JSON') from exc

    def paths(self,value):
        """Check even auxiliary receipt paths, including symlink resolution."""
        if isinstance(value,dict):
            for key,item in value.items():
                if isinstance(item,str) and (key.endswith(('_ref','_path')) or key in ('path','raw_file')):
                    try:
                        p=Path(item);p=(p if p.is_absolute() else self.root/p).resolve(strict=True)
                        require(p.is_relative_to(self.root) and p.is_file(),'auxiliary path outside experiment')
                    except (OSError,ValueError) as exc:raise RuntimeError('UNKNOWN evidence: invalid auxiliary path') from exc
                else:self.paths(item)
        elif isinstance(value,list):
            for item in value:self.paths(item)

    def dimensions(self):
        d=self.json(self.manifest,self.manifest_sha256)
        fields=dict(program=('workload','source'),input=('shape','io_contract'),
            validation=('verification_contract','verifier','reference','seed','input_mode'),measurement=('protocol','paired_baseline','execution'),
            hardware=('cpu_model','architecture','abi','boot_id'),libraries=('loaded',),
            target=('compiler','llvm','halide','tiralib','flags','profile'),affinity=('cpus','execution_profile'),threads=('count',))
        require(set(d)==set(fields),'missing/extra runtime dimensions')
        for name,keys in fields.items():
            require(isinstance(d[name],dict) and set(d[name])==set(keys),'incomplete runtime dimension '+name)
            for key in keys:
                if (name,key)==('target','flags'):
                    require(isinstance(d[name][key],list),'explicit compiler flags required')
                else:require(d[name][key] not in (None,'',[],{}),'empty runtime field '+name+'.'+key)
        require(type(d['threads']['count']) is int and d['threads']['count']>0,'thread count')
        require(type(d['validation']['seed']) is int and d['validation']['input_mode'] in ('generated','cached'),'verifier input identity')
        execution=d['measurement']['execution']
        require(isinstance(execution,dict) and set(execution)=={'baseline','serial','parallel'},'per-arm execution identities')
        for name,e in execution.items():
            require(isinstance(e,dict) and set(e)=={'cpus','threads'} and type(e['threads']) is int and e['threads']>0
                and isinstance(e['cpus'],list) and e['cpus'] and all(type(c) is int and c>=0 for c in e['cpus']),'execution identity '+name)
        require(execution['baseline']['threads']==execution['serial']['threads']==1,'baseline/serial must be 1T')
        require(execution['parallel']==dict(cpus=sorted(d['affinity']['cpus']),threads=d['threads']['count']),'parallel vs typed envelope')
        cpus=d['affinity']['cpus'];require(isinstance(cpus,list) and all(type(x) is int and x>=0 for x in cpus) and len(set(cpus))==len(cpus),'affinity')
        require(isinstance(d['libraries']['loaded'],list),'loaded libraries')
        for ref in [d['validation']['verifier'],d['validation']['reference'],*d['libraries']['loaded']]:
            require(isinstance(ref,dict) and set(ref)=={'path','sha256'},'file identity')
            self.file(ref['path'],ref['sha256'])
        return d

    def bind(self,artifact):
        require(isinstance(artifact,dict),'artifact receipt')
        key=artifact.get('key');require(type(key) is MeasurementCacheKey,'actual typed compiler measurement key required')
        digest=artifact.get('elf_sha256');require(key.artifact.so_sha256==digest,'measurement key/ELF mismatch')
        raw=self.file(artifact.get('elf_path'),digest);require(raw.startswith(b'\x7fELF'),'not an ELF artifact')
        d=self.dimensions()
        expected={'program':dict(workload=key.workload,source=key.source),
            'input':dict(shape=list(key.shape),io_contract=key.io_contract),
            'measurement':dict(protocol=key.measurement_protocol,paired_baseline=key.paired_baseline,execution=d['measurement']['execution']),
            'target':dict(compiler=key.compiler,llvm=key.llvm,halide=key.halide,tiralib=key.tiralib,flags=list(key.compile_options),profile=key.target_profile),
            'affinity':dict(cpus=list(key.cpu_affinity),execution_profile=key.execution_profile),'threads':dict(count=key.threads)}
        require(all(d[k]==v for k,v in expected.items()),'runtime vs compiler key mismatch')
        require(d['validation']['verification_contract']==key.verification_contract,'validation contract mismatch')
        require(d['hardware']['architecture']==key.kernel.architecture and d['hardware']['abi']==key.kernel.abi,'architecture mismatch')
        require(type(artifact.get('parallel')) is bool,'compiler parallel flag required')
        d['artifact']=dict(elf_sha256=digest,parallel=artifact['parallel'])
        return MeasurementIdentity(self,artifact['elf_path'],key,canonical(d))

@dataclass(frozen=True)
class MeasurementIdentity:
    runtime: RuntimeContract
    elf_path: str
    native_key: MeasurementCacheKey
    identity_json: str

    def checked_key(self):
        other=self.runtime.bind(dict(elf_path=self.elf_path,elf_sha256=self.native_key.artifact.so_sha256,key=self.native_key,
            parallel=json.loads(self.identity_json)['artifact']['parallel']))
        require(other.identity_json==self.identity_json,'runtime contract changed')
        return self.native_key.artifact.so_sha256,self.identity_json,self.native_key.digest

    def validate(self,row):
        self.checked_key(); rt=self.runtime;digest=self.native_key.artifact.so_sha256
        require(row.get('validation_status')=='VALID' and row.get('measurement_status') in ('CONFIRMED','UNCONFIRMED'),'VALID measured evidence required')
        v=row.get('validation');m=row.get('measurement')
        require(isinstance(v,dict) and isinstance(m,dict),'raw receipt references required')
        rt.paths(v);rt.paths(m)
        require(v.get('measurement_key')==m.get('measurement_key')==self.native_key.digest,'measurement key mismatch')
        require(v.get('so_sha256')==digest and v.get('validation_status')=='VALID','validation artifact mismatch')
        vr=rt.json(v.get('validation_ref'),v.get('validation_sha256'))
        rt.paths(vr)
        require(vr.get('status')=='VALID' and vr.get('library_sha256')==digest,'raw validation disagrees')
        validate_numerical_receipt(vr)
        dims=json.loads(self.identity_json)
        require(all(vr.get(k)==dims['validation'][k] for k in ('seed','input_mode')),'verifier seed/input mode mismatch')
        require(self.native_key.workload==vr['kernel']+'-'+vr['size'],'validation workload identity mismatch')
        require(m.get('validation_ref')==v.get('validation_ref') and m.get('validation_sha256')==v.get('validation_sha256'),'measurement validation link')
        mr=rt.json(m.get('measurement_record_ref'),m.get('measurement_record_sha256'))
        rt.paths(mr)
        for k in ('measurement_key','measurement_status','paired_speedup','scaled_MAD','noise_flagged','measurement_ref','paired_raw_sha256','validation_ref','validation_sha256','blocks','paired_blocks'):
            require(k in m and mr.get(k)==m[k],'raw measurement disagrees: '+k)
        require(m['measurement_status']==row['measurement_status'] and positive(row.get('speedup')) and row['speedup']==m['paired_speedup'],'inconsistent/invalid speedup')
        pairs=m['paired_blocks'];require(type(m['blocks']) is int and m['blocks']>=DEFAULT_MIN_PAIRED_BLOCKS and isinstance(pairs,list) and len(pairs)==m['blocks'],'at least three paired blocks required')
        require(all(isinstance(pair,list) and len(pair)==2 and all(positive(v) for v in pair) for pair in pairs),'invalid timing values')
        try:raw=[json.loads(line) for line in rt.file(m['measurement_ref'],m['paired_raw_sha256']).splitlines() if line.strip()]
        except (ValueError,UnicodeError) as exc:raise RuntimeError('UNKNOWN evidence: malformed timing records') from exc
        require(raw and all(isinstance(r,dict) and positive(r.get('ms')) for r in raw),'empty/invalid raw timing records')
        require(all(r.get('phase') in ('warmup','measured') for r in raw),'unknown timing phase')
        measured=[r for r in raw if r.get('phase')!='warmup']
        require(len(measured)==2*m['blocks'],'raw pair count mismatch')
        execution=dims['measurement']['execution']
        for r in raw:
            name='baseline' if r.get('arm')=='baseline' else 'parallel' if dims['artifact']['parallel'] else 'serial'
            expected=execution[name]
            require(r.get('arm') in ('baseline','candidate') and r.get('affinity')==dims['affinity']['cpus']
                and r.get('configured_threads')==dims['threads']['count']
                and r.get('actual_cpus_after')==expected['cpus'] and r.get('actual_threads')==expected['threads'],'timing arm affinity/thread mismatch')
        ids={r.get('block') for r in measured}
        require(all(type(i) is int and i>=0 for i in ids) and len(ids)==m['blocks'],'raw block identity missing')
        actual=[]
        for block in sorted(ids):
            group=[r for r in measured if r['block']==block]
            require(len(group)==2 and {r.get('arm') for r in group}=={'baseline','candidate'},'not an interleaved pair')
            arms={r['arm']:r for r in group}
            require(arms['candidate'].get('sha256')==digest,'raw timings identify another ELF')
            require(arms['baseline'].get('sha256')==self.native_key.paired_baseline,'raw baseline mismatch')
            actual.append([arms['baseline']['ms'],arms['candidate']['ms']])
        require(actual==pairs,'raw samples disagree with paired blocks')
        # Exact frozen P0.5/evaluator/measure.summarize and native_runner._timed
        # arithmetic; no rounded summaries or receipt-supplied statistics trusted.
        ratios=[b/c for b,c in actual];speedup=median(ratios)
        mad=1.4826*median(abs(r-speedup) for r in ratios)
        noisy=abs(speedup-1)<=max(.01,2*mad)
        require(positive(m['paired_speedup']) and type(m['scaled_MAD']) in (int,float) and math.isfinite(m['scaled_MAD']),'non-numeric summary statistics')
        require(m['paired_speedup']==speedup and m['scaled_MAD']==mad,'raw statistics recomputation mismatch')
        require(m['noise_flagged'] is noisy and m['measurement_status']==('UNCONFIRMED' if noisy else 'CONFIRMED'),'raw noise recomputation mismatch')
        return deepcopy(row)
