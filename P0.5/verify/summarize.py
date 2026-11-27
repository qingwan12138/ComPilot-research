"""Cross-check published rows against raw evidence and write the section report."""
import csv,hashlib,json
from pathlib import Path
V=Path(__file__).resolve().parent
def rows(name):
    with (V/name).open() as f:return list(csv.DictReader(f))
def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
specs=json.loads((V/'specs.json').read_text())
summary=rows('oracle-summary.csv');neg=rows('negative-controls.csv');byte=rows('cache-bytes.csv')
sizes={'MEDIUM','LARGE'}
assert len(summary)==24 and len(specs)==24 and len({(x['kernel'],x['size']) for x in summary})==24
assert len(neg)==15 and all(x['observed']=='INVALID' and x['rc']=='1' and x['failed_checks'] for x in neg)
assert len({x['kernel'] for x in neg})==12
assert len(byte)==20 and all(x['byte_equal']=='True' and x['generated_sha256']==x['loaded_sha256'] for x in byte)
for x in summary:
    r=json.loads((V/x['raw']).read_text());s=next(s for s in specs.values() if (s['kernel'],s['size'])==(x['kernel'],x['size']))
    assert x['status']==r['status']=='VALID' and r['process_rc']==0 and r['deterministic']
    assert r['reference_sha256']==sha(s['reference']) and r['inventory_object_sha256']==sha(s['object']) and r['library_sha256']==sha(V/'bin'/(s['stem']+'.so'))
    assert len(r['trials'])==2 and r['output_sha256'][0]==r['output_sha256'][1]
    assert r['buffer_order']==s['names'] and len(r['input_sha256'])==len(s['names']) and len(r['expected_sha256'])==len(s['names'])
    assert all(all(t['checks'].values()) and set(t['buffers'])==set(s['names']) for t in r['trials'])
manifest=json.loads((V/'cache-manifest.json').read_text())
assert len(manifest['files'])==8 and manifest['total_bytes']==256192000
for x in manifest['files']:
    p=Path(x['path'])
    assert p.stat().st_size==x['bytes'] and sha(p)==x['sha256']
raw=rows('cache-process-raw.csv');timing=rows('cache-process-summary.csv')
assert len(raw)==12 and len({(x['kernel'],x['block'],x['mode']) for x in raw})==12 and all(x['rc']=='0' for x in raw)
vraw=rows('cache-verify-process-raw.csv');assert len(vraw)==4 and all(x['status']=='VALID' for x in vraw)
out=['# P0.5 独立验对与输入缓存',
'','12 题的 MEDIUM 和 LARGE 共 24 个原始对象全部通过数值验收。按实例复位全部缓冲区运行两次，输出摘要逐次相同。覆盖 12 题的 15 个故障库全部判为 INVALID。','',
'## 输入缓存与新进程成本','',
f"数据盘目录为 `/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/verify/cache/`。两个 LARGE 求解器各有官方测速输入和三个独立验对输入。搜索用种子 11，终验用 47011，24 项基线验收用 20261127。8 个文件逻辑共 {manifest['total_bytes']:,} B（{manifest['total_bytes']/2**20:.2f} MiB），审计时 XFS 实际分配 {manifest['allocated_bytes']:,} B（{manifest['allocated_bytes']/2**20:.2f} MiB）。",
'','官方测速输入来自原始 sidecar。独立输入用 PCG64 生成，对两个分解核构造稠密正定矩阵。每个文件按公共参数顺序连续存放 C 行优先的小端 binary64。每个缓冲区均从独立重生成的源数组与实际读回的数组作全字节比较，20/20 通过。参见 `cache-bytes.csv`、`cache-manifest.json` 和 `specs.json`。','',
'每个配对块均以固定随机种子打乱两种模式和两个实例的顺序，3 块共启动 12 个新进程。旧模式执行原始 inventory 的 run --single-run，新模式从同一 .o 链接的共享库运行同一个核，使用相同的 PolyBench 缓存刷新和计时函数。wall 从启动进程前到 wait 返回，排除共享计时锁的等待。全部绑物理核对应的 CPU 23，线程数设为 1。','',
'| LARGE 实例 | 原进程中位数 s | 加载进程中位数 s | 进程降幅 | 原核中位数 ms | 加载后核中位数 ms |',
'|---|---:|---:|---:|---:|---:|']
for x in timing:
    out.append('| {} | {:.3f} | {:.3f} | {:.2f}% | {:.3f} | {:.3f} |'.format(x['kernel'],*[float(x[k]) for k in ['inventory_process_wall_s','cached_process_wall_s','process_wall_reduction_pct','inventory_kernel_ms','cached_kernel_ms']]))
out+=['','降幅描述完整测速进程，其收益来自移出慢初始化。三个块的原始 wall 和 kernel ms 均在 `cache-process-raw.csv`。独立验对另做了一对完整进程对照，包含原始 C 参考、两次候选执行和残差计算，单对观测只描述该次运行。','',
'| LARGE 独立验对 | 重新生成 s | 加载 s | 该对耗时降低 |','|---|---:|---:|---:|']
for k in ('cholesky','ludcmp'):
    rr={x['mode']:x for x in vraw if x['kernel']==k}
    assert rr['generated']['input_sha256']==rr['cached']['input_sha256']
    a,b=[float(rr[m]['process_wall_s']) for m in ('generated','cached')]
    out.append(f'| {k} | {a:.3f} | {b:.3f} | {100*(1-b/a):.2f}% |')
out+=['','## 数值验收','',
'参考实现独立编译自 dependencies/polybench-c-4.2.1-beta 中每题原始 C 计算函数。生成的参考适配器只映射维度、常数、公开参数、临时空间和步数，编译选项为 -O3 -ffp-contract=off。原始被测对象来自数据盘 inventory，直接重链接为共享库。规格表记录 .o、初始化头、参考 C 的 SHA-256，逐例 JSON 记录实际运行的共享库和输入/输出摘要。','',
'逐元素使用 |actual − reference| ≤ atol + rtol × |reference|。容差按题固定于 oracle.py，每行实用值保存在 oracle-summary.csv。对所有公开参数逐项检查有限性，纯输入按位保持原样，可变参数对照整个数组。两次复位后的候选调用均需返回零且产生相同摘要。','',
'| 题目 | 覆盖的数值语义 | MEDIUM 进程 s | LARGE 进程 s |','|---|---|---:|---:|']
notes={'gemm':'A、B 保持，C 包含乘积与原 C 项','2mm':'A、B、C 保持，D 包含两次乘法与原 D 项','3mm':'A、B、C、D 保持，全 E 对照两条乘积链','atax':'A、x 保持，全 y 对照 Aᵀ(Ax)','mvt':'A、y1、y2 保持，x1 和 x2 分别对照','covariance':'data 原地中心化，全 cov 与其对称性','jacobi-2d':'每步先 B 后 A，两数组四边按位与初始值相同','fdtd-2d':'ex、ey、hz 全场，ey 首行最终激励，ex 首列、hz 末行末列和整个 fict','seidel-2d':'逐行原地九点更新，全 A 及四边','cholesky':'全 A 对照，正对角线、严格上三角保持，LLᵀ 重建','durbin':'全 y 递推对照、r 保持，Toeplitz 方程残差','ludcmp':'全 packed LU、前代 y、回代 x、b 保持，LU、Ly、Ux、Ax 残差'}
for k,note in notes.items():
    by={x['size']:float(x['verify_wall_s']) for x in summary if x['kernel']==k};assert set(by)==sizes
    out.append(f"| {k} | {note} | {by['MEDIUM']:.3f} | {by['LARGE']:.3f} |")
out+=['','三种 stencil 的 MEDIUM/LARGE 均检查 100/500 步。独立 C 参考执行至倒数一步后存中间值，再完成最后一步。FDTD 的最后一步使用最后一个激励值。每个可变输出在这一步至少有一点超出该题容差，三个少算一步的真实故障库分别触发拒绝。分解与求解残差以原矩阵或右端的 Frobenius/二范数归一化，阈值 2×10⁻¹²。LUDCMP 对 LU、Ly、Ux、Ax 分别使用 A、b、y、b 归一化。Durbin 额外用卷积复核 Toeplitz 系统。','',
'故障库还分别覆盖只读输入被写入、第二输出错误、末元素错误、协方差中心化副作用、非有限输出、矩阵上三角和分解因子破坏。逐项拒绝理由在 `negative-controls.csv`，原始 JSON 在 `raw/`。','',
'## 调用与复验','',
'从研究根运行。正式调用方在整个进程外持 configs/timing.lock，并设置绑核和线程数。time_kernel 每次调用输出单个毫秒值，verify.py 输出 JSON，退出码 0/1/2 依次代表 VALID/INVALID/UNKNOWN。P05_CPU_REPORT 指向可选 JSON，记录主线程实际 CPU 和核结束后尚存线程的最后 CPU。','',
'\x60\x60\x60bash','source observed/current_env.sh','V="$PWD/P0.5/verify"','S="$V/bin/function_cholesky_LARGE.so"','export OMP_NUM_THREADS=1 HL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1','flock configs/timing.lock taskset -c 23 "$V/bin/time_kernel" cholesky LARGE "$S"','flock configs/timing.lock taskset -c 23 /root/miniconda3/bin/python "$V/verify.py" cholesky LARGE "$S" --seed 11','\x60\x60\x60','',
'重建顺序为 build.py、prepare_cache.py，随后可以独立运行 run_inventory.py、measure_cache.py 和 negative_controls.py。源码和轻量证据位于研究根 P0.5/verify，bin 符号链接指向数据盘的编译产物。正式单核耗时只代表所测节点、对象和输入，单一基线种子的验收范围由表中列出的测试覆盖界定。']
(V/'独立验对与输入缓存.md').write_text('\n'.join(out).replace('\\\x60','\x60')+'\n')
print(json.dumps(dict(valid=24,negative_rejected=15,byte_checks=20,files=8,timing_processes=12,verification_comparison_processes=4,logical_cache_bytes=manifest['total_bytes'],allocated_cache_bytes=manifest['allocated_bytes'])))
