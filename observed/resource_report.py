import csv,statistics,math,json,time,shutil
from pathlib import Path
from collections import Counter
r=Path.cwd();a=r/'analyses/P0';dirs=sorted((r/'runs').glob('P0-*'))
def read(p):return json.loads(p.read_text())
def fmt(x,n=2):return '不可估' if x is None else f'{x:.{n}f}'
def pct(v,p):
 if not v:return None
 v=sorted(v);pos=p*(len(v)-1);return v[int(pos)]+(v[math.ceil(pos)]-v[int(pos)])*(pos-int(pos))
def filesz(d):return sum(p.stat().st_size for p in d.rglob('*') if p.is_file() and not p.is_symlink())
records=[];qs=[];cand=[];measure=[];outcomes=Counter()
for d in dirs:
 cp=read(d/'checkpoint.json');requests=[read(f) for f in sorted(d.glob('q*.json'))];cs=[read(f) for f in sorted(d.glob('p*/candidate.json'))];ms=[read(f) for f in d.glob('p*/measure.json')];base=read(d/'unscheduled/candidate.json') if (d/'unscheduled/candidate.json').exists() else {}
 record=dict(run=d.name,T=sum(x.get('T',0) for x in cs),P=cp['P'],Q_init=sum(x['kind']=='init' for x in requests),Q_opt=sum(x['kind']=='opt' and x['retry']==0 for x in requests),Q_http=len(requests),retries=sum(x['retry']>0 for x in requests),S=sum(x.get('S',0) for x in cs),B=sum(x.get('B',0) for x in cs),V=sum(x.get('V',0) for x in cs),E=sum(x.get('E',0) for x in cs),H_active=cp['active_wall_s'],run_log_bytes=filesz(d),driver_peak_kib=cp.get('peak_parent_kib'),child_peak_kib=cp.get('peak_child_kib'),init_B=base.get('B',0),init_E=base.get('E',0),stop=cp.get('stop','INTERRUPTED'))
 assert record['T']==cp['T'];records.append(record);qs+=requests;cand+=cs;measure+=ms;outcomes.update(x['outcome'] for x in cs)
with (a/'p0-run-ledger.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=records[0]);w.writeheader();w.writerows(records)
T=sum(x['T'] for x in records);B=sum(x['B'] for x in records);E=sum(x['E'] for x in records);V=sum(x['V'] for x in records);S=sum(x['S'] for x in records);H=float((a/'pilot-end-unix').read_text())-float((a/'pilot-start-unix').read_text());rate=T*3600/H
# Convert per-run, simultaneous pilot rates into scenarios, calibrated to observed aggregate throughput.
unit=[x['T']/x['H_active'] for x in records if x['T'] and x['H_active']];middle=statistics.mean(unit);ratio=[pct(unit,v)/middle for v in [.25,.75]]
qsec=[e['seconds'] for e in qs if 'seconds' in e];sample=list(csv.DictReader((a/'resource-samples.csv').open()));growth=sum(x['run_log_bytes'] for x in records)
def summ(x):return f"{len(x)} 次，中位 {fmt(pct(x,.5),3)} 秒，P90 {fmt(pct(x,.9),3)} 秒，累计 {sum(x):.2f} 秒"
solver=[c['wall_s'] for x in cand for c in x.get('native_calls',[]) if c['operation']=='legality']
compile_times=[x['compile_to_wrapper_s'] for x in cand if 'compile_to_wrapper_s' in x];verify_times=[x['verify_s'] for x in measure if 'verify_s' in x]
parts=['# P0 资源计划','',f'8 个独立 MEDIUM run 的 P0 目标为每 run 8→30 个不同调度。实际 T={T}，整个调度批次墙钟 {H:.1f} 秒，机器合计 {rate:.1f} T/h。单 run 活跃时间之和 {sum(x["H_active"] for x in records):.1f} 秒，包含初始化、模型、原生编译/分析、等待独占测速、失败与反馈。模型下载/冷启动、平台搭建、独立最终复测在此吞吐分母之外。','','|run|T|P|Q_http|S|B|V|E|活跃秒|终止原因|','|---|---:|---:|---:|---:|---:|---:|---:|---:|---|']
for x in records:parts.append('|'+ '|'.join(str(x[k]) for k in ['run','T','P','Q_http','S','B','V','E'])+f"|{x['H_active']:.1f}|{x['stop']}|")
parts += ['',f'候选 B/T={B}/{T}={B/T:.3f}，E/T={E}/{T}={E/T:.3f}，V={V}，S={S}。B 是合法性后进入原生执行构建的次数。逐 run 的 1 个初始未调度对象单列在 p0-run-ledger.csv，未占 T。候选结果 {dict(outcomes)}。',f'HTTP {summ(qsec)}。合计重试 {sum(x["retries"] for x in records)} 次，已返回的提示/生成 token 各 {sum(q.get("response",{}).get("usage",{}).get("prompt_tokens",0) for q in qs)} / {sum(q.get("response",{}).get("usage",{}).get("completion_tokens",0) for q in qs)}。',f'原生 legality/树更新 {summ(solver)}。从原生执行入口到验证 wrapper 进入 {summ(compile_times)}（含重放、codegen、链接及进程启动）。独立验证子进程 {summ(verify_times)}。',f'同时运行上限为 8 个 planner、1 个 GPU 服务、1 个独占验证/测速槽。CPU 0–3 测速、4–9 驱动与构建、10–15 推理服务。cgroup 配额 16 个 CPU 等价；CPU affinity 不等于专用物理机。监控 10 秒采样，cgroup 整体内存观测峰值 {max(int(x["cg_memory_bytes"]) for x in sample)/2**30:.2f} GiB，GPU 显存观测峰值 {max(int(x["gpu_mib"]) for x in sample)} MiB，包含服务/容器其他开销。驱动及子进程高水位见逐 run 表。',f'8 个研究日志目录含确认记录 {growth/2**20:.2f} MiB，摊到 {T} 个 T 为 {growth/T/1024:.1f} KiB/T；数据盘模型、编译产物及缓存另计。数据盘预留 3 GiB，研究根盘预留 3 GiB；达到保护线暂停新增候选并保留 checkpoint。P0 每次 HTTP 连接最多 8 秒、读取 120 秒、失败最多重试 1 次；每次合法候选原生执行上限 120 秒、数值验对 60 秒、单次测速 30 秒；P0 每 run 提案上限 100。','','## 后续预算的条件估算','','按本轮并发实测 T/h，并以各 run 单位活跃时间吞吐四分位相对均值校正，给出快慢两种情景。只覆盖 MEDIUM、小模型、当前混合失败率的运行成本。LARGE、独立 T75 与新增模块尚未实测，实际值可能超出此区间。','', '|后续范围|预算|参考机器小时|','|---|---:|---:|']
for label,low,high in [('P1 Batch 1',1440,1440),('P1 全量含 16 个 N/C',5430,5430),('P3 T30 主矩阵',4320,4320),('P3 包含 T75',6120,7920)]:
 parts.append(f'|{label}|{low}–{high} T|{low/(rate*ratio[1]):.1f}–{high/(rate*ratio[0]):.1f}|')
parts+=['','P2-M2 的 2720–3200 A 不是 T。每次尝试的验对、构建与是否计入 T 的比例尚无样本，不能给出同精度的 P2 总工期。M4 的 100–200 个状态、四种反馈、附加决策与复测另计。以上资源情景供 Gate A 审阅。']
(r/'resource_plan.md').write_text('\n'.join(parts)+'\n')
