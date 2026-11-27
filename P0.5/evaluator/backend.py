"""Native P0.5 evaluation. Start a worker with observed/p0env.sh and $P0_PY."""
import csv
import ctypes
import fcntl
import hashlib
import json
import logging
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import time
import tempfile
import traceback
from pathlib import Path

import yaml
from tiralib.config import BaseConfig
from tiralib.tiramisu import Schedule, TiramisuProgram
from tiralib.tiramisu.function_server import ResultInterface
from measure import DATA, P05, ROOT, DiskGuard, Measurement, guard, timing_lock, write


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def zframe(payload):
    lib = ctypes.CDLL('libzstd.so.1')
    lib.ZSTD_compressBound.argtypes = [ctypes.c_size_t]
    lib.ZSTD_compressBound.restype = ctypes.c_size_t
    lib.ZSTD_compress.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
    lib.ZSTD_compress.restype = ctypes.c_size_t
    lib.ZSTD_isError.argtypes = [ctypes.c_size_t]
    out = ctypes.create_string_buffer(lib.ZSTD_compressBound(len(payload)))
    n = lib.ZSTD_compress(out, len(out), payload, len(payload), 3)
    if lib.ZSTD_isError(n):
        raise RuntimeError('zstd compression failed')
    return out.raw[:n]


class Rejected(Exception):
    def __init__(self, outcome, detail):
        super().__init__(detail)
        self.outcome = outcome


class Backend:
    """One run per worker process. Caller binds and deduplicates schedules."""
    def __init__(self, kernel, seed, run, size='MEDIUM', profile=None):
        self.kernel, self.size, self.seed = kernel, size.upper(), int(seed)
        self.run = Path(run).resolve()
        if P05 not in self.run.parents:
            raise ValueError('run must be inside P0.5')
        guard()
        self.run.mkdir(parents=True, exist_ok=True)
        profile = Path(profile or P05/'execution_profile.yaml')
        conf = yaml.safe_load(profile.read_text())['execution_profile']
        primary, cpus = conf['primary_cpu'], conf['cpu_affinity']
        if len(set(cpus)) != 4 or primary not in cpus:
            raise ValueError('execution profile must specify four CPUs and an in-group primary')
        token = hashlib.sha256(str(self.run.relative_to(P05)).encode()).hexdigest()[:20]
        self.storage = DATA/token
        self.objects = self.storage/'objects'
        self.objects.mkdir(parents=True,exist_ok=True)
        self.work = None
        self.previous_env = {}
        self.previous_temp = tempfile.tempdir
        self.lock = (self.storage/'active.lock').open('a')
        try:
            fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            self.lock.close()
            raise RuntimeError(f'run already active: {self.run}')
        self.current = self.run
        try:
            scope = dict(run=str(self.run),kernel=kernel,size=self.size,seed=self.seed,
                         execution_profile_sha256=sha(profile))
            config = self.storage/'run.json'
            if config.exists() and json.loads(config.read_text()) != scope:
                raise ValueError('run identity or frozen execution profile changed')
            write(config,scope)
            # Unique path prevents a surviving child from writing into its successor.
            removed = []
            for stale in self.storage.iterdir():
                if stale.is_dir() and (stale.name == 'scratch' or stale.name.startswith('scratch-')):
                    removed.append(stale.name)
                    shutil.rmtree(stale)
            self.work = Path(tempfile.mkdtemp(prefix='scratch-',dir=self.storage))
            for name,subdir in [('TMPDIR','tmp'),('TMP','tmp'),('TEMP','tmp'),('XDG_CACHE_HOME','cache'),
                                ('XDG_CONFIG_HOME','config'),('HOME','home')]:
                dest=self.work/subdir
                dest.mkdir(exist_ok=True)
                self.previous_env[name]=os.environ.get(name)
                os.environ[name]=str(dest)
            tempfile.tempdir=str(self.work/'tmp')
            self.log('recovery', discarded_scratch=removed, fresh_scratch=str(self.work))
            self.recover()
            self.native_setup()
            self.measure = Measurement(kernel,self.size,self.work,cpus,primary,self.seed,self.log)
            write(self.run/'backend-setup.json',dict(scope,scratch=str(self.work),objects=str(self.objects),
                  server=str(self.server),source=str(self.src),generator_sha256=sha(self.src),
                  server_sha256=sha(self.server),cpus=cpus,primary_cpu=primary))
        except BaseException:
            self.close()
            raise

    def native_setup(self):
        with (ROOT/'working_set_report.csv').open() as f:
            matches = [ROOT/r['generator'] for r in csv.DictReader(f)
                       if r['kernel'].replace('-','').replace('_','') == self.kernel.replace('-','').replace('_','')
                       and r['size']==self.size]
        self.src, = matches
        previous = Path.cwd()
        os.chdir(self.work)
        try:
            # The reference utility invokes BaseConfig.init and creates a lookup directory
            # at import. Point both actions at this run before that import.
            frozen_cfg=yaml.safe_load((ROOT/'configs/config.yaml').read_text())
            frozen_cfg['workspace']=str(self.work)
            cfg_dir=self.work/'config'
            (cfg_dir/'config.yaml').write_text(yaml.safe_dump(frozen_cfg))
            self.previous_env['TIRALIB_DIR']=os.environ.get('TIRALIB_DIR')
            os.environ['TIRALIB_DIR']=str(cfg_dir)
            import compilot_utils as cu
            cu.lookup_files_dir = str(self.work/'lookup')
            Path(cu.lookup_files_dir).mkdir(exist_ok=True)
            BaseConfig.base_config.workspace = str(self.work)
            logging.getLogger("tiralib").setLevel(logging.INFO)
            state = random.getstate()
            try:
                random.seed(str(self.run))
                self.p = TiramisuProgram.init_server(self.src.read_text(),load_annotations=True,load_tree=True)
            finally:
                random.setstate(state)
            self.nest, self.loop_names, self.ids = cu.annots_to_c_prog(self.p.annotations, True)
        finally:
            os.chdir(previous)
        self.stem = self.p.temp_files_identifier
        self.server = self.work/(self.stem+'_server')
        source = self.work/(self.stem+'_server.cpp')
        self.log('initialized_server', server_source_sha256=sha(source), generator=str(self.src))
        # The native execution server builds the object/DSO first; an empty successful
        # child terminates its wrapper stage. All actual execution uses verify/time_kernel.
        (self.work/(self.stem+'_wrapper')).symlink_to('/bin/true')
        self.cleanup()
        write(self.run/'program.json',dict(annotations=self.p.annotations, ids=self.ids,
              renamed_loops=self.loop_names, nest=self.nest, tree=str(self.p.tree),source=str(self.src)))

    def log(self, event, **data):
        line = json.dumps(dict(event=event, unix=time.time(), **data),default=str)+'\n'
        with (self.current/'native.jsonl.zst').open('ab') as f:
            f.write(zframe(line.encode()))

    def clean_folder(self, folder):
        folder = Path(folder).resolve()
        if self.run not in folder.parents:
            raise ValueError(f'candidate directory outside run: {folder}')
        folder.mkdir(parents=True,exist_ok=True)
        self.current = folder
        return folder

    def cleanup(self):
        deleted = []
        for path in self.work.iterdir():
            if path.is_file() and (path.suffix in {'.cpp','.o','.so','.h','.d'} or
                                  path.name in ('cpu.json','core') or re.fullmatch(r'core\.\d+',path.name)):
                deleted.append(dict(file=path.name,bytes=path.stat().st_size))
                path.unlink()
        for entry in (self.work/'tmp').iterdir():
            if entry.is_dir():
                shutil.rmtree(entry)
            else:
                entry.unlink()
        return deleted

    def close(self):
        if self.lock.closed:
            return
        if self.work is not None and self.work.exists():
            shutil.rmtree(self.work)
        tempfile.tempdir = self.previous_temp
        for k,v in self.previous_env.items():
            if v is None:
                os.environ.pop(k,None)
            else:
                os.environ[k]=v
        self.lock.close()

    def execute(self, operation, sched):
        cmd = [str(self.server),operation,sched]
        env = dict(os.environ, MIN_RUNS='1',MAX_RUNS='1',TIME_BUDGET='-1')
        start = time.perf_counter()
        with subprocess.Popen(cmd,cwd=self.work,env=env,stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,start_new_session=True) as proc:
            try:
                out,err = proc.communicate(timeout=240)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL)
                out,err=proc.communicate()
                self.log('native_timeout',argv=cmd,stdout=out.decode(errors='replace'),stderr=err.decode(errors='replace'))
                raise
        elapsed = time.perf_counter()-start
        self.log('native',argv=cmd,rc=proc.returncode,wall_s=elapsed,
                 stdout=out.decode(errors='replace'),stderr=err.decode(errors='replace'))
        if proc.returncode:
            raise RuntimeError(f'{operation} exited with {proc.returncode}')
        return ResultInterface(out), elapsed

    def compile(self, schedule, rec, label):
        guard()
        canonical = str(schedule)
        legality = schedule.get_legality_str()
        rec.update(S=1,legality_schedule=legality)
        result, rec['solver_s'] = self.execute('legality',legality)
        rec['legality'] = result.legality
        if not result.legality:
            raise Rejected('illegal','Tiramisu rejected the transformed schedule.')
        rec['B'] = 1
        result, rec['compile_s'] = self.execute('execution_no_check',canonical)
        path = self.work/(self.stem+'.o.so')
        if not result.success or not path.is_file():
            raise RuntimeError('native compilation failed to produce a shared object')
        rec['object_sha256'] = sha(self.work/(self.stem+'.o'))
        path = path.rename(self.work/(label+'.so'))
        (self.work/(self.stem+'.o')).unlink()
        return path

    def base_item(self):
        base = json.loads((self.run/'unscheduled/candidate.json').read_text())
        digest = base['object']
        path = self.objects/digest
        if not path.is_file():
            replay = {}
            path = self.compile(Schedule(self.p),replay,'base-rebuilt')
            self.log('rebuilt_same_run_baseline', expected=digest, observed=sha(path), native=replay)
        if sha(path) != digest:
            raise RuntimeError('same-run baseline hash mismatch')
        return path,digest,False

    def winners(self):
        path = self.run/'top3.json'
        return json.loads(path.read_text())['winners'] if path.exists() else []

    def prune(self):
        hashes = {row['object'] for row in self.winners()}
        for path in self.objects.iterdir():
            if path.name not in hashes:
                path.unlink()
        for digest in hashes:
            if not (self.objects/digest).is_file():
                raise RuntimeError(f'missing retained winner {digest}')

    def recover(self):
        pending = self.storage/'pending.json'
        if pending.exists():
            event = json.loads(pending.read_text())
            write(self.run/event['folder']/'candidate.json',event['record'])
            write(self.run/'top3.json',dict(winners=event['winners'],objects=str(self.objects)))
            pending.unlink()
        self.prune()

    def commit(self, rec, path, folder, is_base):
        entries = self.winners()
        row = {k:rec[k] for k in ('object','canonical','latency_ms','paired_speedup','normalized_latency','parallel')}
        row.update(folder=str(folder.relative_to(self.run)),baseline=is_base)
        # The baseline represents the option of applying no transformations.
        if is_base:
            row.update(normalized_latency=1.0,paired_speedup=1.0)
        # Keep the existing measurement of a retained identical binary. A second
        # schedule producing identical bytes gets independent raw data but no extra rank.
        if all(e['object'] != row['object'] for e in entries):
            entries.append(row)
        ranked = sorted(entries,key=lambda e:(e['normalized_latency'],e['folder']))
        winners = []
        for item in ranked:
            if all(w['object'] != item['object'] for w in winners):
                winners.append(item)
            if len(winners)==3:
                break
        if any(w['object']==rec['object'] for w in winners):
            dest = self.objects/rec['object']
            if not dest.exists():
                shutil.copyfile(path,self.objects/'incoming')
                os.replace(self.objects/'incoming',dest)
        rec['retained_at_commit'] = any(w['object']==rec['object'] for w in winners)
        write(self.storage/'pending.json',dict(folder=str(folder.relative_to(self.run)),
                                             record=rec,winners=winners))
        self.recover()

    def baseline(self):
        path = self.run/'unscheduled/candidate.json'
        if path.is_file():
            old = json.loads(path.read_text())
            if old['outcome']=='ran':
                return old
        return self._evaluate(Schedule(self.p),path.parent,'unscheduled','[]',True)

    def evaluate_bound(self, schedule, folder, proposal='', canonical_key=None):
        if schedule.tiramisu_program is not self.p:
            raise ValueError('schedule belongs to a different kernel instance')
        return self._evaluate(schedule,folder,proposal,canonical_key,False)

    def record_reject(self,folder,proposal,outcome,feedback):
        folder = self.clean_folder(folder)
        rec = dict(proposal=proposal,outcome=outcome,feedback=feedback,
                   T=int(outcome not in ('duplicate','no_proposal','stop','NO_CHANGE')),S=0,B=0,V=0,E=0)
        self.log('rejected',outcome=outcome,feedback=feedback)
        rec['gc_deleted'] = self.cleanup()
        write(folder/'candidate.json',rec)
        guard()
        return rec

    def _evaluate(self,schedule,folder,proposal,key,is_base):
        folder=self.clean_folder(folder)
        start = time.perf_counter()
        rec = dict(canonical=str(schedule),key=key,proposal=proposal,T=int(not is_base),S=0,B=0,V=0,E=0,
                   parallel=any(a.is_parallelization() for a in schedule.optims_list))
        path = None
        try:
            path = self.compile(schedule,rec,'candidate')
            rec['object'] = sha(path)
            candidate = (path,rec['object'],rec['parallel'])
            base = candidate if is_base else self.base_item()
            rec['baseline_sha256'] = base[1]
            with timing_lock():
                guard()
                rec['V'] = 1
                verified = self.measure.verify(path,rec['parallel'],self.seed)
                rec['verification'] = verified
                if verified['status'] != 'VALID':
                    raise Rejected('invalid_numeric' if verified['status']=='INVALID' else 'verification_unknown',
                                   'Independent numerical verification '+verified['status'])
                rec.update(self.measure.paired(folder,base,candidate,str(folder.relative_to(self.run))))
            rec.update(outcome='ran',E=1,feedback=f"Verified, median {rec['latency_ms']:.6g} ms (paired {rec['paired_speedup']:.4g}x).")
            rec['wall_s']=time.perf_counter()-start
            self.commit(rec,path,folder,is_base)
        except DiskGuard:
            rec.update(outcome='disk_guard',feedback='Free space below 3 GiB')
            raise
        except Rejected as exc:
            rec.update(outcome=exc.outcome,feedback=str(exc))
        except Exception as exc:
            self.log('exception',traceback=traceback.format_exc())
            rec.update(outcome='crash',feedback=str(exc)[:600])
        finally:
            rec['gc_deleted'] = self.cleanup()
            rec['wall_s'] = time.perf_counter()-start
            if rec.get('outcome') not in (None,'disk_guard'):
                write(folder/'candidate.json',rec)
            else:
                write(folder/'interrupted-native.json',rec)
        guard()
        return rec

    def confirm(self):
        folder = self.clean_folder(self.run/'confirmation')
        selected = self.winners()[0]
        path = self.objects/selected['object']
        if sha(path) != selected['object']:
            raise RuntimeError('selected binary hash mismatch')
        winner = (path,selected['object'],selected['parallel'])
        try:
            guard()
            base = self.base_item()
            base_rec = json.loads((self.run/'unscheduled/candidate.json').read_text())
            anchor = base_rec['latency_ms']
            result = dict(kernel=self.kernel,size=self.size,seed=self.seed,base_sha=base[1],
                          selected_sha=winner[1],selected_schedule=selected['canonical'],
                          selected_folder=selected['folder'])
            with timing_lock():
                for key,item in [('base',base),('selected',winner)]:
                    result[key+'_verify']=self.measure.verify(item[0],item[2],47000+self.seed)
                    if result[key+'_verify']['status']!='VALID':
                        raise RuntimeError('Final independent verification '+key+' '+result[key+'_verify']['status'])
                result.update(self.measure.paired(folder,base,winner,'confirmation',anchor))
            result['median_selected_ms']=result['latency_ms']
            write(folder/'result.json',result)
            return result
        finally:
            self.log('confirmation_gc',deleted=self.cleanup())
