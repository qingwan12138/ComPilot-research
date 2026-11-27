from pathlib import Path
import csv, hashlib, json, math, statistics
d=Path(__file__).resolve().parent
raw=list(csv.DictReader((d/'fresh-process.csv').open()))
n=11
assert len(raw)==24*(n+1) and all(int(x['rc'])==0 and float(x['kernel_ms'])>0 for x in raw)
summary=list(csv.DictReader((d/'timing-summary.csv').open()))
assert len(summary)==24 and all(int(x['n'])==n for x in summary)
candidates={x['kernel']:x for x in summary if x['size']=='LARGE'}
sizes={x['kernel']:x for x in summary if x['size']=='MEDIUM'}
keys=['gemm','2mm','3mm','atax','mvt','covariance','jacobi-2d','fdtd-2d','seidel-2d','cholesky','durbin','ludcmp']
assert set(keys)==set(candidates)
lines=['# 12 个 LARGE 未调度 kernel 的单次耗时','',
'原 P0 工作负载清单每个尺寸只有 1 个未调度读数。本表来自 Gate A 补测。每个实例先用新进程预热 1 次，再用 11 个独立新进程各执行一次。每块按固定随机种子打乱 12 题 × 两种尺寸的顺序；每个实例使用原来的 inventory 可执行文件及其规范输入。共 288 次调用，其中 264 次进入统计。','',
'CPU 0–3，OpenMP 与 Halide 线程上限均为 4。整批独占 P0 测速锁。kernel 列取 wrapper 内部计时；进程列还包含创建进程、分配、初始化、冲刷缓存及退出。P10/P90 是 11 次读数的第 2/第 10 个顺序统计量。相对稳健波动取 1.4826 × MAD / 中位数。','',
'|程序|P0 原单点 ms|LARGE 中位 ms|LARGE P10–P90 ms|相对稳健波动|单次进程中位 s|MEDIUM 中位 ms|','|---|---:|---:|---:|---:|---:|---:|']
orig=list(csv.DictReader((d/'inventory-original.csv').open()))
omap={(x['kernel'],x['size']):float(x['process_timing_ms_unverified']) for x in orig}
for k in keys:
 x=candidates[k];lines.append(f"|{k}|{omap[k,'LARGE']:.3f}|{float(x['median_ms']):.3f}|{float(x['p10_ms']):.3f}–{float(x['p90_ms']):.3f}|{float(x['rMAD_pct']):.2f}%|{float(x['process_wall_median_s']):.3f}|{float(sizes[k]['median_ms']):.3f}|")
nr=sum(int(x['throttle_intervals']) for x in raw)
lines+=['',f'各调用窗口记录的容器 CPU 配额节流周期增量合计 {nr}。未记录其他租户的逐核占用。PolyBench 使用 gettimeofday，其微秒级读数分辨率与跨进程、跨时段的抖动需要分别判断。', '',
'本补测沿用原来未调度的可执行文件，只提供计时与成本。未独立验对的 LARGE 实例仍须完成数值验对才可用于候选性能反馈。Batch 1 保持预登记的 MEDIUM/LARGE 各半，按程序 × 尺寸报告噪声；较短或散布较大的实例使用配对交错与按块复测，不能仅因 LARGE 标签而提高权重。','',
'原始逐次读数见 [fresh-process.csv](fresh-process.csv)，尺寸汇总见 [timing-summary.csv](timing-summary.csv)，二进制 SHA-256 与运行配置见 [configuration.json](configuration.json)。']
(d/'LARGE_未调度复测.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

