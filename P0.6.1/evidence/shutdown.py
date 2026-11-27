from pathlib import Path
import json,socket,subprocess,datetime
E=Path(__file__).resolve().parent
service=json.loads((E/'service.json').read_text());jobs=json.loads((E/'four-runs.json').read_text())
with socket.socket() as s:port=s.connect_ex(('127.0.0.1',17604))==0
watch=[json.loads(l) for l in (E/'formal-watchdog.jsonl').read_text().splitlines()]
assert len(jobs)==4 and all(j['rc']==0 for j in jobs) and all(any(x['pgid']==j['pid'] for x in watch) for j in jobs)
stops=sum(bool(r['reason']) for r in watch);assert not port and service['rc']==0 and not stops
cmd=lambda a:subprocess.check_output(a,text=True).strip()
j=dict(time=datetime.datetime.now().astimezone().isoformat(),service_rc=service['rc'],port_open=port,watchdog_samples=len(watch),watchdog_stops=stops,gpu=cmd(['nvidia-smi','--query-gpu=name,memory.used','--format=csv,noheader']),disks=cmd(['df','-h','/','/root/autodl-tmp']),state='Gate A HOLD',P1_started=False)
(E/'shutdown.json').write_text(json.dumps(j,indent=2));print(j['gpu'],j['disks'])
