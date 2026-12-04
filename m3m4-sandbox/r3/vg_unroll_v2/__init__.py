"""Explicit versioned binder factory; never changes/imports a native runtime itself.

Call clone_binding(frozen_binding) only in a reviewed native launcher. It returns
new module objects, does not monkeypatch old ones, and shares the frozen witness
binary/proof methods and resource paths. Both experiment arms must use this same
factory and fingerprint manifest. Historical runners stay on their old modules.
"""
import ast
from hashlib import sha256
import json
from pathlib import Path
from types import ModuleType

VERSION='r3.2-unroll-origin-v2'
HERE=Path(__file__).resolve().parent


def load_functions(filename,environment):
    raw=(HERE/filename).read_bytes();tree=ast.parse(raw)
    tree.body=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))]
    module=ModuleType(VERSION+'.'+filename.removesuffix('.py'))
    module.__dict__.update(environment)
    exec(compile(tree,str(HERE/filename),'exec'),module.__dict__)
    return module


def verify_manifest():
    manifest=json.loads((HERE/'manifest.json').read_bytes())
    if manifest['version']!=VERSION:raise ValueError('binder version mismatch')
    for name,digest in manifest['files'].items():
        if sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('patched binder fingerprint mismatch: '+name)
    return manifest


def clone_binding(frozen):
    manifest=verify_manifest()
    modules={'binding.py':frozen,'coordinates.py':frozen.coordinates,'split_proof.py':frozen.split_proof}
    for name,module in modules.items():
        if sha256(Path(module.__file__).read_bytes()).hexdigest()!=manifest['frozen_sources'][name]:
            raise ValueError('unexpected frozen binder source: '+name)
    coords=load_functions('coordinates.py',frozen.coordinates.__dict__)
    split=load_functions('split_proof.py',dict(frozen.split_proof.__dict__,coordinates=coords))
    binding=load_functions('binding.py',dict(frozen.__dict__,coordinates=coords,split_proof=split))
    binding.version=VERSION;binding.fingerprint_manifest=manifest
    return binding
