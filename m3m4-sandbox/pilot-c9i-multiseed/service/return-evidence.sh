#!/bin/bash
set -euo pipefail
p=/root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed
host=root@121.41.219.195
cd "$p"
ssh "$host" "cd '$p' && '$p/env312/bin/python' -B report_multiseed.py --require-complete"
ssh "$host" "cd '$p' && test -e reports/multiseed-pilot-c9i.json && find runs reports -type f -print0 | sort -z | xargs -0 sha256sum > stage2/returned-files.sha256"
rsync -a --info=progress2 --exclude='/env312/' --exclude='/stage1/' --exclude='/ipc/' --exclude='/reports/stage1-gate.*' --exclude='/stage2/seals.before' --exclude='/stage2/stage1.sha256' --exclude='/cache/' --exclude='/tmp/' --exclude='/tokenizer/' --exclude='/native-work/pydeps/' --exclude='/native-work/archive-preflight/' "$host:$p/" "$p/" >recovery/final-return.log
sha256sum -c stage2/returned-files.sha256 >recovery/returned-files.checked
printf '%s files verified\n' "$(wc -l <recovery/returned-files.checked)"
