"""Explicit frozen-native adapter. Construction is ONLY for --execute on Linux."""
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
from .evidence import RuntimeContract
from .root_access import RootAccess
from phase2_g.transition import native_submission,physical_cost_delta
from r2.execution import ensure_safe_outcome

def digest(p):return sha256(Path(p).read_bytes()).hexdigest()

class NativeBackend:
    def __init__(self,runtime,folder,sink):
        self.runtime=runtime;self.folder=Path(folder).resolve();self.sink=sink;self.builds={};self.trust=self.capture()
        self.root_access=RootAccess.capture(runtime)
        self.sink(dict(status='ROOT_ACCESS_BINDING',receipt=self.root_access.audit))

    def capture(self):
        """Pin actual runtime inputs before accepting any model proposal."""
        r=self.runtime;k=r.baseline[0].key;dest=self.folder/'runtime-identity';dest.mkdir()
        def snapshot(path):
            path=Path(path).resolve(strict=True);sha=digest(path);target=dest/(sha+'-'+path.name)
            shutil.copyfile(path,target)
            if digest(target)!=sha:raise RuntimeError('snapshot changed')
            return dict(path=str(target),sha256=sha)
        loaded={}
        for binary in (r.b.server,r.baseline[0].path):
            text=subprocess.check_output(['ldd',str(binary)],text=True)
            for _,path in re.findall(r'^\s*(\S+) => (/\S+)',text,re.M):loaded[digest(path)]=snapshot(path)
        if not loaded:raise RuntimeError('missing loaded library fingerprints')
        self.library_hashes=set(loaded)
        provenance=json.loads((r.b.run/'stage1d-native.json').read_bytes())
        verifier=Path(provenance['verify_entry'])
        specs=json.loads((verifier.parent/'specs.json').read_bytes())
        spec=next(s for s in specs.values() if s['kernel']==r.b.kernel and s['size']==r.b.size)
        stem=spec['stem']
        reference=verifier.parent/'bin'/(stem+'_ref.so')
        cpus=list(r.b.measure.cpus);primary=[r.b.measure.primary]
        cpu=Path('/proc/cpuinfo').read_text();model=re.search(r'^model name\s*:\s*(.+)$',cpu,re.M)
        if not model:raise RuntimeError('unknown CPU model')
        d=dict(program=dict(workload=k.workload,source=k.source),input=dict(shape=list(k.shape),io_contract=k.io_contract),
            validation=dict(verification_contract=k.verification_contract,verifier=snapshot(verifier),reference=snapshot(reference),seed=r.b.seed,input_mode='generated'),
            measurement=dict(protocol=k.measurement_protocol,paired_baseline=k.paired_baseline,
                execution=dict(baseline=dict(cpus=primary,threads=1),serial=dict(cpus=primary,threads=1),parallel=dict(cpus=sorted(cpus),threads=len(cpus)))),
            hardware=dict(cpu_model=model[1],architecture=k.kernel.architecture,abi=k.kernel.abi,boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip()),
            libraries=dict(loaded=list(loaded.values())),target=dict(compiler=k.compiler,llvm=k.llvm,halide=k.halide,tiralib=k.tiralib,
                flags=list(k.compile_options),profile=k.target_profile),affinity=dict(cpus=list(k.cpu_affinity),execution_profile=k.execution_profile),threads=dict(count=k.threads))
        path=dest/'manifest.json';path.write_bytes((json.dumps(d,indent=2)+'\n').encode())
        self.sink(dict(status='RUNTIME_IDENTITY_PINNED',manifest=str(path),sha256=digest(path),identity=d))
        return RuntimeContract(self.folder,path,digest(path))

    def contract(self,artifact):return self.trust

    def certify(self,parent,response,*,record_receipt):
        r=self.runtime;before=r.engine.cost_snapshot();row={}
        try:
            submission=native_submission(parent,response['state_version'],{k:v for k,v in response.items() if k!='control'})
            result=r.engine.apply(parent,submission)
            row.update(status=result.status,transition=result.receipt)
            if result.status=='CERTIFIED':row['state']=result.state
            ensure_safe_outcome(row);return row
        finally:
            row['physical_cost']=physical_cost_delta(before,r.engine.cost_snapshot());record_receipt(row)

    def build(self,state,*,record_receipt):
        record_receipt(dict(B=1));build=self.runtime.build(state)
        if not hasattr(build,'intact'):
            return dict(B=1,status=getattr(build,'status','HOOK_ERROR'))
        if not build.intact():raise RuntimeError('artifact changed')
        text=subprocess.check_output(['ldd',str(build.path)],text=True)
        if any(digest(p) not in self.library_hashes for _,p in re.findall(r'^\s*(\S+) => (/\S+)',text,re.M)):
            raise RuntimeError('candidate library set differs from pinned runtime')
        self.builds[state.state_id]=build
        return dict(B=1,elf_path=str(build.path),elf_sha256=build.key.artifact.so_sha256,key=build.key,parallel=build.evidence['parallel'])

    def evaluate(self,state,artifact,*,record_receipt):
        build=self.builds[state.state_id];record_receipt(dict(V=1,E=0))
        validation=self.runtime.verify(build)
        row=dict(V=1,E=0,validation=validation,validation_status=validation.get('validation_status'))
        record_receipt(row);ensure_safe_outcome(row)
        row['E']=1;record_receipt(row)
        measurement=self.runtime.measure(build,validation)
        row.update(measurement=measurement,measurement_status=measurement.get('measurement_status'),
            speedup=measurement.get('paired_speedup'),status=measurement.get('measurement_status'))
        record_receipt(row);ensure_safe_outcome(row);return row

    def finalize(self,state,speedup):
        from r2.native import NativeExecutor
        adapter=NativeExecutor(self.runtime);adapter.builds=self.builds
        return adapter.finalize(state,speedup,self.folder/'finalizer')
