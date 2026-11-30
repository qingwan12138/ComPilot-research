#!/bin/bash
set -u
p=/root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed
cd "$p"
while :; do
 tick=$(date +%s)
 stamp=$(date -u +%Y%m%dT%H%M%SZ)
 log="recovery/$stamp.log"
 ssh -o BatchMode=yes -o ConnectTimeout=7 root@121.41.219.195 'ps -eo pid,stat,time,comm | grep -i AliYunDun' >"recovery/$stamp.security" 2>/dev/null
 rsync --rsync-path="flock -x $p/timing.lock nice -n 15 ionice -c3 taskset -c 1,3,5,7 rsync" -a --partial --delay-updates --timeout=40 -e 'ssh -o BatchMode=yes -o ConnectTimeout=8 -o ServerAliveInterval=10 -o ServerAliveCountMax=2' --exclude='env312/' --exclude='stage1/' --exclude='reports/stage1-gate.*' --exclude='service/' --exclude='tmp/' --exclude='cache/' --exclude='ipc/' --exclude='tokenizer/' --exclude='recovery/' --exclude='native-work/' --exclude='stage2/seals.before' --exclude='stage2/stage1.sha256' --exclude='*.tmp' root@121.41.219.195:"$p/" "$p/" >"$log" 2>&1
 rc=$?
 SNAP="$stamp" RC="$rc" "$p/env312/bin/python" -B - <<'PY'
import os,json,pathlib
p=pathlib.Path('.')
rows=[]
for d in sorted((p/'runs').glob('*/*')):
 if not d.is_dir(): continue
 qr={x.name.split('.')[0] for x in d.glob('q[0-9][0-9][0-9].json')}
 qi={x.name.split('.')[0] for x in d.glob('q*.intent.json')}
 rows.append(dict(run=f'{d.parent.name}/{d.name}',received=len(qr),pending_intents=sorted(qi-qr),search_complete=(d/'summary.json').is_file(),confirmed=(d/'confirmation/result.json').is_file(),three_tier=(d/'three-tier/result.json').exists()))
ev=dict(utc=os.environ['SNAP'],rsync_rc=int(os.environ['RC']),runs=rows)
with open('recovery/progress.jsonl','a') as f: f.write(json.dumps(ev)+'\n')
print(ev,flush=True)
PY
 [ ! -e recovery/stop ] || break
 # Keep snapshots at five-minute starts despite variable transfer time.
 next=$(( $tick + 300 - $(date +%s) ))
 sleep "$((next>0 && next<=300 ? next : 300))"
done
