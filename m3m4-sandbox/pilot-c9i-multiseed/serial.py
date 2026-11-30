import json,os,sys,time,subprocess
from pathlib import Path
p=Path(__file__).resolve().parent
def ev(phase,spec,**extra):
 rec=dict(event=phase,unix=time.time(),**spec,**extra)
 with (p/'stage2/serial.jsonl').open('a') as f:
  print(json.dumps(rec),file=f,flush=True);os.fsync(f.fileno())
 print(rec,flush=True)
for spec in json.loads((p/'stage2/prereg.json').read_text())['runs']:
 arm,k,s=(spec[key] for key in ('group','kernel','seed'));d=p/'runs'/spec['run_id']
 if (d/'summary.json').exists() and (d/'three-tier/result.json').exists():continue
 env={**os.environ,'PILOT_SEED':str(s)}
 cmd=[sys.executable,'-Bu', 'cpilot.py' if arm=='C' else 'abpilot.py']
 if arm!='C':cmd+=['--group',arm]
 cmd+=['--kernel',k,'--out',str(d)]
 ev('start',spec)
 with (p/'logs'/f'{arm}-{k}-s{s}.log').open('a') as log:
  if not (d/'summary.json').exists():
   if d.is_dir() and any(d.glob('q*.intent.json')): raise RuntimeError(f'Existing requests require reconciliation {d}')
   if d.exists() and any(d.iterdir()): raise RuntimeError(f'Preserve partial run {d}')
   res=subprocess.run(cmd,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
  else:res=0
  if res==0:
   res=subprocess.run([sys.executable,'-Bu','three_tier.py',str(d)],env=env,stdout=log,stderr=subprocess.STDOUT).returncode
 ev('end',spec,rc=res)
 if res: sys.exit(res)
