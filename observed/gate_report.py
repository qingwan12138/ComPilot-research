from pathlib import Path
import csv,json,statistics,datetime,os,hashlib
from collections import Counter
r=Path.cwd();a=r/'analyses/P0';ledger=list(csv.DictReader((a/'p0-run-ledger.csv').open()))
T=sum(int(x['T']) for x in ledger);n=len(ledger);full=sum(int(x['T'])==30 for x in ledger)
cs=[json.loads(p.read_text()) for p in (r/'runs').glob('*/p*/candidate.json')]; counts=Counter(c['outcome'] for c in cs)
B=sum(int(x['B']) for x in ledger);E=sum(int(x['E']) for x in ledger);V=sum(int(x['V']) for x in ledger);http=sum(int(x['Q_http']) for x in ledger)
h=float((a/'pilot-end-unix').read_text())-float((a/'pilot-start-unix').read_text())
pair=list(csv.DictReader((a/'native-current/paired.csv').open())); conf=[json.loads(x.read_text()) for x in (r/'runs').glob('*/confirmation/result.json')]
assert full==8 and n==8 and T==240 and len(conf)==8
assert all(c['base_verify']['status']==c['selected_verify']['status']=='VALID' for c in conf)
w=list(csv.DictReader(open('working_set_report.csv'))); assert len(w)==24
stage8=[json.loads(x.read_text()) for x in (r/'runs').glob('*/stage-8.json')];assert len(stage8)==8 and all(s['T']==8 for s in stage8)
hold=[json.loads(x.read_text()) for x in (a/'workload-inventory').glob('*.json')];assert len(hold)==24 and all(x['status']=='EXECUTED' for x in hold)
stamp=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec='seconds')
s=['# Gate A 人工审阅摘要','',f'P0 停机时间（北京时间）{stamp}。状态建议 **PASS_WITH_LIMITATIONS**。等待人工裁决。','',f'四题 × 两个独立 seed 的 {full}/{n} 个 MEDIUM run 均先到 T8，再恢复 checkpoint 至 T30。合计 {T} 次不同调度提交，{http} 次实际 HTTP 请求，{B} 次候选构建、{V} 次独立验对、{E} 个候选获准测速。8 个交付实例均用新的独立输入复核，并与未调度对象交错复测。机器吞吐 {T*3600/h:.1f} T/h，闭环批次占用 {h/60:.1f} 分钟。','',f'候选、接口及停止事件分布为 {dict(counts)}。合法候选的原始读数、错误、未产生调度的回复、token、回放命令、checkpoint 以及每个实际绑定的循环树保存在 runs/。未验证的提案不向模型返回真实性能。','', '## 编译与独立正确性','','|MEDIUM|未调度 Tiramisu 中位 ms|Clang 中位 ms|比较的 PolyBench 输出元素数|最大绝对误差|','|---|---:|---:|---:|---:|']
for k in ['gemm','2mm','jacobi2d','cholesky']:
 def med(m):return statistics.median(float(x['ms']) for x in pair if x['kernel']==k and x['toolchain']==m)
 v=json.loads((a/'native-current'/k/'canonical.json').read_text());assert v['status']=='VALID';s.append(f"|{k}|{med('tiramisu'):.4f}|{med('clang'):.4f}|{v['count_ref']}|{v['max_abs']:.3g}|")
s += ['','每题 11 个配对块；同一 MEDIUM 输入契约、float64、CPU 0–3、线程上限 4。Clang 14 的 -march=native 可用更宽 ISA，原生 kernel 的实际目标为 x86-64-linux-avx-large_buffers-sse41，最大 SIMD 宽度 32 B。Halide 14 的 LLVM 管线为 O3。宿主库 -O0 和生成器 -O3 各有自己的作用域。四题均保存 LLVM IR、汇编、矢量化成功/失败 remarks，启用记录前后的对象哈希相同。另用独立输入全缓冲区检查、Cholesky 残差、Jacobi 双数组边界与重复运行对照。','','## 平台与限制','','- RTX 4090；Xeon Gold 6430。每核 L1D 48 KiB、L2 2 MiB，单 socket 的共享 L3 60 MiB。容器 CPU 配额 16 核等价。','- 24/24 个开发实例均已实际编译并执行。12 个 MEDIUM 中 11 个能按容量放入 L2；12 个 LARGE 均未超过单 socket 的 L3，其中 durbin LARGE 还可放入 L2。容量不证明实际驻留。六行复杂依赖核的 tile 占用保留 FOOTPRINT_UNKNOWN；其余 18 行均注明具体阶段、tile 尺寸及 halo。','- 五个指定 perf 事件各试 3 次，全部权限拒绝。无 multiplex、重复采样数值或 <3% 开销证据。冻结 perf_counters_available=false，后续 M4 限 Tier-1 静态模式。','- 原机缺少 Tiramisu，论文线索 041afad 缺少 TiraLibCpp 的最终并行合法性接口。实际兼容组合为 Tiramisu ef8659c、TiraLib 679fd12、TiraLibCpp 822345c。两套尝试均保留源码身份与构建日志。','- 本轮使用 Qwen2.5-Coder-7B-Instruct（revision c03e6d3），本地 vLLM 0.11.2、FP16；冷启动与下载开销不计入已热身的阶段吞吐。详见 configs/model_profile.yaml。','','## 审阅入口','','- resource_plan.md 给出每请求、solver、编译、验对、日志增长、峰值内存、CPU/GPU 并发、磁盘保护线与后续预算情景。','- compiler_flags_report.md、working_set_report.csv、perf_capability_report.md、target_profile.yaml 和 execution_profile.yaml 对应三项物理体检。','- analyses/P0/p0-run-ledger.csv 与每个 runs/P0-*/confirmation/result.json 可核查逐 run 分母、交付对象及新输入的独立复测。','- BASELINE_MAPPING.md 冻结 §7.5 的 SKELETON_SINGLE_EDIT 与 M2 关闭臂截至 as_of_T 的最佳已验对实测实例。P1 全量须含 16 个 N/C 校准 run，合计 480 T，P1 总上限 5430 T。','- 研究文件在 /root/ComPilot-research/feasibility-v1.1/；编译、对象、缓存与模型在 /root/autodl-tmp/ComPilot-research/。项目 origin 指向 qingwan12138/ComPilot-research。','','**已停在 Gate A，P1 待人工批准。**']
fallback=[x['run'] for x in ledger if int(x['E'])==0]
if fallback:s.extend(['','以下 run 的 30 个新提交均未产生可独立验对并测速的变换对象，交付回退到已验证的未调度基线。'+'、'.join(fallback)+'。'])
(r/'Gate_A_审阅摘要.md').write_text('\n'.join(s)+'\n')
(r/'decisions/gate_log.jsonl').write_text(json.dumps(dict(gate='A',status='AWAITING_HUMAN_REVIEW',recommendation='PASS_WITH_LIMITATIONS',stage='P0',T=T,runs=n,timestamp=stamp,p1_started=False,modules_implemented=[]),ensure_ascii=False)+'\n')
