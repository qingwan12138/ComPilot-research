"""Offline-verifiable R3 runtime evidence boundary. No native or network backend.

The runtime owner pins the manifest digest out-of-band, before any proposal is
processed. A model/callback dictionary is not an authority for that manifest.
All files are run-local snapshots; library records refer to the actual loaded
bytes copied by the runtime owner. This module checks evidence, not host claims.
"""
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from m3_search.keys import MeasurementCacheKey

DIMENSIONS=('program','input','artifact','validation','measurement','hardware','libraries','target','affinity','threads')

def require(ok, message):
    if not ok: raise RuntimeError('UNKNOWN evidence: '+message)

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)

def positive(value):
    return type(value) in (int,float) and math.isfinite(value) and value>0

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
            validation=('verification_contract','verifier','reference'),measurement=('protocol','paired_baseline'),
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
            'measurement':dict(protocol=key.measurement_protocol,paired_baseline=key.paired_baseline),
            'target':dict(compiler=key.compiler,llvm=key.llvm,halide=key.halide,tiralib=key.tiralib,flags=list(key.compile_options),profile=key.target_profile),
            'affinity':dict(cpus=list(key.cpu_affinity),execution_profile=key.execution_profile),'threads':dict(count=key.threads)}
        require(all(d[k]==v for k,v in expected.items()),'runtime vs compiler key mismatch')
        require(d['validation']['verification_contract']==key.verification_contract,'validation contract mismatch')
        require(d['hardware']['architecture']==key.kernel.architecture and d['hardware']['abi']==key.kernel.abi,'architecture mismatch')
        d['artifact']=dict(elf_sha256=digest)
        return MeasurementIdentity(self,artifact['elf_path'],key,canonical(d))

@dataclass(frozen=True)
class MeasurementIdentity:
    runtime: RuntimeContract
    elf_path: str
    native_key: MeasurementCacheKey
    identity_json: str

    def checked_key(self):
        other=self.runtime.bind(dict(elf_path=self.elf_path,elf_sha256=self.native_key.artifact.so_sha256,key=self.native_key))
        require(other.identity_json==self.identity_json,'runtime contract changed')
        return self.native_key.artifact.so_sha256,self.identity_json

    def validate(self,row):
        self.checked_key(); rt=self.runtime;digest=self.native_key.artifact.so_sha256
        require(row.get('validation_status')=='VALID' and row.get('measurement_status')=='CONFIRMED','VALID+CONFIRMED required')
        v=row.get('validation');m=row.get('measurement')
        require(isinstance(v,dict) and isinstance(m,dict),'raw receipt references required')
        rt.paths(v);rt.paths(m)
        require(v.get('measurement_key')==m.get('measurement_key')==self.native_key.digest,'measurement key mismatch')
        require(v.get('so_sha256')==digest and v.get('validation_status')=='VALID','validation artifact mismatch')
        vr=rt.json(v.get('validation_ref'),v.get('validation_sha256'))
        rt.paths(vr)
        require(vr.get('status')=='VALID' and vr.get('library_sha256')==digest,'raw validation disagrees')
        # Frozen verifier emits trials/checks; a bare VALID label is insufficient.
        checks=vr.get('checks') or [x.get('checks') for x in vr.get('trials',[])]
        require(bool(checks),'missing numerical checks')
        groups=[checks] if isinstance(checks,dict) else checks
        require(all(isinstance(x,dict) and x and all(y is True for y in x.values()) for x in groups),'numerical check failed')
        require(m.get('validation_ref')==v.get('validation_ref') and m.get('validation_sha256')==v.get('validation_sha256'),'measurement validation link')
        mr=rt.json(m.get('measurement_record_ref'),m.get('measurement_record_sha256'))
        rt.paths(mr)
        for k in ('measurement_key','measurement_status','paired_speedup','measurement_ref','paired_raw_sha256','validation_ref','validation_sha256','blocks','paired_blocks'):
            require(k in m and mr.get(k)==m[k],'raw measurement disagrees: '+k)
        require(m['measurement_status']=='CONFIRMED' and positive(row.get('speedup')) and row['speedup']==m['paired_speedup'],'unconfirmed/invalid speedup')
        pairs=m['paired_blocks'];require(type(m['blocks']) is int and m['blocks']>0 and isinstance(pairs,list) and len(pairs)==m['blocks'],'paired blocks missing')
        require(all(isinstance(pair,list) and len(pair)==2 and all(positive(v) for v in pair) for pair in pairs),'invalid timing values')
        try:raw=[json.loads(line) for line in rt.file(m['measurement_ref'],m['paired_raw_sha256']).splitlines() if line.strip()]
        except (ValueError,UnicodeError) as exc:raise RuntimeError('UNKNOWN evidence: malformed timing records') from exc
        require(raw and all(isinstance(r,dict) and positive(r.get('ms')) for r in raw),'empty/invalid raw timing records')
        measured=[r for r in raw if r.get('phase')!='warmup']
        require(len(measured)==2*m['blocks'],'raw pair count mismatch')
        require(all(r.get('affinity')==list(self.native_key.cpu_affinity) and
                    r.get('configured_threads')==self.native_key.threads for r in measured),'timing affinity/thread mismatch')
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
        return deepcopy(row)
