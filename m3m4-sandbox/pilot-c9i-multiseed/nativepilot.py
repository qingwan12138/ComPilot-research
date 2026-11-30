"""Pilot adapter for the frozen native compiler, verifier, and paired timer."""
from pathlib import Path
import contextlib
import fcntl
import hashlib
import os
import shutil
import subprocess
import json
import time
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
WORK = HERE / 'native-work'
sys.path.insert(0,str(WORK / "pydeps"))
os.environ.setdefault("LOOKUP_DIR_SUFFIX","pilot")
os.environ.setdefault("OPENAI_API_KEY","local-native-placeholder")
FROZEN = HERE.parent.parent / 'feasibility-v1.1'
sys.path.insert(0, str(FROZEN / 'P1-Batch1'))
import driver
import backend
import coordinates
import measure

@contextlib.contextmanager
def timing_lock():
    with (HERE / 'timing.lock').open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield

class PinnedMeasurement(measure.Measurement):
    def command(self, multi):
        return super().command(multi) + [
            'env', 'PIN_CPUS=4,2,6,0', 'LD_PRELOAD='+str(HERE/'stage1/pin.so')]

    def verify(self, so, multi, seed, configured=4):
        cmd = ['taskset','-c','1,3,5,7',str(HERE/'env312/bin/python'),
               str(measure.VERIFY/'verify.py'),self.kernel,self.size,str(so),'--seed',str(seed)]
        start = time.perf_counter()
        proc = subprocess.run(cmd,env=self.env(configured==4),cwd=self.work,
                              capture_output=True,text=True,timeout=1200)
        self.log('verification',argv=cmd,rc=proc.returncode,stdout=proc.stdout,stderr=proc.stderr)
        result=json.loads(proc.stdout)
        if result.get('status') not in ('VALID','INVALID','UNKNOWN') or (
                result.get('status')=='VALID' and proc.returncode):
            raise RuntimeError('inconsistent frozen verifier verdict')
        result.update(verify_s=time.perf_counter()-start,verify_rc=proc.returncode,seed=seed,
                      configured_threads=configured)
        return result

    def read(self, arm, item, phase, block, pos):
        path,digest,parallel,*requested=item
        configured=requested[0] if requested else 4
        row=super().read(arm,(path,digest,configured==4),phase,block,pos)
        locations=sorted(row['thread_cpus_after'].values())
        expected=sorted(self.cpus) if parallel and configured==4 else [self.primary]
        if locations!=expected or row['main_cpu_before']!=4 or row['main_cpu_after']!=4:
            raise RuntimeError(f'Thread placement mismatch {row}, expected {expected}')
        if not row['kernel_end_unix']>=row['kernel_start_unix']>0:
            raise RuntimeError(f'Invalid kernel interval {row}')
        row.update(actual_threads=len(locations),intended_threads=len(expected),
                   configured_threads=configured,schedule_parallel=bool(parallel),
                   actual_cpus_after=locations, affinity=row['allowed_cpus'])
        return row

class PilotBackend(backend.Backend):
    @property
    def artifact_dir(self):
        return self.run / 'native-artifacts'

    def compile(self, schedule, rec, label):
        path = super().compile(schedule, rec, label)
        self.artifact_dir.mkdir(exist_ok=True)
        digest = backend.sha(path)
        target = self.artifact_dir / digest
        if not target.exists():
            tmp = target.with_suffix('.tmp')
            shutil.copyfile(path, tmp)
            tmp.replace(target)
        return path

def open_backend(kernel, seed, run, size='MEDIUM'):
    if size.upper() != 'MEDIUM':
        raise ValueError('Pilot verification configured for MEDIUM')
    if os.sched_getaffinity(0) != {1,3,5,7}:
        raise RuntimeError('Start pilot with taskset -c 1,3,5,7')
    backend.P05 = HERE
    measure.DATA = backend.DATA = WORK / 'evaluator'
    backend.DATA.mkdir(exist_ok=True)
    coordinates.CACHE = WORK / 'witnesses' / kernel
    backend.timing_lock = timing_lock
    backend.Measurement = PinnedMeasurement
    return PilotBackend(kernel, seed, run, size=size, profile=WORK/'execution_profile.yaml')
