#!/bin/bash
set -u
cd /root/ComPilot-research/feasibility-v1.1
d="$PWD/dependencies/apt/sysroot/usr"
export LD_LIBRARY_PATH="$d/lib/x86_64-linux-gnu:$d/lib/llvm-14/lib"
perf=$(find "$d" -type f -name perf | head -1)
{
date -u; uname -a; lscpu; nvidia-smi; df -B1 /root /root/autodl-tmp; cat /proc/self/status | grep -E 'Cpus_allowed_list|Mems_allowed_list|CapEff|Seccomp'; cat /sys/fs/cgroup/{cpu.max,memory.max,cpuset.cpus.effective}; for x in /sys/devices/system/cpu/cpu0/cache/index*; do paste -sd ' ' "$x"/{level,type,size,coherency_line_size,shared_cpu_list}; done
for p in /proc/net/tcp /proc/net/tcp6; do awk '$4=="0A"{print $2}' "$p" | cut -d: -f2; done
} > analyses/P0/hardware.txt
{
cat /proc/sys/kernel/perf_event_paranoid; "$perf" version
for event in cycles instructions L1-dcache-load-misses LLC-load-misses branch-misses; do
 for i in 1 2 3; do echo "$event trial $i"; taskset -c 0 "$perf" stat -x, -e "$event" -- /usr/bin/sha256sum /bin/bash; echo "exit=$?"; done
done
} > analyses/P0/perf-raw.txt 2>&1
cat analyses/P0/perf-raw.txt | head -32
find dependencies/polybench-tiramisu -name '*MEDIUM_generator.cpp' | sed 's@.*/@@'
