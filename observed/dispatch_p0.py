from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import os,subprocess,json,time
from itertools import product
root=Path('/root/ComPilot-research/feasibility-v1.1')
pairs=list(product(['gemm','2mm','jacobi2d','cholesky'],[11,23]))
def launch(args):
 k,s,cap=args;d=root/'runs'/f'P0-{k}-MEDIUM-s{s}';d.mkdir(exist_ok=True,parents=True)
 with (d/f'driver-{cap}.log').open('a') as f:
  return subprocess.run(['taskset','-c','4-9',os.environ['P0_PY'],str(root/'observed/p0run.py'),k,str(s),str(cap)],cwd=d,stdout=f,stderr=f).returncode
for cap in [8,30]:
 with ThreadPoolExecutor(8) as pool:rc=list(pool.map(launch,[(k,s,cap) for k,s in pairs]))
 print(cap,rc,flush=True)
 if any(rc) or any(json.loads((root/'runs'/f'P0-{k}-MEDIUM-s{s}'/'checkpoint.json').read_text())['T']<cap for k,s in pairs):break
