"""Bounded P0.6 phase orchestration; the only entrance to real formal runs checks the signed decision."""
from pathlib import Path
import json,os,shutil,signal,socket,subprocess as sp,sys,time,urllib.request
P=Path(__file__).resolve().parent;R=P.parent; E=P/'evidence'; D=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.6-final/service')
def write(f,x):
 tmp=f.with_suffix('.tmp');tmp.write_text(json.dumps(x,indent=2)+'\n');tmp.replace(f)
def listening():
 with socket.socket() as s:s.settimeout(1);return s.connect_ex(('127.0.0.1',17604))==0
def stop(p):
 if p and p.poll() is None:
  os.killpg(p.pid,signal.SIGTERM)
  try:p.wait(timeout=25)
  except sp.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=5)
def main():
 if listening():raise RuntimeError('port already owned')
 pre=json.loads((E/'preflight.json').read_text());assert pre['all_unit_tests_passed'] and pre['replay_complete']
 attempt=1+len(list(E.glob('session-*.json'))); meta=E/f'session-{attempt:02}.json'
 svc=None;workers=[];record=dict(start=time.time(),phase='service',runs=[])
 env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',VLLM_NO_USAGE_STATS='1')
 for k,v in {'HOME':'home','TMPDIR':'tmp','XDG_CACHE_HOME':'cache','XDG_CONFIG_HOME':'config','TORCH_HOME':'torch','TRITON_CACHE_DIR':'triton','CUDA_CACHE_PATH':'cuda','HF_HOME':'hf','VLLM_CACHE_ROOT':'vllm','NUMBA_CACHE_DIR':'numba','MPLCONFIGDIR':'mpl'}.items():
  d=D/v;d.mkdir(parents=True,exist_ok=True);env[k]=str(d)
 # Short project-owned path keeps vLLM's Unix-domain sockets below Linux's 108-byte limit.
 short_tmp=Path('/root/autodl-tmp/ComPilot-research/p06-service-tmp');short_tmp.mkdir(exist_ok=True);env['TMPDIR']=str(short_tmp);env['VLLM_RPC_BASE_PATH']=str(short_tmp)
 py=env['P0_PY'];env['PATH']=str(Path(py).parent)+':/usr/local/cuda/bin:'+env['PATH']
 def launch(cmd,name,svc_env=None):
  with (E/f'{name}-{attempt:02}.log').open('x') as log:
   return sp.Popen(cmd,cwd=R,env=svc_env or env,stdout=log,stderr=sp.STDOUT,stdin=sp.DEVNULL,start_new_session=True)
 def blocking(cmd,tag):
  record.update(phase=tag);write(meta,record)
  p=launch(cmd,tag);workers.append(p);rc=p.wait()
  if rc:raise RuntimeError(f'{tag} exited {rc}')
 try:
  cmd=json.loads((R/'P0.5/evidence/service.json').read_text())['command']
  cmd=cmd+['--structured-outputs-config',json.dumps({'backend':'xgrammar','disable_fallback':True})]
  svc=launch(cmd,'model',dict(env,CUDA_VISIBLE_DEVICES='0',OMP_NUM_THREADS='2'));record.update(pid=svc.pid,cmd=cmd);write(meta,record)
  for _ in range(200):
   if svc.poll() is not None:raise RuntimeError('service exited during startup')
   try:
    with urllib.request.urlopen('http://127.0.0.1:17604/v1/models',timeout=1) as f:record['models']=json.load(f)
    break
   except OSError:time.sleep(1)
  else:raise RuntimeError('startup watchdog')
  record['ready']=time.time()
  cmd=['taskset','-c','4-9',py,str(P/'interface/driver.py')]
  if '--resume-judged' in sys.argv:
   # Analytical JSON serialization failed after the full panel was durably written.
   # Validate the preserved panel and recompute the gate, without resampling any model output.
   import hashlib
   panel=P/'interface/requests.jsonl'; g=P/'interface/probe-status.json'
   assert hashlib.sha256(panel.read_bytes()).hexdigest()=='28d3500e3fdf9bbb3be2b226fe42efa892bf664a15bdb3a4d5cca35b682faf87' and json.loads(g.read_text())['passed']
   record['resumed_panel_sha256']=hashlib.sha256(panel.read_bytes()).hexdigest()
   blocking([py,str(P/'paired_statistics.py')],'analysis')
  else:
   blocking(cmd+['probe','--service-log',str(E/f'model-{attempt:02}.log')],'probe')
   blocking(cmd+['collect','--workers','12','--permit',str(E/'preflight.json')],'collect')
   blocking(cmd+['judge'],'judge')
   blocking([py,str(P/'paired_statistics.py')],'analysis')
  gate=json.loads((E/'gate.json').read_text())
  if gate['winner'] is None:record['outcome']='STOP_AT_OFFLINE_GATE';return
  arm=gate['winner']; record['winner']=arm
  procs=[];jobs=[]
  for k in ['gemm','cholesky']:
   d=P/'formal'/f'P06F-{k}-LARGE-s11'
   if d.exists():raise RuntimeError('prior formal run; inspect before resuming')
   cmd=['taskset','-c','4-9',py,str(P/'formal/formal_driver.py'),'--arm',arm,'--kernel',k,'--size','LARGE','--seed','11','--budget','10','--out',str(d)]
   p=launch(cmd,k);workers.append(p);procs.append(p);jobs.append(dict(kernel=k,out=str(d),pid=p.pid,start=time.time(),cmd=cmd))
  record.update(phase='formal',runs=jobs);write(meta,record);wfile=E/'watchdog-jobs.json';write(wfile,jobs)
  watcher=launch([py,str(P/'formal/watchdog.py'),str(wfile)],'watchdog');workers.append(watcher)
  while any(p.poll() is None for p in procs):
   if watcher.poll() not in (None,0):raise RuntimeError('independent watchdog failed')
   for p,j in zip(procs,jobs):
    if p.poll() is not None and 'rc' not in j:j.update(end=time.time(),rc=p.returncode);write(meta,record)
   time.sleep(1)
  for p,j in zip(procs,jobs):
   if 'end' not in j:j.update(end=time.time(),rc=p.returncode)
  watcher.wait(timeout=20)
  record['outcome']='FORMAL_COMPLETED' if all(j['rc']==0 for j in jobs) else 'FORMAL_ERROR'
 except BaseException as exc:
  record['error']=repr(exc);raise
 finally:
  for p in workers:stop(p)
  stop(svc)
  record.update(end=time.time(),service_rc=svc.returncode if svc else None,port_open_after=listening());write(meta,record)
if __name__=='__main__':main()
