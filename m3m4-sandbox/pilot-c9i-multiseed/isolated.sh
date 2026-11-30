#!/bin/bash
set -eu
p=/root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed
if [ "${PILOT_MOUNT_NS:-}" != 1 ]; then exec env PILOT_MOUNT_NS=1 unshare --mount --propagation private bash "$p/isolated.sh" "$@"; fi
for d in /root/{,autodl-tmp/}ComPilot-research/feasibility-v1.1; do mount --bind "$d" "$d"; mount -o remount,bind,ro "$d"; findmnt -T "$d" -no OPTIONS |grep -qw ro; done
cd "$p"; source stage1/env.sh
export TMPDIR="$p/tmp" XDG_CACHE_HOME="$p/cache" PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false
export PYTHONPATH="$p/stage2/httpdeps:$p:$p/tokenizer:$p/../pilot-c9i-quick/deps:$PYTHONPATH"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME"
exec taskset -c 1,3,5,7 "$@"
