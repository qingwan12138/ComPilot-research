"""Read-only ROOT access metadata adapter; no native calls or probe receipts."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from .cse import bind_record,evidence_identity

class RootAccess:
    def __init__(self):self._identity=None;self._record=None;self.audit=dict(status='UNKNOWN')

    @classmethod
    def bind(cls,root,program,key,provenance,saved_root):
        """Inputs supplied by trusted runtime, or hash-verified sealed archive reader."""
        result=cls()
        try:
            def require(ok,reason):
                if not ok:raise ValueError(reason)
            require(not root.prefix and root.version==0 and root.base_state_id is None,'not ROOT')
            require(saved_root==root.to_dict(),'ROOT certificate mismatch')
            require(root.program==key.execution_contract_fingerprint==provenance['scope']['contract'],'program identity mismatch')
            require(program['source']==provenance['generator'],'source path mismatch')
            require(key.source==provenance['generator_sha256'] and len(key.source)==64,'source fingerprint mismatch')
            ids={r:sorted(b) for r,b in root.tree.items()}
            require({r:sorted(members) for r,members in program['ids'].items()}==ids,'receiver membership mismatch')
            names={n for b in root.tree.values() for n in b}
            require(set(program['annotations']['computations'])==names,'annotation computation membership mismatch')
            for field in ('annotations','renamed_loops','nest','tree','source'):
                require(bool(program[field]),'missing '+field)
            # Reuse the census pure extractor only. Never call all_targets/native probes.
            from scripts.run_r3_0c_census import structure
            semantics=structure(root.tree,program['annotations'],root.prompt_contract(0))
            result._record=bind_record(root,dict(semantics=dict(tree=root.tree,dependence_information=semantics['dependence_information'])))
            result._identity=evidence_identity(root)
            result.audit=dict(status='BOUND',program=root.program,root_identity=result._identity,
                source=program['source'],source_sha256=key.source,
                program_metadata_sha256=sha256(json.dumps(program,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
                grade='ACCESS_METADATA_ONLY',native_probe_count=0,policy='exact ROOT only; non-ROOT UNKNOWN')
        except (KeyError,ValueError,TypeError,AttributeError) as exc:
            result.audit=dict(status='UNKNOWN',reason=str(exc),native_probe_count=0)
        return result

    @classmethod
    def capture(cls,runtime):
        """Cross-check existing run-local JSON against live runtime and actual source bytes."""
        try:
            b=runtime.b;run=Path(b.run).resolve(strict=True)
            def read(name):
                p=(run/name).resolve(strict=True)
                if not p.is_relative_to(run):raise ValueError('metadata path outside current run')
                return json.loads(p.read_bytes())
            p=read('program.json');provenance=read('stage1d-native.json');saved=read('root-state.json')
            source=Path(b.src).resolve(strict=True);key=runtime.baseline[0].key
            if (Path(p['source']).resolve(strict=True)!=source or sha256(source.read_bytes()).hexdigest()!=key.source
                or p['annotations']!=b.p.annotations or p['ids']!=b.ids or p['renamed_loops']!=b.loop_names
                or p['nest']!=b.nest or p['tree']!=str(b.p.tree) or runtime.scope.contract!=runtime.root_state.program):
                raise ValueError('live runtime/source metadata mismatch')
            return cls.bind(runtime.root_state,p,key,provenance,saved)
        except (OSError,KeyError,ValueError,TypeError,AttributeError) as exc:
            result=cls();result.audit=dict(status='UNKNOWN',reason=str(exc),native_probe_count=0);return result

    def record_for(self,state):
        if state.prefix or state.base_state_id is not None or evidence_identity(state)!=self._identity:return None
        return deepcopy(self._record)
