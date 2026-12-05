"""Frozen R3.3B schedule and same-host evidence gates."""
from collections import Counter
from dataclasses import dataclass
from hashlib import file_digest, sha256
import math
from pathlib import Path

from r3.pilot import NORMAL_ENDINGS, canonical
from .menu import MENU_VERSION
from .online import ARMS, OnlineSession

HTTP, CANDIDATES = 15, 30
PLAN_SHA256 = 'b9926b093a6e139b6e1329eb12088a4e54d64331313b4b0703aea82039a6bb54'
MODEL = {
    'repo': 'Qwen/Qwen2.5-Coder-7B-Instruct',
    'revision': 'c03e6d358207e414f1eca0bb1891e29f1db0e242',
    'service_name': 'p0-qwen',
    'temperature': 1.0,
    'top_p': 1.0,
    'max_model_len': 8192,
    'max_tokens': 512,
}
ORDER = (
    ('gemm', 601, ('C', 'C-Compact', 'Menu')),
    ('jacobi-2d', 601, ('C-Compact', 'Menu', 'C')),
    ('gemm', 701, ('Menu', 'C', 'C-Compact')),
    ('jacobi-2d', 701, ('C', 'Menu', 'C-Compact')),
)
ENDINGS = NORMAL_ENDINGS | {'MENU_EMPTY'}


def plan_hash(plan):
    return sha256(canonical(plan)).hexdigest()


def frozen_plan():
    rows = []
    for group, (operator, seed, order) in enumerate(ORDER, 1):
        for arm in order:
            index = len(rows) + 1
            rows.append(dict(index=index, group=group, operator=operator, seed=seed, arm=arm,
                             size='MEDIUM', http=HTTP, candidates=CANDIDATES,
                             run_id=f'{index:02d}-{operator}-MEDIUM-s{seed}-{arm}'))
    plan = dict(schema='r3.3b-12-run-v1', based_on='ec12d5b', menu_policy=MENU_VERSION,
                model=dict(MODEL), totals={'http': 180, 'candidates': 360}, runs=rows)
    if plan_hash(plan) != PLAN_SHA256:
        raise ValueError('frozen R3.3B plan changed')
    return plan


def boot_id():
    return Path('/proc/sys/kernel/random/boot_id').read_text().strip()


def file_hash(path):
    with Path(path).open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def runtime_identity(runtime, backend, folder, host_boot):
    """Bind the actual validated unoptimized ELF and ROOT access snapshot."""
    elf, validation, _measurement = runtime.baseline
    path = Path(elf.path).resolve(strict=True)
    with path.open('rb') as stream:
        is_elf = stream.read(4) == b'\x7fELF'
    actual = file_hash(path)
    if (not host_boot or not is_elf or not path.is_relative_to(Path(folder).resolve())
            or not elf.intact() or actual != elf.key.artifact.so_sha256
            or runtime.contract['paired_baseline'] != actual
            or validation.get('validation_status') != 'VALID' or elf.evidence.get('parallel') is not False
            or runtime.root_state.prefix):
        raise ValueError('invalid Unoptimized baseline ELF or runtime contract')

    access = backend.root_access
    record = access.record_for(runtime.root_state)
    audit = access.audit
    if (audit.get('status') != 'BOUND' or audit.get('grade') != 'ACCESS_METADATA_ONLY'
            or audit.get('native_probe_count') != 0 or not record):
        raise ValueError('missing bound RootAccess snapshot')
    return dict(boot_id=host_boot, path=str(path), elf_sha256=actual,
                root_state_id=runtime.root_state.state_id,
                root_access_sha256=sha256(canonical(record)).hexdigest(),
                program_metadata_sha256=audit['program_metadata_sha256'])


def match_identity(expected, actual):
    keys = ('boot_id', 'elf_sha256', 'root_state_id', 'root_access_sha256', 'program_metadata_sha256')
    failed = [key for key in keys if not expected.get(key) or expected.get(key) != actual.get(key)]
    if failed:
        raise ValueError('shared ELF/ROOT/boot identity differs: ' + ', '.join(failed))
    if file_hash(expected['path']) != expected['elf_sha256']:
        raise ValueError('previously pinned baseline ELF changed')


@dataclass(frozen=True)
class RunResources:
    runtime: object
    backend: object
    post: object
    folder: Path
    sink: object


def run_batch(plan, pinned_boot, approved_baselines, open_resources, sink, *, get_boot=boot_id):
    """Serial execution. All external resources are supplied by the CLI adapter."""
    if plan != frozen_plan() or not pinned_boot or get_boot() != pinned_boot:
        raise ValueError('wrong plan or CPU boot')
    if set(approved_baselines) != {'1', '2', '3', '4'}:
        raise ValueError('preflight must pin all four group baselines')
    completed, group_access, group_identity = [], {}, {}
    used = Counter(http=0, candidates=0)
    for spec in plan['runs']:
        group = spec['group']
        sink(dict(status='RUN_STARTED', run=spec))
        try:
            if get_boot() != pinned_boot:
                raise ValueError('CPU boot changed')
            with open_resources(spec) as resources:
                runtime = resources.runtime
                if ((runtime.b.kernel, runtime.b.size, runtime.b.seed) !=
                        (spec['operator'], spec['size'], spec['seed']) or resources.post.seed != spec['seed']
                        or resources.post.model != plan['model']['service_name']):
                    raise ValueError('runtime or transport differs from the frozen run')
                identity = runtime_identity(runtime, resources.backend, resources.folder, get_boot())
                match_identity(approved_baselines[str(group)], identity)
                if group in group_identity:
                    match_identity(group_identity[group], identity)
                else:
                    group_identity[group] = identity
                    group_access[group] = resources.backend.root_access
                shared_access = group_access[group]
                if not shared_access.record_for(runtime.root_state):
                    raise ValueError('shared RootAccess no longer binds current ROOT')
                resources.sink(dict(status='SHARED_BASELINE_CONFIRMED', identity=identity, group=group))
                session = OnlineSession(runtime.root_state, resources.backend, resources.post, arm=spec['arm'],
                                        program_id=spec['operator'], root_access=shared_access, sink=resources.sink)
                result = session.run()
                match_identity(identity, runtime_identity(runtime, resources.backend, resources.folder, get_boot()))
                final = result['finalizer']
                speedup = final.get('final_confirmed_speedup')
                if (result['status'] != 'PASS' or result['stop_reason'] not in ENDINGS
                        or final.get('status') != 'PASS' or final.get('baseline_sha256') != identity['elf_sha256']
                        or type(speedup) not in (int, float) or not math.isfinite(speedup) or speedup <= 0):
                    raise RuntimeError('invalid run/Finalizer/baseline receipt')
                for key in used:
                    if type(result[key]) is not int or not 0 <= result[key] <= spec[key]:
                        raise RuntimeError('invalid per-run budget receipt')
                    used[key] += result[key]
                    if used[key] > plan['totals'][key]:
                        raise RuntimeError('aggregate budget exhausted')
                record = dict(run=spec, result=result, baseline=identity, mechanisms=session.metrics.run_metrics)
                completed.append(record)
                sink(dict(status='RUN_COMPLETE', **record))
            if spec['index'] % len(ARMS) == 0:
                sink(dict(status='GROUP_COMPLETE', group=group, identity=group_identity[group]))
        except BaseException as exc:
            sink(dict(status='BATCH_ABORTED', run=spec, completed=len(completed), error=repr(exc)))
            raise
    sink(dict(status='BATCH_COMPLETE', runs=len(completed), **used))
    return completed
