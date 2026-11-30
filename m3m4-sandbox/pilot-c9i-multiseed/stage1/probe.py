import hashlib,json,os,statistics,subprocess,time
from pathlib import Path
w=Path('/root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed/stage1')
f=Path('/root/ComPilot-research/feasibility-v1.1')
obj=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P1-Batch1/evaluator/25e001a5097e1e4fe6f3/objects/36833ccea1da27dc6c45448f0033ec063ed48bcccbb1b0bdbe20486a239953cb')
assert hashlib.sha256(obj.read_bytes()).hexdigest()==obj.name
cases={'3mm':obj,'gemm':w/'gemm/parallel.so'}
rows=[]; start=time.monotonic()
for block in range(11):
    if block: time.sleep(max(0, start + (block-1)*13.2 - time.monotonic()))
    for k in (list(cases) if block%2 else list(cases)[::-1]):
        for n in ((1,4) if block%2 else (4,1)):
            mask='4' if n==1 else '4,2,6,0'
            trace=Path.cwd()/f'cpu-{block}-{k}-{n}.json'
            env=dict(os.environ,HL_NUM_THREADS=str(n),OMP_NUM_THREADS=str(n),P05_CPU_REPORT=str(trace),PIN_CPUS='4,2,6,0',LD_PRELOAD=str(w/'pin.so'))
            out=subprocess.check_output(['taskset','-c',mask,'env',*(a+'='+env[a] for a in ['HL_NUM_THREADS','OMP_NUM_THREADS','P05_CPU_REPORT','PIN_CPUS','LD_PRELOAD']),str(f/'P1-Batch1/instrumentation/frozen/time_kernel'),k,'MEDIUM',str(cases[k])],text=True)
            cp=json.loads(trace.read_text()); assert sorted(cp['thread_cpus_after'].values())==sorted(map(int,mask.split(','))),cp
            rows.append(dict(block=block,kernel=k,n=n,ms=float(out.strip()),cpu=cp))
(Path.cwd()/'noise.json').write_text(json.dumps(rows,indent=2))
for k in cases:
 for n in (1,4):
    a=[r['ms'] for r in rows if r['kernel']==k and r['n']==n and r['block']]
    m=statistics.median(a); dev=[abs(x-m) for x in a]; mad=statistics.median(dev)
    print(k,n,'min median max MAD maxdev% span%',*(round(x,5) for x in (min(a),m,max(a),mad,100*max(dev)/m,100*(max(a)/min(a)-1))))
print('elapsed',time.monotonic()-start)
