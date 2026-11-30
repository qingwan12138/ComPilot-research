#!/bin/bash
set -eu -o pipefail
p=/root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed
w=$p/stage1
s=${p%/*}
f=/root/ComPilot-research/feasibility-v1.1
export PYTHONDONTWRITEBYTECODE=1 GIT_OPTIONAL_LOCKS=0
cd "$w"
for file in two-minute/probe.py smoke.sh pin.c; do tar xOf ecs-check-evidence.tgz "$file" >"${file##*/}"; done
sed -i "s@/root/ecs-check@$w@g" probe.py smoke.sh
cat >env.sh <<'ENV'
source /root/ComPilot-research/feasibility-v1.1/observed/current_env.sh
p=/root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed
export PYTHONDONTWRITEBYTECODE=1
export PATH="$p/env312/bin:$PATH"
export PYTHONPATH="$p0deps/TiraLib:${p%/*}"
ENV
source env.sh
cd "$s"
python -B "$w/seals.py" >"$w/seals.dest"
cmp "$w/source-seals.txt" "$w/seals.dest"
git --no-optional-locks status -sb >"$w/git-status.txt"
test "$(git branch --show-current)" = research/m3-m4-offline-validation
test "$(git rev-parse HEAD)" = 13f7e9adfe78f91a63a8c8f48b0e64b4b50b7497
git rev-parse HEAD m3-v1.1 >"$w/refs.txt"
cd "$w"
python -B -c 'import sys,sysconfig,numpy,yaml; from tiralib.tiramisu import tiramisu_program; print(sys.version,sys.executable,sysconfig.get_config_var("SOABI"),numpy.__version__,yaml.__version__,tiramisu_program.__file__)' >python-abi.txt
bash smoke.sh >smoke.log 2>&1
gcc -shared -fPIC -O2 pin.c -ldl -pthread -o pin.so
cpus=4,2,6,0
sed -i "s/'4,6,8,10'/'$cpus'/g; s/==list(map(int,mask.split(',')))/==sorted(map(int,mask.split(',')))/" probe.py
python -B - <<'PY'
from pathlib import Path
import os,json
cpus=[4,2,6,0]
assert set(cpus)<=os.sched_getaffinity(0)
pairs=[(Path('/sys/devices/system/cpu')/f'cpu{c}'/'topology/thread_siblings_list').read_text().strip() for c in cpus]
assert len(set(pairs))==4
Path('selected.json').write_text(json.dumps(dict(timing=cpus,primary=cpus[0],siblings=pairs,allowed=sorted(os.sched_getaffinity(0)))))
PY
# Temporarily quiesce the three host agents for this benchmark if ExecStop left processes running.
pids=()
for pid in $(ps -eo pid=,comm= | awk '$2 ~ /^AliYunDun/ {print $1}'); do
  case "$(readlink -f /proc/$pid/exe || true)" in /usr/local/aegis/*) pids+=("$pid");; esac
done
resume(){ for pid in "${pids[@]}"; do kill -CONT "$pid" 2>/dev/null || true; done; ps -eo pid,stat,time,comm | grep -i AliYunDun >security-after-window.txt || true; }
trap resume EXIT
for pid in "${pids[@]}"; do kill -STOP "$pid"; done
ps -eo pid,stat,time,comm | grep -i AliYunDun >security-window-before.txt || true
for pid in "${pids[@]}"; do grep -q '^State:.*T' "/proc/$pid/status"; done
snapshot(){ cat /proc/stat >"procstat.$1"; cat /sys/fs/cgroup/cpu.stat >"cgroup.$1" 2>/dev/null || true; uptime >"load.$1"; ps -eo comm,pcpu,time --sort=-pcpu | head -25 >"process.$1" || true; }
snapshot before
flock -x "$p/timing.lock" python -B probe.py >noise-summary.txt 2>probe.err
snapshot after
ps -eo pid,stat,time,comm | grep -i AliYunDun >security-window-after.txt || true
python -B - <<'PY'
from pathlib import Path
import json,statistics
rows=json.load(open('noise.json')); body=[]
for k in ('3mm','gemm'):
 for n in (1,4):
  entries=[r for r in rows if r['kernel']==k and r['n']==n]
  assert sorted(r['block'] for r in entries)==list(range(11))
  desired=[4] if n==1 else [0,2,4,6]
  for r in entries:
   c=r['cpu'];assert sorted(c['thread_cpus_after'].values())==desired and c['main_cpu_before']==c['main_cpu_after']==4
  a=[r['ms'] for r in entries if r['block']];m=statistics.median(a);dev=[abs(x-m) for x in a]
  body.append(dict(kernel=k,threads=n,min=min(a),median=m,max=max(a),mad=statistics.median(dev),maxdev_pct=max(dev)*100/m,span_pct=(max(a)/min(a)-1)*100))
Path('gate.json').write_text(json.dumps(dict(passed=all(r['maxdev_pct']<2 for r in body),cpu_checks=len(rows),groups=body),indent=2))
PY
cat gate.json
