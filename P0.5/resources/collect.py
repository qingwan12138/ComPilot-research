from pathlib import Path
import csv,json,statistics as st
D=Path(__file__).resolve().parent; P=D.parent
def read(p):
 with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
o=read(P/'verify/oracle-summary.csv'); r=read(D/'fresh-process.csv')
assert len(o)==24 and all(x['status']=='VALID' for x in o)
assert len(r)==96 and len({(x['kernel'],x['size'],x['block']) for x in r})==96
result=[]
for x in o:
 rows=[i for i in r if i['block']!='0' and i['size']==x['size'] and i['kernel']==x['kernel']]
 assert len(rows)==3 and all(i['cpu_before']==i['cpu_after']=='23' for i in rows)
 k=[float(i['kernel_ms'])/1000 for i in rows];wall=[float(i['wall_s']) for i in rows]
 result.append(dict(kernel=x['kernel'],size=x['size'],k=st.median(k),p90k=max(k),wall=st.median(wall),p90wall=max(wall),verify=float(x['verify_wall_s']),samples=len(k),stress_stat='max_of_three'))
with (D/'measured-inputs.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=result[0]);w.writeheader();w.writerows(result)
cache=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/verify/cache')
timing=list(cache.glob('*.timing.bin'));assert len(timing)==2
# The per-seed oracle inputs have exactly the same shape and buffer set as the timing input.
per_set=sum(x.stat().st_size for x in timing)
manifest=json.loads((P/'verify/cache-manifest.json').read_text())
extra_set=sum(max(x['allocated_bytes'] for x in manifest['files'] if x['kernel']==kernel) for kernel in ['cholesky','ludcmp'])
settings=dict(timing_set_bytes=per_set,logical_cache_planned=per_set*12,shared_input_bytes=manifest['allocated_bytes']+8*extra_set,current_cache_bytes=sum(x.stat().st_size for x in cache.glob('*.bin')),requests_per_s_plan=.75,requests_per_s_stress=.35,source='P0 1.06 requests/s; margins for new prompts and longer output. planning assumptions, not a P0.5 throughput measurement',notes='12 shared sets in the full reservation: 1 fixed timing, 1 independent oracle fixture, 5 search seeds, 5 distinct final seeds; reuse accepted seeds across runs. Every extra new seed for both LARGE kernels adds one set.')
(D/'resource-settings.json').write_text(json.dumps(settings,indent=2)+'\n')
