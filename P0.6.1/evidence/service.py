"""One researcher-owned vLLM session for Bprime collection and four formal runs."""
import json,os,signal,socket,subprocess as sp,sys,time,urllib.request
from pathlib import Path
E=Path(__file__).resolve().parent;P=E.parent;R=P.parent;D=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.6.1/service')
def port():
 with socket.socket() as s:s.settimeout(1);return s.connect_ex(('127.0.0.1',17604))==0
def write(d):
 tmp=E/'service.tmp';tmp.write_text(json.dumps(d,indent=2));tmp.replace(E/'service.json')
def main():
 assert not port() and not (E/'service.json').exists()
 cmd=json.loads((R/'P0.6-final/evidence/session-05.json').read_text())['cmd']
 env=dict(os.environ,HF_HUB_OFFLINE='1',PYTHONDONTWRITEBYTECODE='1',CUDA_VISIBLE_DEVICES='0',OMP_NUM_THREADS='2',VLLM_NO_USAGE_STATS='1')
 for key,v in dict(HOME='home',XDG_CACHE_HOME='cache',XDG_CONFIG_HOME='config',TORCH_HOME='torch',TRITON_CACHE_DIR='triton',CUDA_CACHE_PATH='cuda',HF_HOME='hf',VLLM_CACHE_ROOT='vllm',NUMBA_CACHE_DIR='numba',MPLCONFIGDIR='mpl').items():
  f=D/v;f.mkdir(exist_ok=True,parents=True);env[key]=str(f)
 t=Path('/root/autodl-tmp/ComPilot-research/p061-tmp');t.mkdir(exist_ok=True);env.update(TMPDIR=str(t),VLLM_RPC_BASE_PATH=str(t))
 env['PATH']=str(Path(env['P0_PY']).parent)+':/usr/local/cuda/bin:'+env['PATH']
 with (E/'vllm.log').open('x') as log:
  proc=sp.Popen(cmd,cwd=R,env=env,stdout=log,stderr=sp.STDOUT,start_new_session=True)
 d=dict(command=cmd,pid=proc.pid,start=time.time());write(d)
 try:
  while proc.poll() is None:
   if (E/'stop-service').exists():break
   if 'ready' not in d:
    try:
     with urllib.request.urlopen('http://127.0.0.1:17604/v1/models',timeout=2) as resp:models=json.load(resp)
     assert any(m['id']=='p0-qwen' for m in models['data']);d.update(ready=time.time(),models=models);write(d)
    except OSError:pass
   time.sleep(1)
 finally:
  if proc.poll() is None:
   os.killpg(proc.pid,signal.SIGTERM)
   try:proc.wait(timeout=30)
   except sp.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
  d.update(end=time.time(),rc=proc.returncode,port_open_after=port());write(d)
if __name__=='__main__':main()
