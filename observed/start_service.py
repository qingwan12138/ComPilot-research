from pathlib import Path
import subprocess,os,time,signal,socket,json
root=Path('/root/ComPilot-research/feasibility-v1.1');os.chdir(root)
f=root/'analyses/P0'
def start(cmd,log):
 with (f/log).open('ab') as out:
  p=subprocess.Popen(cmd,stdout=out,stderr=subprocess.STDOUT,start_new_session=True,stdin=subprocess.DEVNULL)
 return p.pid
with socket.socket() as s:
 if s.connect_ex(('127.0.0.1',17604))==0:raise RuntimeError('P0 port already occupied')
assert (f/'model-revision.txt').is_file()
pid=start(['bash','observed/serve_p0.sh'],'model-service.log');(f/'model-service.pid').write_text(str(pid))
mon=start(['/root/miniconda3/bin/python','observed/monitor.py'],'monitor.log');(f/'monitor.pid').write_text(str(mon))
print(pid,mon)
