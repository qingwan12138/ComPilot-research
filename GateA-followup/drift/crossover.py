"""Run on the P0 host with current_env.sh sourced. Outputs go in a new directory."""
import argparse
import csv
import datetime
import fcntl
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import subprocess
import struct
import tempfile
import time

ROOT = Path("/root/ComPilot-research/feasibility-v1.1")
DISK = Path("/root/autodl-tmp/ComPilot-research/feasibility-v1.1")
here = Path(__file__).resolve().parent
cli = argparse.ArgumentParser()
cli.add_argument("output", type=Path)
args = cli.parse_args()
out = args.output.resolve()
out.mkdir(exist_ok=False, parents=True)
os.sched_setaffinity(0, {4,5,6,7,8,9})
opened = (ROOT/"configs/timing.lock").open("a")
fcntl.flock(opened, fcntl.LOCK_EX)
started = datetime.datetime.now(datetime.timezone.utc).isoformat()
env = dict(os.environ, OMP_NUM_THREADS="4", HL_NUM_THREADS="4", OMP_PLACES="cores",
           OMP_PROC_BIND="close", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
env["LD_LIBRARY_PATH"] += ":" + str(ROOT/"dependencies/apt/sysroot/usr/lib/llvm-14/lib")
for name in ("LD_PRELOAD","TIRALIB_DUMP_ARRAYS"):
    env.pop(name, None)
bins = dict(standalone=ROOT/"analyses/P0/native-current/2mm/native_run",
            clang=ROOT/"analyses/P0/clang/2mm")
for seed in (11,23):
    for label in ("base","selected"):
        bins[f"{label}{seed}"] = DISK/f"confirm/P0-2mm-MEDIUM-s{seed}/{label}"
arms = ("standalone","base11","base23")
seed = 20261127
rng = random.Random(seed)
def run(cmd):
    return subprocess.check_output(cmd, env=env, text=True, stderr=subprocess.STDOUT)

metadata = dict(start_utc=started, random_seed=seed, host=os.uname().nodename,
                controller_affinity=sorted(os.sched_getaffinity(0)),
                paths={k:str(p) for k,p in bins.items()},
                sha256={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in bins.items()},
                thread_env={k:env[k] for k in ("OMP_NUM_THREADS","HL_NUM_THREADS","OMP_PLACES",
                                              "OMP_PROC_BIND","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","LD_LIBRARY_PATH")},
                cpu_list=run(["lscpu","-e=CPU,NODE,SOCKET,CORE"]),
                parent_status=run(["cat","/proc/self/status"]),
                cgroup_cpu_begin=run(["cat","/sys/fs/cgroup/cpu.stat"]),
                loadavg_begin=run(["cat","/proc/loadavg"]))
probe = out/"probe.so"
run(["cc","-O2","-shared","-fPIC",str(here/"clock_probe.c"),"-ldl","-o",str(probe)])
probe_fields = ("start_cpu end_cpu start_affinity_bits end_affinity_bits start_threads end_threads start_migrations end_migrations "
                "start_n0_anon_pages start_n1_anon_pages end_n0_anon_pages end_n1_anon_pages "
                "start_khz end_khz thread_cpu_ns voluntary_switches involuntary_switches").split()
raw = (out/"crossover.csv").open("w",newline="")
writer = csv.DictWriter(raw, fieldnames=["phase","block","position","role","arm","predecessor","cpus","ms",
                                        "wall_s","start_unix_ns",*probe_fields])
writer.writeheader()
previous = ""
def measure(phase,block,pos,arm,cpus="0-3",condition=False,instrument=False):
    global previous
    local_env=dict(env)
    if instrument:
        local_env["LD_PRELOAD"]=str(probe)
    command=["taskset","-c",cpus,str(bins[arm])]
    if arm != "clang":
        command.append("--single-run")
    begin=time.time_ns()
    p=subprocess.run(command, env=local_env, capture_output=True, text=True, timeout=60, check=True)
    sec=(time.time_ns()-begin)/1e9
    value=float(p.stdout.strip())*(1000 if arm=="clang" else 1)
    row=dict(phase=phase,block=block,position=pos,role="conditioner" if condition else "target",
             arm=arm,predecessor=previous,cpus=cpus,ms=value,wall_s=sec,start_unix_ns=begin)
    if instrument:
        facts=[line.split()[1:] for line in p.stderr.splitlines() if line.startswith("PROBE ")]
        if len(facts)!=1 or len(facts[0])!=len(probe_fields):
            raise RuntimeError((arm,p.stderr))
        row.update(zip(probe_fields,facts[0]))
        expected=15 if cpus=="0-3" else 1<<int(cpus)
        if any(int(row[k]) != expected for k in ("start_affinity_bits","end_affinity_bits")):
            raise RuntimeError((arm,"effective affinity",row))
    writer.writerow(row);raw.flush()
    previous=arm

def orders(repeats,values):
    all_orders=list(itertools.permutations(values))*repeats
    rng.shuffle(all_orders)
    return all_orders

# Primary experiment. Each triad contains all actual binaries. Each permutation has four replicates.
for block, order in enumerate(orders(4,arms),1):
    for pos, arm in enumerate(order,1):
        measure("clean",block,pos,arm)

# Preceding workload as a separate factor. Each block runs all six cells.
for block in range(1,13):
    cells=list(itertools.product(("clang","selected11","selected23"),("standalone","base11")))
    rng.shuffle(cells)
    for pos,(pre,arm) in enumerate(cells,1):
        measure("conditioned",block,pos,pre,condition=True)
        measure("conditioned",block,pos,arm)

# Instrumented replicas. First preserve the 0-3 profile, then force one core
# at a time as a sensitivity test. Original evidence uses the 0-3 mask.
for block,order in enumerate(orders(2,arms),1):
    for pos,arm in enumerate(order,1):
        measure("probe",block,pos,arm,instrument=True)
for block in range(1,7):
    cells=list(itertools.product(("0","1","2","3"),arms))
    rng.shuffle(cells)
    for pos,(cpu,arm) in enumerate(cells,1):
        measure("fixed_cpu_probe",block,pos,arm,cpus=cpu,instrument=True)
raw.close()
# Confirm the bytes entering the original executables. This separate pass
# intentionally copies the buffers outside the clean and diagnostic series.
input_probe=out/"input_probe.so"
run(["cc","-O2","-shared","-fPIC",str(here/"input_probe.c"),"-ldl","-o",str(input_probe)])
dims=[(180,210),(210,190),(190,220),(180,220)]
initializers=[lambda i,j:((i*j+1)%180)/180,lambda i,j:(i*(j+1)%190)/190,
              lambda i,j:((i*(j+3)+1)%220)/220,lambda i,j:(i*(j+2)%210)/210]
expect=b"".join(struct.pack("<d",init(i,j)) for (h,w),init in zip(dims,initializers)
                for i in range(h) for j in range(w))
input_checks={}
with tempfile.TemporaryDirectory() as temporary:
    inp=Path(temporary)/"inputs.bin"
    result=Path(temporary)/"output.bin"
    for arm in arms:
        local_env=dict(env,LD_PRELOAD=str(input_probe),INPUT_TRACE=str(inp),OUTPUT_TRACE=str(result))
        subprocess.run(["taskset","-c","0-3",str(bins[arm]),"--single-run"],env=local_env,
                       capture_output=True,check=True,timeout=60)
        data=inp.read_bytes()
        if data!=expect or result.stat().st_size!=180*220*8:
            raise ValueError(f"2mm buffer audit failed for {arm}")
        input_checks[arm]=dict(bytes=len(data),input_sha256=hashlib.sha256(data).hexdigest(),
                               D_output_sha256=hashlib.sha256(result.read_bytes()).hexdigest())
metadata["runtime_input_audit"]=input_checks
metadata.update(end_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                cgroup_cpu_end=run(["cat","/sys/fs/cgroup/cpu.stat"]),
                loadavg_end=run(["cat","/proc/loadavg"]))
(out/"session.json").write_text(json.dumps(metadata,indent=2)+"\n")

