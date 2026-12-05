"""Versioned constructor injection, before baseline/ROOT; frozen files untouched.

Single-threaded dedicated driver only. The temporary constructor binding is
restored even when initialization fails. No native calls occur on import.
"""
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch
from .vg_unroll_v2 import VERSION, clone_binding, verify_manifest


def runtime_class(base):
    class VersionedRuntime(base):
        def __init__(self,args,native,binding,*rest):
            if args.resume:raise ValueError('R3.2 requires fresh versioned ROOT')
            revised=clone_binding(binding)
            original_bind=revised.bind;calls=[]
            def witnessed(*a,**kw):
                result=original_bind(*a,**kw)
                calls.append(dict(actions=len(a[2].actions),canonical=str(result[0])))
                return result
            revised.bind=witnessed
            # NativeRuntime constructs BoundSchedules, FrozenBinder, Engine and
            # issues its ROOT certificate using this exact module argument.
            super().__init__(args,native,revised,*rest)
            self._r32_binding=revised
            if not calls or calls[0]['actions']!=0 or self.root_state.prefix:
                raise ValueError('versioned ROOT witness missing')
            self.certification_attestation=dict(version=VERSION,root_state_id=self.root_state.state_id,
                manifest=deepcopy(verify_manifest()),root_construction_calls=deepcopy(calls),
                root_certificate_sha256=sha256(json.dumps(self.root_state.to_dict(),sort_keys=True,separators=(',',':')).encode()).hexdigest())
            validate_runtime(self)
            self.write(Path(native.run)/'r32-certification-factory.json',self.certification_attestation)
    return VersionedRuntime


def validate_runtime(runtime):
    module=runtime._r32_binding
    if (runtime.schedules.module is not module or runtime.binder.native is not runtime.schedules
            or runtime.engine.certify is not runtime.binder or module.version!=VERSION
            or module.fingerprint_manifest!=verify_manifest()):
        raise ValueError('certification object chain mismatch')
    receipt=runtime.certification_attestation
    if (receipt['root_state_id']!=runtime.root_state.state_id or runtime.root_state.prefix
            or receipt['root_certificate_sha256']!=sha256(json.dumps(runtime.root_state.to_dict(),sort_keys=True,separators=(',',':')).encode()).hexdigest()):
        raise ValueError('versioned ROOT certificate mismatch')
    return deepcopy(receipt)


@contextmanager
def open_native_v2(args):
    from phase2_g import native_runner
    with patch.object(native_runner,'NativeRuntime',runtime_class(native_runner.NativeRuntime)):
        with native_runner.open_native(args) as runtime:
            validate_runtime(runtime)
            yield runtime
