"""Load exact pure VG functions without importing the Linux-only native stack."""
import ast
import hashlib
import os
from pathlib import Path
from types import ModuleType

def frozen_root():
    bundled = Path(__file__).resolve().parents[2]
    if os.environ.get("PHASE2_FROZEN_ROOT"):
        return Path(os.environ["PHASE2_FROZEN_ROOT"]).resolve(strict=True)
    if (bundled / "P0.6-final" / "vg" / "binding.py").is_file():
        return bundled
    return (bundled / "feasibility-v1.1").resolve(strict=True)


ROOT = frozen_root() / "P0.6-final" / "vg"
binding = ModuleType("frozen_vg_binding")


def _load(filename, digest, names):
    path = ROOT / filename
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise RuntimeError(f"frozen VG source fingerprint mismatch: {path}")
    syntax = ast.parse(raw, filename=str(path))
    syntax.body = [definition for definition in syntax.body
                   if isinstance(definition, ast.FunctionDef) and definition.name in names]
    if {item.name for item in syntax.body} != set(names):
        raise RuntimeError(f"incomplete VG source: {path}")
    exec(compile(syntax, str(path), "exec"), binding.__dict__)


_load("binding.py", "2bf3a1edfe43ade171c34ca90b94630b908a19902c593dff5f0f2e1bc48d6fbc",
      ("level_of", "ensure_scope", "role_table", "projected_roles"))
_load("ownership.py", "7867beb1473b0f0ddddd8cf3f9df88faa7a8adc6f73458fa9dd53da2cabb9a47",
      ("expected_ownership", "verify_ownership"))
