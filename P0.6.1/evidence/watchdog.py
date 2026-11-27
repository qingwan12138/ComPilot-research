"""Independent liveness and disk watchdog for the two gated formal drivers."""
import json,os,signal,sys,time,shutil,subprocess as sp
from pathlib import Path
P=Path(__file__).resolve().parents[1]
def procset(pgid):
 rows=[]
 for d in Path('/proc').glob('[0-9]*'):
  try:
   fields=(d/'stat').read_text().rsplit(')',1)[1].split()
   if int(fields[2])==pgid:rows.append((int(d.name),int(fields[11])+int(fields[12]),fields[0]))
  except (FileNotFoundError,PermissionError,ProcessLookupError,IndexError):pass
 return rows
def main():
 spec=json.loads(Path(sys.argv[1]).read_text());active={int(x['pid']):x for x in spec}
 heart={p:(None,time.monotonic()) for p in active}
 audit=P/'evidence/formal-watchdog.jsonl'
 with audit.open('a',buffering=1) as fp:
  while active:
   for pgid,row in list(active.items()):
    members=procset(pgid);alive=any(i==pgid and state!='Z' for i,j,state in members)
    out=Path(row['out']);mt=max([0]+[p.stat().st_mtime_ns for p in out.rglob('*') if p.is_file()])
    sig=(tuple((i,j) for i,j,state in members if state!='Z'),mt)
    old,last=heart[pgid]
    if sig!=old:last=time.monotonic()
    heart[pgid]=(sig,last)
    free=shutil.disk_usage('/root/autodl-tmp').free;idle=time.monotonic()-last
    error='data_disk_protection' if free<3*2**30 else ('no_process_cpu_or_artifact_progress' if idle>360 else None)
    fp.write(json.dumps(dict(unix=time.time(),pgid=pgid,kernel=row['kernel'],alive=alive,idle_s=idle,data_free=free,process_count=len(members),reason=error))+'\n')
    if not alive:del active[pgid];continue
    if error:
     os.killpg(pgid,signal.SIGTERM);del active[pgid]
   if active:time.sleep(5)
if __name__=='__main__':main()
