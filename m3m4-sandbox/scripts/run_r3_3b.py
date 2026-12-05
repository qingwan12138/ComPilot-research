#!/usr/bin/env python3
"""R3.3B frozen scheduler. Default and --check are pure local inspection."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

SANDBOX = Path(__file__).resolve().parents[1]
ROOT = SANDBOX.parent
sys.path.insert(0, str(SANDBOX))


def write(path, data):
    with Path(path).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write('\n')


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--preflight', action='store_true', help='future Linux CPU/GPU preflight, no model POSTs')
    mode.add_argument('--execute', action='store_true', help='run the reviewed 12-run plan')
    for key in ('snapshot', 'pilot', 'tokenizer', 'gpu-receipt', 'preflight-receipt', 'out'):
        p.add_argument('--' + key, type=Path)
    p.add_argument('--receipt-nonce')
    return p


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()


def configure(args):
    if sys.platform != 'linux':
        raise ValueError('provisioned Linux CPU host required')
    if git('status', '--porcelain'):
        raise ValueError('a clean reviewed checkout is required')
    git('merge-base', '--is-ancestor', 'ec12d5b', 'HEAD')
    allowed = {'m3m4-sandbox/r33a/session.py', 'm3m4-sandbox/r33a/online.py',
               'm3m4-sandbox/r33a/pilot.py', 'm3m4-sandbox/scripts/run_r3_3b.py'}
    auxiliary = ('m3m4-sandbox/tests/test_r33b_', 'm3m4-sandbox/reports/R33B_')
    changes = git('diff', '--name-only', 'ec12d5b', 'HEAD', '--').splitlines()
    if not changes or any(path not in allowed and not path.startswith(auxiliary) for path in changes):
        raise ValueError('unexpected differences from reviewed R3.3A')
    if not args.receipt_nonce or args.out is None:
        raise ValueError('a fresh output path and GPU receipt nonce are required')
    for name in ('snapshot', 'pilot', 'tokenizer', 'gpu_receipt'):
        value = getattr(args, name)
        if value is None:
            raise ValueError(f'missing {name}')
        setattr(args, name, value.resolve(strict=True))
    if args.execute:
        if args.preflight_receipt is None:
            raise ValueError('execution requires a successful same-boot R3.3B preflight')
        args.preflight_receipt = args.preflight_receipt.resolve(strict=True)
    args.out = args.out.resolve()
    protected = [ROOT, args.snapshot, args.pilot, args.tokenizer]
    if args.preflight_receipt is not None:
        protected.append(args.preflight_receipt.parent)
    if args.out.exists() or any(args.out.is_relative_to(path) or path.is_relative_to(args.out) for path in protected):
        raise ValueError('fresh nonoverlapping external output directory required')
    args.base_url = 'http://127.0.0.1:17604/v1'
    args.timeout = 120.0
    args.minimum_free_gib = 8.0
    return git('rev-parse', 'HEAD')


@contextmanager
def resources(args, spec, tokenizer, *, preflight=False):
    from phase2_g.messages import WindowedPost, read_bdouble
    from r3.native import NativeBackend
    from r3.runtime_v2 import open_native_v2, validate_runtime
    from r3.session import Journal
    from r33a.pilot import RunResources

    folder = args.out / (f'group-{spec["group"]}-baseline' if preflight else spec['run_id'])
    folder.mkdir()
    sink = Journal(folder / 'events.jsonl')
    local = SimpleNamespace(**dict(vars(args), out=folder, kernel=spec['operator'], seed=spec['seed'],
                                  arm='A+G', size=spec['size'], run_id=spec['run_id'], resume=False,
                                  budget_axis='T', budget_limit=spec['http'], context_cap=args.max_model_len))
    with open_native_v2(local) as runtime:
        sink(dict(status='BASELINE_AND_ROOT_READY', certification=validate_runtime(runtime),
                  baseline=runtime.baseline[1:], certification_costs=runtime.binder.cost_snapshot()))
        backend = NativeBackend(runtime, folder, sink)
        post = None if preflight else WindowedPost(
            arm='A+G', program=runtime.program_description, bdouble=read_bdouble(), tokenizer=tokenizer,
            base_url=args.base_url, model=args.model, seed=spec['seed'], max_model_len=args.max_model_len,
            reserved_output_tokens=512, temperature=1.0, top_p=1.0, timeout=args.timeout)
        yield RunResources(runtime, backend, post, folder, sink)


def live(args, plan, commit):
    from phase2_g import stage1d_environment as env
    from phase2_g.runner import _exclusive_native_run
    from r3.session import Journal
    from r3.tokenizer import load
    from r33a.pilot import boot_id, plan_hash, run_batch, runtime_identity
    import yaml

    model = plan['model']
    args.model, args.revision, args.max_model_len = model['service_name'], model['revision'], model['max_model_len']
    tokenizer, info = load(args.tokenizer)
    if tokenizer is None or (info['model'], info['revision']) != (model['repo'], model['revision']):
        raise ValueError('hash-pinned frozen tokenizer unavailable')
    boot = boot_id()
    commitment = dict(schema='r3.3b-preflight-v1', commit=commit, plan_sha256=plan_hash(plan), boot_id=boot)
    args.out.mkdir()
    journal = Journal(args.out / 'experiment.jsonl')
    journal(dict(status='STARTED', **commitment, mode='preflight' if args.preflight else 'execute', tokenizer=info))
    with _exclusive_native_run(args.out):
        try:
            target = yaml.safe_load((args.snapshot / 'target_profile.yaml').read_text())['target_profile']
            hardware = env.check_hardware(env.hardware(), target)
            profile = yaml.safe_load((args.pilot / 'native-work/execution_profile.yaml').read_text())['execution_profile']
            if profile != dict(primary_cpu=4, cpu_affinity=[4, 2, 6, 0]):
                raise ValueError('frozen CPU affinity profile differs')
            if shutil.disk_usage(args.out).free < args.minimum_free_gib * 1024 ** 3:
                raise ValueError('insufficient disk for native evidence')
            served = env.model_identity(args)
            weights = json.loads((SANDBOX / 'r3/r32a.frozen.json').read_bytes())['effective_config']['model']['fingerprints']
            if served['weight_sha256'] != weights:
                raise ValueError('GPU weights differ from the reviewed model')
            environment = dict(hardware=hardware, model=served, libraries=env.library_identity(args),
                               execution_profile=profile, toolchain=env.toolchain_identity(args.snapshot),
                               frozen_inputs=env.frozen_input_identity(args))
            if hardware['actual']['boot_id'] != boot:
                raise ValueError('boot changed during hardware preflight')
            if args.preflight:
                env.flock_check(args.out, pilot_lock=args.pilot / 'timing.lock')
                identities = {}
                for spec in plan['runs'][::3]:
                    with resources(args, spec, tokenizer, preflight=True) as r:
                        identities[str(spec['group'])] = runtime_identity(r.runtime, r.backend, r.folder, boot_id())
                if any(identity['boot_id'] != boot for identity in identities.values()):
                    raise ValueError('boot changed while establishing ELF baselines')
                report = dict(**commitment, status='PASS', model_posts=0, environment=environment,
                              baselines=identities)
                write(args.out / 'r33b-preflight.json', report)
                journal(dict(status='PREFLIGHT_PASS', receipt=report))
            else:
                accepted = json.loads(args.preflight_receipt.read_bytes())
                if (any(accepted.get(key) != value for key, value in commitment.items())
                        or accepted.get('status') != 'PASS' or accepted.get('model_posts') != 0):
                    raise ValueError('preflight receipt differs from current plan, commit or CPU boot')
                if environment != accepted.get('environment'):
                    raise ValueError('hardware, model or native environment changed since preflight')
                results = run_batch(plan, boot, accepted['baselines'],
                                    lambda spec: resources(args, spec, tokenizer), journal)
                write(args.out / 'r33b-results.json', dict(status='PASS', **commitment, runs=results,
                                                         automatic_next_experiment=False))
        except BaseException as exc:
            journal(dict(status='ABORTED', error=repr(exc)))
            raise


def main(argv=None):
    args = parser().parse_args(argv)
    active = args.preflight or args.execute
    if active:
        commit = configure(args)
        # The versioned native runtime and the offline checkout must not load
        # different planner modules into the same process.
        from scripts.stage2b1_native_recovery import bootstrap
        bootstrap(args.snapshot)
    from r33a.pilot import frozen_plan, plan_hash
    plan = frozen_plan()
    if active:
        live(args, plan, commit)
    else:
        report = dict(status='PASS', execute=False, plan_sha256=plan_hash(plan), plan=plan)
        if args.out is not None:
            write(args.out, report)
        else:
            print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
