set -euo pipefail
cd /root/ComPilot-research/feasibility-v1.1
source observed/current_env.sh
test -f analyses/P0/pilot-end-unix
python - <<'PY'
from pathlib import Path
import json
runs=list(Path('runs').glob('P0-*/stage-30.json'))
assert len(runs)==8 and all(json.loads(f.read_text())['T']==30 for f in runs)
PY
# Only the P0 service we started is released. Check identity before sending SIGTERM.
python - <<'PY'
import os,signal
from pathlib import Path
pid=int(Path('analyses/P0/model-service.pid').read_text())
p=Path(f'/proc/{pid}/cmdline')
if p.exists():
 cmd=p.read_bytes().split(b'\x00')
 assert b'vllm.entrypoints.openai.api_server' in cmd and b'p0-qwen' in cmd
 os.kill(pid,signal.SIGTERM)
PY
export OPENBLAS_NUM_THREADS=1
date -u +%s.%N > analyses/P0/confirmation-start-unix
python -u observed/confirm_winners.py > analyses/P0/confirmation.log 2>&1
date -u +%s.%N > analyses/P0/confirmation-end-unix
touch analyses/P0/stop-monitor
python observed/audit_run.py
python observed/resource_report.py
python observed/gate_report.py
python - <<'PY'
from pathlib import Path
import time,hashlib,json,csv,statistics,subprocess
root=Path.cwd();a=root/'analyses/P0'
cost=float((a/'confirmation-end-unix').read_text())-float((a/'confirmation-start-unix').read_text())
p=root/'resource_plan.md';s=p.read_text()+f'\n最终独立验对与交错复测另耗 {cost:.1f} 秒。\n';p.write_text(s)
pair=list(csv.DictReader((a/'native-current/paired.csv').open()));noise=[]
for k in ['gemm','2mm','jacobi2d','cholesky']:
 x=[float(t['ms']) for t in pair if t['toolchain']=='tiramisu' and t['kernel']==k];m=statistics.median(x);noise.append(f'{k} {100*1.4826*statistics.median(abs(v-m) for v in x)/m:.2f}%')
with p.open('a') as f:f.write('\n11 块未调度读数的相对稳健波动（1.4826×MAD/中位数）为 '+ '、'.join(noise)+'。1.25× 竞争窗口与约 10% 的参数差异仅作为 §6.5 的待复核软阈值；有无参数可搜及参数敏感性仍需 P2 证据。\n')
r=root/'Gate_A_审阅摘要.md';lines=['','## 各 run 的交付复测','','|实例|seed|新输入验对|交错块|交付中位 ms|相对本 run 未调度基线的配对中位比|','|---|---:|---|---:|---:|---:|']
for f in sorted((root/'runs').glob('*/confirmation/result.json')):
 x=json.loads(f.read_text());lines.append(f"|{x['kernel']}|{x['seed']}|{x['selected_verify']['status']}|{x['blocks']}|{x['median_selected_ms']:.4f}|{x['median_paired_speedup']:.3f}|")
lines+=['','比值大于 1 表示交付对象在这次复测中更快。同一程序的两个 seed 均为独立过程；8 个 run 用于验证闭环与资源成本。完整失败分类见 missing_evidence.md。']
r.write_text(r.read_text()+'\n'.join(lines)+'\n')
PY
python observed/package_evidence.py
sha256sum -c manifest.sha256 > /dev/null
sha256sum -c analyses/P0/fingerprints.sha256 >/dev/null
git -C reference --no-optional-locks diff --quiet HEAD
test ! -d modules
test "$(git -C reference rev-parse HEAD)" = 0344d337125541272edd068a3a05949ed0f39cd1
test -z "$(find reference -perm /222 -print -quit)"
cat decisions/gate_log.jsonl
