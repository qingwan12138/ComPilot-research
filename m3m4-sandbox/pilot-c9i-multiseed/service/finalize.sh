#!/bin/bash
set -euo pipefail
p=/root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed
h=root@121.41.219.195
cd "$p"
ssh -o BatchMode=yes "$h" 'bash -se' <<'ECS'
set -euo pipefail
p=/root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed
cd "$p"
test "$(cat stage2/window.rc)" = 0
test "$(find runs -path '*/three-tier/result.json' | wc -l)" = 18
sha256sum -c stage2/stage1.sha256 >stage2/ecs-stage1-check.txt
"$p/env312/bin/python" -B stage2/frozen-manifest.py >stage2/ecs-final.manifest
cmp ../pilot-c9i-quick/preflight/autodl-after.manifest stage2/ecs-final.manifest
cd ..; "$p/env312/bin/python" -B "$p/stage1/seals.py" >"$p/stage2/ecs-final.seals"
cd "$p"; cmp stage2/seals.before stage2/ecs-final.seals; cmp stage1/source-seals.txt stage2/ecs-final.seals
ECS
"$p/env312/bin/python" -B stage2/frozen-manifest.py >stage2/autodl-final.manifest
cmp stage2/autodl-current.manifest stage2/autodl-final.manifest
sha256sum -c stage2/stage1.sha256 >stage2/autodl-stage1-check.txt
cd ..; "$p/env312/bin/python" -B "$p/stage1/seals.py" >"$p/stage2/autodl-final.seals";cd "$p"
cmp stage1/source-seals.txt stage2/autodl-final.seals
rsync -a --info=progress2 "$h:$p/stage2/ecs-final.*" "$h:$p/stage2/ecs-stage1-check.txt" stage2/ >recovery/final-integrity-rsync.log
cmp stage2/{ecs,autodl}-final.manifest; cmp stage2/{ecs,autodl}-final.seals
"$p/env312/bin/python" -B - <<'PY'
from pathlib import Path
import json,hashlib
d=Path('stage2')
sig=lambda f:hashlib.sha256((d/f).read_bytes()).hexdigest()
data=dict(source='4090:30756',target='121.41.219.195',sealed_files_per_host=1477,receipts_per_host=6,seal_sha256=sig('ecs-final.seals'),frozen_entries_per_host=len((d/'ecs-final.manifest').read_bytes().splitlines()),frozen_manifest_sha256=sig('ecs-final.manifest'),matches_pre_pilot_manifest=True,both_hosts_match=True,stage1_gate_files_unchanged=True,stage1_files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path('reports').glob('stage1-gate.*'))},m3_commit='13f7e9adfe78f91a63a8c8f48b0e64b4b50b7497')
(d/'integrity.json').write_text(json.dumps(data,indent=2)+'\n')
PY
rsync -a stage2/integrity.json "$h:$p/stage2/"
