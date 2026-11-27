"""Frozen P0.5 cost equations, explicit rate supplied by P0.6 scenarios."""
from pathlib import Path
from importlib.util import spec_from_file_location, module_from_spec
import sys
ROOT = Path(__file__).resolve().parents[2]
spec=spec_from_file_location("p06_old_mix", ROOT/"GateA-followup/resource/estimate.py")
old=module_from_spec(spec);sys.modules[spec.name]=old;spec.loader.exec_module(old)
def blocks(seconds,high):
 if seconds>1:return 7 if high else 5
 if seconds<.1:return 40 if high else 11
 return 11 if high else 7
def stages(groups,high,actual,cache_bytes,throughput,rate):
 slow=2 if high else 1.25
 multiplier=1.40 if high else 1.08
 retained=meta=cpu=gpu=slot=confirm=objects_count=warm_count=0
 for g in groups:
  mapping=g.mix=='map'
  r=g.runs; n=g.units; init_count=r+(30 if mapping else 0)
  executed=n*rate;built=executed*(1.10 if high else 42/41)
  width=4 if high else 2
  if g.mix in ('main8','long4'):width=min(4,width+1)
  # Tuple carries an instance key through the same inclusion rules & wall-time ordering as Gate A.
  mix=old.mixture({key:(key,row['p90wall' if high else 'wall']) for key,row in actual.items()},g.mix,high)
  for weight,key,_ in mix:
   row=actual[key]; k=row['p90k' if high else 'k'];base=row['p90wall' if high else 'wall']
   cost=max(0,base-k)+slow*k
   vb=row['verify']*multiplier
   vc=vb+2*(slow-1)*k
   # One warmup and 3 measured; stress budgets second warmup and candidate retries.
   reps=(12 if high else 4) if g.mix=='cal' else (5 if high else 4)
   base_reps=16 if g.mix=='cal' else (5 if high else 4)
   # Every measured and warmup candidate process is paired with its own fresh base process.
   paired=reps
   search=executed*(vc+reps*cost+paired*base)+(built-executed)*vc+init_count*(vb+base_reps*base)
   confirmation=r*(vb+(width-1)*vc+blocks(row['k'],high)*(base+(width-1)*cost))
   slot+=weight*search;confirm+=weight*confirmation
  events=(0 if mapping else (r+(2 if high else 1.56)*n))
  gpu+=events/throughput
  cpu+= (init_count*(32 if high else 24)+(built+init_count)*(4.3 if high else 2.15)+n*(2 if high else .60)+r*width*(4 if high else 2))/(2 if high else 4)
  # Up to three content-addressed retained winners per run, plus evidence and possible FS overhead.
  retained+=init_count*3*(256 if high else 144)*1024
  meta+=n*(256 if high else 64)*1024
  objects_count+=init_count*3;warm_count+=init_count
 margin=1.25 if high else 1.10
 startup=(2 if len(groups)>1 else 1)*((.25 if high else .10) if groups[0].mix=='map' else (.50 if high else .25))
 peak=retained/2**30+cache_bytes/2**30+(.90 if high else .35)
 root_peak=meta/2**30+(.25 if high else .125)
 return dict(rate=rate,units=sum(g.units for g in groups),runs=sum(g.runs for g in groups),elapsed_h=margin*(slot+confirm+gpu+cpu)/3600+startup,search_h=slot/3600,confirmation_h=confirm/3600,service_h=gpu/3600,cpu_budget_h=cpu/3600,data_peak_gib=peak,root_peak_gib=root_peak,shared_input_gib=cache_bytes/2**30,winners_gib=retained/2**30,root_evidence_gib=meta/2**30)
