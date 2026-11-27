from pathlib import Path
import os,csv,json,subprocess as sp,random,statistics,math,time,fcntl
root=Path.cwd();data=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1');native=root/'analyses/P0/native-current'
def cmd(command,cpus):
 return sp.check_output(['taskset','-c',cpus,*map(str,command)],text=True,timeout=90)
for run in sorted((root/'runs').glob('P0-*')):
 cp=json.loads((run/'checkpoint.json').read_text());k=cp['kernel'];seed=cp['seed']
 base=json.loads((run/'unscheduled/candidate.json').read_text())
 if base.get('outcome')!='ran':continue
 legal=[json.loads(f.read_text()) for f in run.glob('p*/candidate.json')];valid=[r for r in legal if r.get('outcome')=='ran']
 best=min([base]+valid,key=lambda r:r['latency_ms'])
 rr=dict(kernel=k,seed=seed,search_T=cp['T'],n_valid=len(valid),selected_schedule=best['proposal'],base_sha=base['object'],selected_sha=best['object'])
 saves=run/'confirmation';saves.mkdir(exist_ok=True)
 dest=data/'confirm'/run.name;dest.mkdir(parents=True,exist_ok=True)
 for label,r in [('base',base),('selected',best)]:
  lib=data/'objects'/r['object']; assert lib.exists()
  local=dest/(label+'.so')
  if not local.exists():local.symlink_to(lib)
  rr[label+'_verify']=json.loads(cmd(['/root/miniconda3/bin/python',root/'observed/verify_object.py',k,lib,47000+seed],'0-3'))
  if rr[label+'_verify']['status']!='VALID':raise RuntimeError(str(rr))
  wrapper=native/k/('function_'+k+'_MEDIUM_wrapper.cpp')
  cmd(['g++','-O3','-std=c++17','-fno-rtti','-I'+str(root/'dependencies/polybench-tiramisu/utilities'),wrapper,'-L'+str(dest),'-Wl,-rpath,$ORIGIN','-l:'+local.name,'-ltiramisu','-lHalide','-lpthread','-ldl','-lm','-o',dest/label],'4-9')
 ratio=[];raw=[];rng=random.Random(seed+47000);block=0
 with (root/'configs/timing.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  for target in [11,24,40]:
   chunk=target-block;seq=[0,1]*(chunk//2)+([rng.randrange(2)] if chunk%2 else []);rng.shuffle(seq)
   for order in seq:
    block+=1;tms={}
    for order_idx,label in enumerate((('base','selected'),('selected','base'))[order]):
     tms[label]=float(cmd([dest/label,'--single-run'],'0-3').strip());raw.append([block,order_idx+1,label,tms[label]])
    ratio.append(tms['base']/tms['selected'])
   m=statistics.median(ratio);noise=1.4826*statistics.median(abs(x-m) for x in ratio)
   if best['object']==base['object'] or abs(m-1)>max(0.01,2*noise):break
 rr.update(blocks=block,median_paired_speedup=m,scaled_MAD=noise,median_selected_ms=statistics.median(x[3] for x in raw if x[2]=='selected'))
 with (saves/'times.csv').open('w',newline='') as f:
  w=csv.writer(f);w.writerow(['block','order','label','ms']);w.writerows(raw)
 (saves/'result.json').write_text(json.dumps(rr,indent=1))
 print(k,seed,block,m,flush=True)
