from pathlib import Path
import csv,json,time,os
P=Path(__file__).resolve().parents[1]
data=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5')
with (P/'evidence/disk-during.csv').open('x',newline='') as f:
 w=csv.writer(f);w.writerow(['unix','data_free_B','root_free_B','retained_ELFs','scratch_cpp_o_so'])
 while True:
  x=json.loads((P/'evidence/service.json').read_text())
  scratch=[v for run in (P/'runs').glob('*/backend-setup.json') for v in [json.loads(run.read_text())]]
  bins=sum(len(list(Path(v['objects']).glob('[0-9a-f]'*64))) for v in scratch)
  temp=sum(sum(1 for p in Path(v['scratch']).rglob('*') if p.is_file() and p.suffix in {'.cpp','.so','.o'}) for v in scratch)
  w.writerow([time.time(),os.statvfs(data).f_bavail*os.statvfs(data).f_frsize,os.statvfs('/').f_bavail*os.statvfs('/').f_frsize,bins,temp]);f.flush()
  if 'stopped' in x:break
  time.sleep(2)
