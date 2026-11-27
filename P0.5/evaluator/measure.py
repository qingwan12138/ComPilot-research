"""P0.5 paired measurement, verification, affinity and block accounting."""
import contextlib
import fcntl
import json
import math
import os
import random
import shutil
import statistics
import subprocess
import time
from pathlib import Path

P05 = Path(__file__).resolve().parents[1]
ROOT = P05.parent
DATA = Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/evaluator')
VERIFY = P05/'verify'


def write(path, obj):
    temp = path.with_suffix(path.suffix + '.tmp')
    with temp.open('w') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, allow_nan=False)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


class DiskGuard(RuntimeError):
    pass


def guard():
    for mount in (ROOT, DATA.parent):
        if shutil.disk_usage(mount).free < 3 * 1024**3:
            raise DiskGuard(f'Free space below 3 GiB: {mount}')


@contextlib.contextmanager
def timing_lock():
    with (ROOT/'configs/timing.lock').open('r') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def policy(median_ms):
    if median_ms > 1000:
        return 'slow', [5, 7]
    if median_ms < 100:
        return 'short', [11, 24, 40]
    return 'middle', [7, 11]


def summarize(rows):
    times = {'baseline': [], 'candidate': []}
    for row in rows:
        if row['phase'] != 'warmup':
            times[row['arm']].append(row['ms'])
    bs, cs = times['baseline'], times['candidate']
    ratios = [b / c for b, c in zip(bs, cs)]
    m = statistics.median(ratios)
    mad = 1.4826 * statistics.median(abs(r-m) for r in ratios)
    return dict(blocks=len(ratios), raw_ms=cs, baseline_raw_ms=bs,
                latency_ms=statistics.median(cs), baseline_median_ms=statistics.median(bs),
                normalized_latency=statistics.median(c/b for c,b in zip(cs,bs)),
                paired_speedup=m, median_paired_speedup=m, scaled_MAD=mad)


class Measurement:
    def __init__(self, kernel, size, work, cpus, primary, seed, logger):
        self.kernel, self.size, self.work = kernel, size, work
        self.cpus, self.primary, self.seed = cpus, primary, seed
        self.log = logger

    def env(self, multi):
        n = len(self.cpus) if multi else 1
        return dict(os.environ, OMP_NUM_THREADS=str(n), HL_NUM_THREADS=str(n),
                    OMP_PROC_BIND='close', OMP_PLACES='cores', OPENBLAS_NUM_THREADS='1',
                    MKL_NUM_THREADS='1', NUMEXPR_NUM_THREADS='1', OMP_DYNAMIC='FALSE')

    def command(self, multi):
        return ['taskset','-c',','.join(map(str,self.cpus if multi else [self.primary]))]

    def verify(self, so, multi, seed):
        cmd = self.command(multi) + ['/root/miniconda3/bin/python', str(VERIFY/'verify.py'),
                                    self.kernel, self.size, str(so), '--seed', str(seed)]
        start = time.perf_counter()
        proc = subprocess.run(cmd, env=self.env(multi), capture_output=True, cwd=self.work, timeout=1200)
        self.log('verification', argv=cmd, rc=proc.returncode, stdout=proc.stdout.decode(errors='replace'),
                 stderr=proc.stderr.decode(errors='replace'))
        try:
            result = json.loads(proc.stdout)
            if result['status'] not in ('VALID', 'INVALID', 'UNKNOWN'):
                raise ValueError('unrecognized status')
            if proc.returncode and result['status'] == 'VALID':
                raise ValueError('inconsistent verifier status')
        except (ValueError, KeyError) as exc:
            result = dict(status='UNKNOWN', error=str(exc))
        result.update(verify_s=time.perf_counter()-start, verify_rc=proc.returncode, seed=seed)
        return result

    def read(self, arm, item, phase, block, pos):
        path, digest, multi = item
        cpus = self.cpus if multi else [self.primary]
        report = self.work/'cpu.json'
        report.unlink(missing_ok=True)
        cmd = self.command(multi) + [str(VERIFY/'bin/time_kernel'), self.kernel, self.size, str(path)]
        proc = subprocess.run(cmd, env=dict(self.env(multi), P05_CPU_REPORT=str(report)),
                              cwd=self.work, capture_output=True, timeout=900)
        if proc.returncode or not report.is_file():
            self.log('timing_error', argv=cmd, rc=proc.returncode, stderr=proc.stderr.decode(errors='replace'))
            raise RuntimeError(f'timer or CPU report failed (rc={proc.returncode})')
        ms = float(proc.stdout.strip())
        if not math.isfinite(ms) or ms <= 0:
            raise ValueError(f'invalid timer value {ms}')
        observed = json.loads(report.read_text())
        actual = {int(observed['main_cpu_before']), int(observed['main_cpu_after'])}
        actual.update(map(int, observed.get('thread_cpus_after', {}).values()))
        if actual.difference(cpus):
            raise RuntimeError(f'observed off-group CPU: {observed} expected {cpus}')
        return dict(phase=phase, block=block, position=pos, arm=arm, ms=ms, sha256=digest,
                    allowed_cpus=cpus, actual_cpus=sorted(actual), **observed)

    def paired(self, folder, base, candidate, tag, confirm_ms=None):
        rows = []
        rng = random.Random(f'{self.seed}/{tag}')
        tier, targets = policy(confirm_ms) if confirm_ms is not None else ('search', [3])
        source = {'baseline':base, 'candidate':candidate}
        progress = folder/'times.jsonl'
        if progress.exists():
            progress.rename(folder/f'times-interrupted-{time.time_ns()}.jsonl')
        with progress.open('x', buffering=1) as stream:
            def pair(phase, block, reverse):
                for pos, arm in enumerate(reversed(source) if reverse else source, start=1):
                    row = self.read(arm, source[arm], phase, block, pos)
                    stream.write(json.dumps(row) + '\n')
                    rows.append(row)
            pair('warmup', 0, rng.randrange(2))
            count = 0
            for target in targets:
                guard()
                count_ba = sum(r['phase'] != 'warmup' and r['position']==1 and r['arm']=='candidate' for r in rows)
                n_ba = target//2 + (rng.randrange(2) if target%2 else 0) - count_ba
                order = [True]*n_ba + [False]*(target-count-n_ba)
                rng.shuffle(order)
                for reverse in order:
                    count += 1
                    pair('measured', count, reverse)
                summary = summarize(rows)
                if confirm_ms is None:
                    reason = 'fixed_search_median_of_3'
                    break
                if base[1] == candidate[1]:
                    reason = 'same_binary_after_minimum_blocks'
                    break
                if abs(summary['paired_speedup']-1.0) > max(0.01,2*summary['scaled_MAD']):
                    reason = 'outside_prespecified_noise_band'
                    break
                reason = 'tier_cap_within_noise_band'
        return dict(summary, tier=tier, tier_reference_ms=confirm_ms, terminal_reason=reason,
                    raw_file=str(progress), warmups_per_arm=1)
