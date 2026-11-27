from pathlib import Path
import os, csv, subprocess, json, random, statistics as st, sys, itertools, fcntl, concurrent.futures as cf
import yaml
root=Path('/root/ComPilot-research/feasibility-v1.1')
data=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1')
out=root/'P0.5/platform'
exe=data/'inventory/function_2mm_MEDIUM/run'
probe=data/'gateA-followup-2mm-drift/crossover-1/probe.so'
en=dict(os.environ,LD_PRELOAD=str(probe))
cores=sorted(os.sched_getaffinity(0))
info={}
for cpu in cores:
 d=Path(f'/sys/devices/system/cpu/cpu{cpu}')
 info[cpu]=(int((d/'topology/physical_package_id').read_text()),int((d/'topology/core_id').read_text()))
rng=random.Random(20261127)
def sample(cpu):
 p=subprocess.run(['taskset','-c',str(cpu),str(exe),'--single-run'],capture_output=True,text=True,check=True,env=en)
 probe_line=next(line for line in p.stderr.splitlines() if line.startswith('PROBE '))
 meta=list(map(int,probe_line.split()[1:]))
 assert meta[0]==meta[1]==cpu
 return [cpu,*info[cpu],float(p.stdout),meta[0],meta[1],meta[12],meta[13],meta[15],meta[16]]
lock=(root/'configs/timing.lock').open('a')
fcntl.flock(lock, fcntl.LOCK_EX)
raw=(out/'cpu-blocks.csv').open('w',newline='')
w=csv.writer(raw);w.writerow(['phase','block','cpu','socket','core','ms','cpu_before','cpu_after','kHz_before','kHz_after','nvcsw','nivcsw'])
vals={c:[] for c in cores}
for b in range(6):
 for c in rng.sample(cores,len(cores)):
  r=sample(c);w.writerow(['screen',b,*r])
  if b: vals[c].append(r[3])
 raw.flush()
med={c:st.median(v) for c,v in vals.items()}
def noise(c):
 return st.median(abs(x-med[c]) for x in vals[c])/med[c]
# Ignore physical siblings of compiler/model service CPUs 4..15. Prefer local NUMA0 and choose a compact stable speed cluster.
busy={info[x] for x in range(4,16) if x in info}
opts=[c for c in cores if info[c] not in busy and info[c][0]==0]
# Choose one logical thread per distinct physical core. Holdout checks the selected set independently.
opts=[min((k for k in opts if info[k]==i),key=lambda c:med[c]*(1+noise(c))) for i in sorted({info[c] for c in opts})]
def score(g):
 m=[med[c] for c in g];return max(m)*(1+3*(max(m)/min(m)-1)+2*max(map(noise,g)))
group=sorted(min(itertools.combinations(opts,4),key=score))
def hold(group,label):
 vs={c:[] for c in group}; sims={c:[] for c in group}
 for b in range(12):
  for c in rng.sample(group,len(group)):
   r=sample(c);vs[c].append(r[3]);w.writerow([label+'-single',b+1,*r])
  with cf.ThreadPoolExecutor(max_workers=4) as pool:
   for r in pool.map(sample,group):
    sims[r[0]].append(r[3]);w.writerow([label+'-concurrent',b+1,*r])
 raw.flush()
 return {'single':{c:st.median(v) for c,v in vs.items()},'concurrent':{c:st.median(v) for c,v in sims.items()}}
results=hold(group,'holdout')
primary=min(group,key=lambda c:abs(results['single'][c]-st.median(results['single'].values())))
def spread(a):return 100*(max(a.values())/min(a.values())-1)
summary=dict(n_cpus=len(cores),physical_cores=len(set(info.values())),logical_cpu_medians=med,group=group,primary=primary,holdout=results,single_spread_pct=spread(results['single']),concurrent_spread_pct=spread(results['concurrent']),screen_fastest_ms=min(med.values()),screen_slowest_ms=max(med.values()))
(out/'core-selection.json').write_text(json.dumps(summary,indent=2)+'\n')
profile=yaml.safe_load((root/'execution_profile.yaml').read_text());e=profile['execution_profile']
e.update(cpu_affinity=group,primary_cpu=primary,serial_affinity=[primary],numa_policy='socket 0, same NUMA node; pinned first touch',search_warmups=1,search_repetitions=3,search_score='median',speedup_denominator='within-run paired unscheduled baseline',confirmation_blocks={'over_1000_ms':[5,7],'100_to_1000_ms':[7,11],'under_100_ms':[11,24],'near_noise_max_short':40})
(root/'P0.5/execution_profile.yaml').write_text(yaml.safe_dump(profile,sort_keys=False))
print('SELECT',group,primary,results,summary['single_spread_pct'],summary['concurrent_spread_pct'])
