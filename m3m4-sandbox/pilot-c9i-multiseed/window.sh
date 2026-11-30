#!/bin/bash
set -eu -o pipefail
p=/root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed
cd "$p"
exec 9>stage2/experiment.lock
flock -n 9 || exit 37
curl -fsS --max-time 8 http://127.0.0.1:17604/v1/models >stage2/models.json
python3 -c "import json;assert 'p0-qwen' in [x['id'] for x in json.load(open('stage2/models.json'))['data']]"
bash isolated.sh env PILOT_SEED=11 "$p/env312/bin/python" -B abpilot.py --help >/dev/null
bash isolated.sh env PILOT_SEED=23 "$p/env312/bin/python" -B cpilot.py --help >/dev/null
declare -A paused
resume_window() {
 rc=$?; trap - EXIT
 for pid in "${!paused[@]}"; do
   if [ "$(readlink -f /proc/"$pid"/exe || true)" = "${paused[$pid]}" ]; then kill -CONT "$pid" || true; fi
 done
 ps -eo pid,stat,time,comm | grep -i AliYunDun >"stage2/security.after" || true
 echo "$rc" >"stage2/window.rc"
}
trap resume_window EXIT
trap 'exit 143' TERM INT HUP
ps -eo pid,stat,time,comm |grep -i AliYunDun >stage2/security.before || true
while read -r pid; do
 path=$(readlink -f "/proc/$pid/exe" || true)
 case "$path" in /usr/local/aegis/*) if ! grep -Eq '^State:.*[Tt] \(' "/proc/$pid/status"; then paused[$pid]=$path; kill -STOP "$pid"; fi;; esac
done < <(ps -eo pid=,comm= | awk '$2 ~ /^AliYunDun/ {print $1}')
for pid in "${!paused[@]}"; do grep -q '^State:.*T' "/proc/$pid/status"; done
ps -eo pid,stat,time,comm |grep -i AliYunDun >stage2/security.during || true
uptime >stage2/load.before
bash isolated.sh "$p/env312/bin/python" -Bu serial.py
