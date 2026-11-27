"""Summarize complete blocks. Input is the directory written by crossover.py."""
import collections
import csv
import json
import math
from pathlib import Path
import statistics as st
import sys

p=Path(sys.argv[1])
rows=list(csv.DictReader((p/"crossover.csv").open()))
arms=["standalone","base11","base23"]
def subset(**filters):
    return [r for r in rows if all(r[k]==str(v) for k,v in filters.items())]
def summary(seq):
    xs=list(map(float,seq))
    m=st.median(xs)
    return dict(n=len(xs),median=m,scaled_mad=1.4826*st.median(abs(x-m) for x in xs),
                min=min(xs),max=max(xs))
def ratios(data, field, arms):
    by_block=collections.defaultdict(dict)
    for r in data:
        b=r["block"]
        assert r["arm"] not in by_block[b]
        by_block[b][r["arm"]]=float(r[field])
    ans={}
    for a,b in arms:
        v=sorted(block[a]/block[b] for block in by_block.values())
        s=summary(v)
        # Equal-tailed sign/order-statistic interval for population median of
        # independent blocks. It is descriptive when sequential drift occurs.
        n=len(v)
        k=0
        while k<n//2 and 2*sum(math.comb(n,i) for i in range(k+1))/(2**n)<=0.05:
            k+=1
        s["median_interval_95"]=[v[k-1],v[n-k]] if k else [None,None]
        s["ratio_above_one"]=sum(t>1 for t in v)
        ans[f"{a}/{b}"]=s
    return ans
clean=subset(phase="clean")
assert len(clean)==3*24
res={"clean_ms":{},"clean_order_ms":{},"conditioned_ms":{},"conditioned_ratios":{},
     "fixed_cpus_ms":{},"fixed_cpus_paired_ratios":{},"probe_by_cpu_ms":{}}
pairs=[("base11","standalone"),("base23","standalone"),("base23","base11")]
res["clean_paired_ratios"]=ratios(clean,"ms",pairs)
res["clean_schedule"]=dict(collections.Counter("-".join(r["arm"] for r in clean if r["block"]==str(b)) for b in range(1,25)))
for a in arms:
    res["clean_ms"][a]=summary(r["ms"] for r in subset(phase="clean",arm=a))
    res["clean_order_ms"][a]={str(i):summary(r["ms"] for r in subset(phase="clean",arm=a,position=i)) for i in (1,2,3)}
for predecessor in ("clang","selected11","selected23"):
    sub=subset(phase="conditioned",role="target",predecessor=predecessor)
    assert len(sub)==24
    res["conditioned_ratios"][predecessor]=ratios(sub,"ms",[("base11","standalone")])
    res["conditioned_ms"][predecessor]={a:summary(r["ms"] for r in sub if r["arm"]==a) for a in ("standalone","base11")}
for cpu in ("0","1","2","3"):
    sub=subset(phase="fixed_cpu_probe",cpus=cpu)
    assert len(sub)==18
    res["fixed_cpus_paired_ratios"][cpu]=ratios(sub,"ms",pairs)
    res["fixed_cpus_ms"][cpu]={a:summary(r["ms"] for r in sub if r["arm"]==a) for a in arms}
probes=subset(phase="probe")
fixed=subset(phase="fixed_cpu_probe")
assert len(probes)==36 and len(fixed)==72
res["probe_ms"]={a:summary(r["ms"] for r in probes if r["arm"]==a) for a in arms}
for phase in ("probe","fixed_cpu_probe"):
    items=subset(phase=phase)
    def counter(xs):
        return dict(collections.Counter(xs))
    res[phase+"_placement"]=dict(
        n=len(items),start_cpus=counter(r["start_cpu"] for r in items),end_cpus=counter(r["end_cpu"] for r in items),
        migrations=counter(int(r["end_migrations"])-int(r["start_migrations"]) for r in items),
        thread_counts=counter((r["start_threads"]+"/"+r["end_threads"]) for r in items),
        minmax_n0_pages=[min(int(r["start_n0_anon_pages"]) for r in items),max(int(r["end_n0_anon_pages"]) for r in items)],
        max_n1_anon_pages=max(max(int(r["start_n1_anon_pages"]),int(r["end_n1_anon_pages"])) for r in items),
        involuntary_switches=counter(r["involuntary_switches"] for r in items),
        max_minus_cpu_ms=max(float(r["ms"])-int(r["thread_cpu_ns"])/1e6 for r in items),
        min_khz=min(int(r["start_khz"]) for r in items),max_khz=max(int(r["end_khz"]) for r in items))
for cpu in ("0","1","2","3"):
    xs=[r for r in probes if r["start_cpu"]==r["end_cpu"]==cpu]
    if xs: res["probe_by_cpu_ms"][cpu]=summary(r["ms"] for r in xs)
(p/"summary.json").write_text(json.dumps(res,indent=2)+"\n")

