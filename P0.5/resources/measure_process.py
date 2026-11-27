"""Measure fresh-process whole and kernel clocks of the actual P0.5 wrapper for planning."""
from pathlib import Path
import fcntl,csv,random,time,os,subprocess as sp,json,statistics as st
P=Path(__file__).resolve().parents[1];R=P.parent
V=P/'verify'
primary=23
env=dict(os.environ,OMP_NUM_THREADS='1',HL_NUM_THREADS='1',OMP_PROC_BIND='close',OMP_PLACES='cores')
spec=list(json.loads((V/'specs.json').read_text()).values())
d=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/platform')
rng=random.Random(2026112705); cfile=d/'budget-cpu.json'
with (P/'resources/fresh-process.csv').open('x',newline='') as out:
 w=csv.writer(out);w.writerow(['block','kernel','size','kernel_ms','wall_s','cpu_before','cpu_after'])
 for block in range(4):
  for s in rng.sample(spec,len(spec)):
   with (R/'configs/timing.lock').open('r') as lock:
    fcntl.flock(lock,fcntl.LOCK_EX)
    start=time.perf_counter()
    p=sp.run(['taskset','-c',str(primary),str(V/'bin/time_kernel'),s['kernel'],s['size'],str(V/'bin'/(s['stem']+'.so'))],env=dict(env,P05_CPU_REPORT=str(cfile)),text=True,capture_output=True,check=True)
    wall=time.perf_counter()-start
    cpu=json.loads(cfile.read_text());assert cpu['main_cpu_before']==cpu['main_cpu_after']==primary
    w.writerow([block,s['kernel'],s['size'],float(p.stdout),wall,cpu['main_cpu_before'],cpu['main_cpu_after']]);out.flush()
