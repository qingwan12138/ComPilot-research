from pathlib import Path
import json,csv,re,hashlib,sys,statistics
P=Path(__file__).resolve().parents[1];R=P.parent
def load(f):return json.loads(f.read_text())
def rows(f):return list(csv.DictReader(f.open()))
a=load(P/'evidence/final-audit.json')
neg=rows(P/'verify/negative-controls.csv');qa=load(P/'verify/qa.json')
core=load(P/'platform/core-selection.json')
sys.path.insert(0,str(P/'planner'))
from loop import read_zframe
dsl=re.compile(r'\bcomp\d+\s*\.\s*(?:Fuse|Interchange|Parallelize|Tile2D|Tile3D|Unroll|Skew|Reverse)\s*\(',re.I)
concrete={}
for row in a:
 qs=[read_zframe(q) for q in sorted((P/'runs'/row['run']).glob('q*.json.zst'))]
 concrete[row['run']]=sum(bool(dsl.search(q['response']['choices'][0]['message']['content'])) for q in qs if q['kind']=='opt')
m=rows(P/'resources/scenario-budget.csv')
s=load(P/'evidence/service.json')
target=(P/'GateA-P0.5_复验简报.md')
lines=['# GateA-P0.5 复验简报','','**Gate A 继续停机。工程项通过，提案接口未通过正式闭环验收。** 两个 LARGE 各按 seed 11 启动一次，预算上限 10 T。模型在两个 run 中都主动给出 STOP，合计实际 13/20 T，计费候选均未通过格式解析。P1 未启动。','','## 两个预登记的 run','','|LARGE 实例|实际 T / 上限|优化回复 P|HTTP Q（含初始化）|格式 invalid|no_proposal|重复|显式 STOP|新候选验对测速 E|运行墙钟 s|终验块|','|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for v in reversed(a):
 o=v['outcomes'];lines.append(f"|{v['run'].split('-')[1]}|{v['T']}/10|{v['P']}|{v['Q']}|{v['invalid']}|{v['no_proposal']}|{o.get('duplicate',0)}|{o.get('stop',0)}|{v['E']}|{v['H_s']:.1f}|{v['confirmation']['blocks']}|")
lines+=['','44 次请求中 2 次初始化、42 次尝试提案。全部具有 request_id、finish_reason 和两侧 token 数，0 次 length、0 次重试。读取每次原始模型回复，未发现 E5-2695 v2 或将目标描述为 48 核的说法。原版 system_instructions 与 reference 保持冻结。两条轨迹使用了同一新系统提示词，输入和输出原件均已压缩归档。','',
'13/13 个计费提案为 format_invalid（100%，旧 P0 为 176/240，73.3%）。no_proposal 共 14/42 条优化回复（33.3%，旧口径 114/373，30.6%）；按全部 HTTP 的分母分别为 14/44（31.8%）和 114/381（29.9%）。13 条重复和 2 条显式 STOP 另列。两个新 run 尺寸和样本构成都与旧 P0 不同，这些是验收观察值。','',
f"两个 run 的优化回复中包含 compID.Operation( 形式的动作起始串的条数分别为 {concrete['P05-gemm-LARGE-s11']}/21（gemm）和 {concrete['P05-cholesky-LARGE-s11']}/21（cholesky）。记录中出现了 <schedule>FULL</schedule>、标签内单独的 STRUCTURAL_MUTATE、缺层号的 Parallelize(comp00)，以及未给调度的 NEW_SKELETON。两次最终回复均为 STOP。合法性判定、独立验证和性能执行均未收到新候选，因此终验保留了各自的未调度对象，不能据此报告调度加速。",'',
'新版提示写出了操作签名、硬件信息及四类决策，原版的完整 DSL 例子没有带入新版。原始回复显示模型混淆了“选决策”与“产出动作”；目前不能分离例子、状态文本、决策标签各自的贡献。若批准进一步修复，可以只改接口示范，为决策行与调度行给出一组语法完整且与评测题无关的配对例子，在冻结失败上下文中对照“形成动作、完成绑定、原生合法”的漏斗，再决定是否运行新的闭环。两条本次轨迹保留原值。','',
'[逐提案分类与原因](evidence/final-audit.json) · [逐请求 token 与完成原因](evidence/request-metrics.csv) · [gemm 原始轨迹](runs/P05-gemm-LARGE-s11/summary.json) · [cholesky 原始轨迹](runs/P05-cholesky-LARGE-s11/summary.json)','',
'## 其余四项验收','','|指标|实测|','|---|---|',
'|磁盘及 GC|开始时数据盘/系统盘分别可用 20.02/24.61 GiB。两次正式 run 各保留 1 个已验基线内容对象，共 229,368 B，最终 scratch 和临时 .cpp/.o/.so 均空。正式 run 没有编出有效的新候选。另有带标记 MEDIUM smoke 实际覆盖正常候选验对、计时、清理与保留，策略测试覆盖第 4 个对象逐出、重复与中断恢复。|',
'|硬件 prompt 与 token|使用冻结 Xeon Gold 6430、4 线程、32 B 有效 SIMD、48 KiB L1D、2 MiB L2、60 MiB L3 及实际 AVX Target。初始化预算 1024→1536，提案 512→768，每个逻辑请求遇 length 至多重试一次。两条真实轨迹 0/44 截断、0/44 旧硬件误判。|',
'|LARGE 初始化|CPU 23 上 3 组前后配对，cholesky 完整进程中位 17.093→1.168 s（−93.17%，旧 P0 独立时段 16.62 s）；ludcmp 为 19.401→4.627 s（−76.15%）。这是端到端提速。独立验证进程单对读数，cholesky 从 4.625 降至 4.487 s，ludcmp 从 14.324 降至 13.949 s。|',
'|独立验对与落核|24/24 原始实例 VALID，各两次全缓冲区检查。15/15 故障对象被拒。8 个固定输入 .bin 共 244.32 MiB 逻辑大小，审计实占 340.14 MiB，20/20 缓冲区重读逐字节一致。全机检查 128 个逻辑 CPU、64 个物理核；选 [23,85,89,94]，四个不同物理核、同一 NUMA。12 组独立复测单跑与四进程并行的跨核中位数跨度分别为 0.20%/0.76%。正式串行计时实际均为 CPU 23。|','',
'搜索阶段每臂先预热一次，再记录 3 个块并取中位，按同 run 成对基线反馈。所有实际块包含 CPU ID。LARGE gemm/Cholesky 分别进入中段/慢段终验，各执行 7/5 块。短核 11→24→40 的扩展路径和噪声判据经过策略测试。无需假定所有宿主时间段的频率均相同。','',
'[磁盘开始](platform/disk-before.txt) · [磁盘结束](evidence/disk-after.txt) · [后端与 GC 审计](evaluator/后端核验.md) · [独立验对与缓存](verify/独立验对与输入缓存.md) · [24 例验收表](verify/oracle-summary.csv) · [CPU 拓扑、落核与四个 Clang 14 对照](platform/CPU与Clang复测.md)','',
'## 资源计划与研究口径','','单机 8 个驱动、独占计时槽，低/高端假设有效执行率 50%/70%。来自 24 个原始实例的实测，不以此次 E=0 的搜索吞吐外推。数据盘列计共享固定输入、Top-3 留存和并发暂存，根盘列计原始读数与压缩记录。','',
'|范围|墙钟 h|数据盘新增峰值 GiB|系统盘新增峰值 GiB|','|---|---:|---:|---:|']
for x,y in zip(m[::2],m[1::2]):
 if x['stage'] not in ['P1 Batch 1','P1 full','P2-M2 3000 A','P3 T30','P3 total k=2','P3 total k=3','P3 total k=4']:continue
 span=lambda k:f"{float(x[k]):.2f}–{float(y[k]):.2f}"
 lines.append(f"|{x['stage']}|{span('elapsed_h')}|{span('data_peak_gib')}|{span('root_peak_gib')}|")
lines+=['','P1 全量包括 16 个 N/C 校准 run。M4 只冻结 StaticOnly，Tier-1 字段保留 LLVM vectorization remarks、YMM/XMM 指令数、寄存器溢出与栈帧大小。P3 静态筛选优先 LARGE、超 L2、高 W_program/C_L3 与复杂访存。无 perf 证据时实际 LLC miss 记 UNKNOWN。本轮未实现 M2/M4/M3/M5。','',
'[完整资源计划](resource_plan.md) · [执行配置](execution_profile.yaml) · [冻结的研究口径](config/review.yaml)','',
'## 停机与可追溯性','','原 P0 清单的 1,352 个哈希逐项通过，参考提交 0344d337125541272edd068a3a05949ed0f39cd1 工作树干净。两次正式 run 的执行入口、验证器、绑定、提示及配置与运行前的摘要相同。辅助检查脚本 check_policy.py 与 audit_verify_cache.py 的收尾修改造成全目录预检清单两项差异，这两个脚本均不在正式 run 的调用链。模型服务正常退出，端口已关闭。','',
'[GC 与历史哈希（gemm）](evidence/gemm-object-audit.json) · [GC 与历史哈希（cholesky）](evidence/cholesky-object-audit.json) · [运行前后辅助脚本差异](evidence/end-hash-differences.txt) · [服务停止记录](evidence/service.json)']
target.write_text('\n'.join(lines)+'\n')
print(concrete)
