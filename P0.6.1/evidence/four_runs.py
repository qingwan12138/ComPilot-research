"""Four prespecified runs in counterbalanced order, one isolated measurement workload at a time."""
from pathlib import Path
import json,os,signal,subprocess as sp,sys,time
E=Path(__file__).resolve().parent;P=E.parent;R=P.parent;PY=os.environ['P0_PY']
ORDER=[('B','gemm'),('Bprime','cholesky'),('Bprime','gemm'),('B','cholesky')]
def write(path,obj):
 tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,indent=2));tmp.replace(path)
def main():
 ledger=[];status=E/'four-runs.json';no_retry=not status.exists();assert no_retry
 for arm,k in ORDER:
  out=P/'formal'/f'P061-{arm}-{k}-LARGE-s11'
  assert not out.exists()
  cmd=['taskset','-c','4-9',PY,'-B',str(P/'formal/formal_driver.py'),'--arm',arm,'--kernel',k,'--out',str(out)]
  item=dict(kernel=k,arm=arm,out=str(out),start=time.time(),cmd=cmd);ledger.append(item)
  with (E/(out.name+'.log')).open('x') as log:
   p=sp.Popen(cmd,cwd=R,stdout=log,stderr=sp.STDOUT,start_new_session=True)
  item['pid']=p.pid;write(status,ledger)
  jobs=E/(out.name+'-watchdog.json');write(jobs,[item])
  with (E/(out.name+'-watchdog.log')).open('x') as wlog:
   w=sp.Popen([PY,'-B',str(E/'watchdog.py'),str(jobs)],cwd=R,stdout=wlog,stderr=sp.STDOUT,start_new_session=True)
  try:
   while p.poll() is None:
    if w.poll() not in (None,0):raise RuntimeError('watchdog failed')
    time.sleep(.5)
  finally:
   if p.poll() is None:os.killpg(p.pid,signal.SIGTERM);p.wait()
   item.update(end=time.time(),rc=p.returncode);write(status,ledger);w.wait(timeout=15)
  if p.returncode or not (out/'summary.json').is_file():raise RuntimeError('driver stopped; inspect receipts before any recovery')
 (E/'stop-service').touch(exist_ok=False)
if __name__=='__main__':main()
