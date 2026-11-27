"""Execute precisely the approved P0.5 matrix, then shut down the model service started here."""
from pathlib import Path
import csv, json, os, socket, subprocess as sp, signal, sys, time, urllib.request
ROOT=Path(__file__).resolve().parents[1]
P=ROOT/'P0.5'
D=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/service')
Q=P/'evidence'; path=Q/'service.json'
def write(obj):
 t=path.with_suffix('.tmp');t.write_text(json.dumps(obj,indent=2)+'\n');t.replace(path)
def listening():
 with socket.socket() as s:
  s.settimeout(1);return s.connect_ex(('127.0.0.1',17604))==0
def main():
 ready=json.loads((Q/'prerequisites.json').read_text())
 if ready.get('stage')!='P0.5' or not ready['verified_24'] or not ready['approved_checks']:raise RuntimeError('prerequisites not verified')
 py=os.environ['P0_PY']
 dirs=[P/'runs'/f'P05-{k}-LARGE-s11' for k in ['gemm','cholesky']]
 if listening() or any(x.exists() for x in dirs) or path.exists():raise RuntimeError('Prior session or run exists. Inspect before attempting recovery.')
 for f in ('cache','torch','triton','cuda','tmp','hf','vllm','numba','mpl','cupy','config'): (D/f).mkdir(parents=True,exist_ok=True)
 env=dict(os.environ,HOME=str(D),XDG_CACHE_HOME=str(D/'cache'),XDG_CONFIG_HOME=str(D/'config'),TORCH_HOME=str(D/'torch'),TRITON_CACHE_DIR=str(D/'triton'),CUDA_CACHE_PATH=str(D/'cuda'),TMPDIR=str(D/'tmp'),HF_HOME=str(D/'hf'),VLLM_CACHE_ROOT=str(D/'vllm'),NUMBA_CACHE_DIR=str(D/'numba'),MPLCONFIGDIR=str(D/'mpl'),CUPY_CACHE_DIR=str(D/'cupy'),PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',VLLM_NO_USAGE_STATS='1',CUDA_VISIBLE_DEVICES='0',OMP_NUM_THREADS='2',PATH=str(Path(py).parent)+':/usr/local/cuda/bin:'+os.environ['PATH'])
 model=Path('/root/autodl-tmp/ComPilot-research/models/c03e6d358207e414f1eca0bb1891e29f1db0e242')
 cmd=['taskset','-c','10-15',py,'-m','vllm.entrypoints.openai.api_server','--host','127.0.0.1','--port','17604','--model',str(model),'--served-model-name','p0-qwen','--dtype','half','--max-model-len','8192','--max-num-seqs','8','--gpu-memory-utilization','0.87','--enforce-eager']
 record=dict(stage='P0.5',start=time.time(),command=cmd,runs=[])
 with (Q/'service.log').open('x') as out:
  service=sp.Popen(cmd,cwd=ROOT,env=env,stdin=sp.DEVNULL,stdout=out,stderr=sp.STDOUT,start_new_session=True)
  record['pid']=service.pid;write(record)
  try:
   for i in range(150):
    if service.poll() is not None:raise RuntimeError('service exited before ready')
    try:
     with urllib.request.urlopen('http://127.0.0.1:17604/v1/models',timeout=2) as f:
      record['models']=json.load(f)
     break
    except OSError:time.sleep(2)
   else:raise TimeoutError('service startup')
   record['ready']=time.time();write(record)
   for k,folder in zip(['gemm','cholesky'],dirs):
    cmd=['taskset','-c','4-9',py,str(P/'planner/loop.py'),'--kernel',k,'--size','LARGE','--seed','11','--budget','10','--out',str(folder)]
    progress=dict(kernel=k,start=time.time(),cmd=cmd);record['runs'].append(progress);write(record)
    client=dict(os.environ,TMPDIR=str(D/'tmp'),PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1')
    with (Q/(k+'-driver.log')).open('x') as log:
     rc=sp.run(cmd,cwd=ROOT,env=client,stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT).returncode
    progress.update(rc=rc,end=time.time());write(record)
  finally:
   if service.poll() is None:
    os.killpg(service.pid,signal.SIGTERM)
    try:service.wait(timeout=45)
    except sp.TimeoutExpired:os.killpg(service.pid,signal.SIGKILL);service.wait(timeout=20)
   record.update(stopped=time.time(),service_rc=service.returncode,port_open_after=listening());write(record)
   if record['port_open_after']:raise RuntimeError('model service still listening')
 if len(record['runs'])!=2 or any(x['rc'] for x in record['runs']):raise RuntimeError('P0.5 driver failure: see evidence')
if __name__=='__main__':main()
