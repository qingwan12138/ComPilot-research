# ComPilot 微调前预实验执行协议

> **版本：v1.1｜日期：2026-11-26｜状态：PROPOSED / NOT RUN**  
> 配套文件：《ComPilot_研究可行性分析与候选模块设计_v1.1.md》  
> 执行对象：Codex / Astral 等可访问研究服务器的实验 Agent。  
> 本轮终点：完成原版复现、P1 自然现象审计、M2/M4 专项与在线竞争，并在 Gate C 后决定是否进入 P4 定向 SFT 数据审计。**本协议不自动启动模型训练。**

---

## 0. 执行入口、阶段图与总原则

v1.1 将在线研究模块收敛为 M2、M4；V-G 是所有实验组共享的公共接口。M3/M5 必须等待 P1 自然日志审计后才可能进入专项；M6 不参与本轮在线实验。

```text
P0：源码/环境复现 + TargetProfile + 编译器物理体检 + 资源计划
  ↓
Gate A：P0 完成后停机，人工审阅 resource_plan 与物理体检
  ↓ 批准
P1：原版自然搜索（Batch 1）
  ↓
Gate B：Batch 1 完成后停机，人工审阅自然现象、M3/M5 触发可能性、LARGE 权重
  ↓ 批准
P1：Batch 2 + 预登记长程搜索，完成完整自然日志
  ↓
P1 结束后离线审计 M3/M5（此之前不编写 M3/M5 实现代码）
  ↓
P2：M2 参数共搜专项 → M4 差异诊断专项
  ├─ 若 P1 后置触发：附加 M3/M5 条件专项
  ↓
P3：六臂在线竞争（M2/M4）+ 预登记长程子集
  ↓
Gate C：P3 完成后停机，人工裁决是否进入 P4/SFT
  ↓ 批准
P4：LOOPerSet 离线数据池审计 + 精准训练目标/数据方案
  ↓
本轮停止；P5 微调训练与微调后消融另行批准
```

### 0.1 三个人工闸门

| 闸门 | 停机位置 | 人工审阅内容 | 未批准时 |
|---|---|---|---|
| Gate A | P0 完成 | TargetProfile、编译旗标、工作集、perf 能力、正确性、资源计划 | 不启动 P1 |
| Gate B | P1 Batch 1 完成 | 自然失败/骨架/缓存现象、是否进入 M3/M5 后置审计、LARGE 权重、Batch 2 计划 | 暂停等待修改/批准；不写 M3/M5 代码 |
| Gate C | P3 完成 | M2/M4 是否有独立增量、是否有明确模型能力缺口、是否值得进入 P4/SFT | 不启动 P4 数据加工或训练 |

每个 Gate 完成后 Agent 必须停止，不得只输出报告后自动继续。用户明确批准后再进入下一阶段。

### 0.2 执行纪律

1. 固定原版 ComPilot 只读保留，所有改动在独立分支/目录。
2. P1 之前只允许公共 V-G、观察器、预算 wrapper、正确性验证和物理体检；不得实现 M2/M4 的搜索/诊断策略。
3. **P1 完成之前，不得编写 M3 或 M5 的实现代码。** 可以记录日志字段和离线审计所需信息，但不能提前实现前缀修复或动态路径管理。
4. P2 先做 M2，再做 M4；M4 依赖 M2 的参数收口摘要。
5. 所有候选的正确性、真实测量、编译成本和分析成本都要记录；不得用预测值冒充真实性能。
6. 小样本无收益标记 `NEED_EXPOSURE`，不直接否决长程机制；充分暴露后仍无增量，才考虑停止。
7. 不因一个种子表现好而换种子，不根据结果事后挑选工作负载、参数域、长程实例或评价阈值。

## 1. 固定基线、工作负载和版本

### 1.1 源码版本

- ComPilot 固定提交：`0344d337125541272edd068a3a05949ed0f39cd1`；
- 对应 tree：`14fc7de25df4ae728cb85db2adbc0e4ee57d7cf5`；
- TiraLib 已核查公开快照：`679fd129f093f6861d69902b3ebbc7de7af45b6`，实际兼容性由 P0 确认；
- Tiramisu 论文参考提交 `041afad` 仅作为核查线索，P0 必须冻结实际运行提交。

源码链接：[ComPilot](https://github.com/Mascinissa/ComPilot/tree/0344d337125541272edd068a3a05949ed0f39cd1)｜[TiraLib](https://github.com/Mascinissa/TiraLib/tree/679fd129f093f6861d69902b3ebbc7de7af45b6)

### 1.2 基线族

| ID | 配置 | 用途 |
|---|---|---|
| N | 固定开源原版 conversational，原始反馈/测量/停止逻辑 | 原始实现参考 |
| C | 原版官方 compact | M4 的强历史表示基线 |
| V | 统一资源 wrapper、事件日志、独立数值验证、缓存隔离 | 公共实验控制 |
| V-G | V + 受限语法/结构化 ScheduleAST/动态 loop-tree lineage 绑定 | 所有 v1.1 实验组共享的公共层 |
| V-G+Compact | V-G + 官方 compact 上下文 | P1/P3 主要共同基线 |
| R | 相同原语/约束下的非 LLM 随机/简单启发式搜索 | LLM 策略增量参考 |
| LOOPer/Pluto/Clang -O3 | 可运行时的传统/同体系参考 | 外部强基线，搜索空间差异单列 |

当前仓库默认模型配置与本轮本地 7B 不同。默认主模型拟用 Qwen2.5-Coder-7B-Instruct，3B 仅作能力/成本诊断；所有模型权重、量化、推理后端、Prompt、temperature、top_p、thinking、token 上限和实际请求都要冻结。若使用其他模型，不能称为完全原版复现。

### 1.3 P1 工作负载

保留 v1.0 的 12 个 PolyBench/C 程序，每题 MEDIUM、LARGE 两种尺寸，共24个开发实例。P0 核查 generator、dtype、输入输出、循环域、参考实现和真实可执行性；替换任务必须在看到模块结果前冻结。

| 类别 | 程序 | 主要覆盖现象 |
|---|---|---|
| 矩阵/多阶段 | gemm、2mm、3mm | 分块、交换、融合、多参数交互 |
| 访存/归约 | atax、mvt、covariance | 访存连续性、归约、多计算块 |
| Stencil | jacobi-2d、fdtd-2d、seidel-2d | 时间/空间依赖、倾斜、融合 |
| 复杂依赖 | cholesky、durbin、ludcmp | 依赖约束、结构可行性、复杂求解 |

开发种子：`{11,23,37,53,71}`。P1 Batch 1 使用 `{11,23}`，Batch 2 补 `{37,53,71}`。长程运行使用预登记种子 `{11,23,37}`，但使用独立 `run_id` 和 T=75 配置；种子标签不保证不同预算下轨迹相同，也不保证 API 真正遵循 seed。

留出程序（例如 bicg、syr2k、heat-3d、gramschmidt、trisolv、doitgen）不参与 P1/P2 参数调试、M4 阈值选择、SFT/RAG/检索。实际支持性在 P0 核查并提前冻结。

## 2. 统一预算口径

所有阶段必须记录下列计量，不允许只报“候选数”。

| 符号 | 定义 | 规则 |
|---|---|---|
| Q_init | 初始分析模型请求 | 包含重试、无效响应 |
| Q_opt | 优化逻辑请求/回复 | 另记实际 HTTP 请求 `Q_http`、重试和 Token |
| P | LLM/Planner 提案尝试 | 包含格式错误、STOP、重复、无动作 |
| T | 提交给公共调度评估入口的不同具体 Schedule 数 | invalid/illegal/crash 仍计；重复 AST 单独记录，不重复计唯一 T |
| A | 所有候选实例化/搜索尝试 | 包含预筛、重复、失败、M2 参数尝试和 M3 修复尝试 |
| S | Solver/合法性/前置分析调用 | 计次数、cache 命中和耗时 |
| B | 实际构建尝试 | 包含编译失败 |
| E | 实际性能执行候选 | 重复执行次数和原始读数另记 |
| V | 独立数值验证 | VALID / INVALID / UNKNOWN；计调用和成本 |
| H | 端到端墙钟 | 包含模型、分析、solver、编译、验对、测速、失败和复测 |

任何 M2 参数实例、M3 修复实例都计入 A；提交公共入口后按共同 T 规则计费。被先验排除而未提交的候选不计 T，但必须计 A/S/H，不能用无限免费预筛逃避预算。Perf 采集、M4 诊断、TargetProfile 提取和 M2 参数域生成均计 H。

**T=30/75 是总调度预算，不是合法程序数、模型请求数或真实执行数。** M2 生成的每个参数实例占用 T；M2 在每个 run 中的总参数实例尝试不得超过总 T 的50%。

### 2.1 主要评价指标

- `L_deliver(T,H)`：按该实验臂规则最终交付、已独立验对并复测的正确程序延迟；
- `L_seen`：已验证候选池中的最佳延迟，仅为诊断上界；
- `speedup_vs_base = L_base / L_method`，大于1表示新方法更快；
- `time_to_target`：目标由 P1 开发基线冻结；未达到按删失记录；
- 同 T、同 H、同 Q、同 B/E 的结果分别报告；
- 每个工作负载/seed 报告真实延迟、失败漏斗、模块触发次数和总成本；总体报告中位数、几何平均、胜/平/负和探索性置信区间。

不能把局部父程序加速、M2 参数池 oracle、M4 语言解释质量或 M3 合法率当作主终点。

## 3. 正确性与真实性能协议

1. 冻结 kernel 的输入输出、dtype、shape、循环域、布局、初始化/reduction、边界和完整输出契约。
2. 使用独立参考实现；double/float/integer/分解类/Stencil 按各自数学语义冻结容差或精确比较，不套用统一误差阈值。
3. 每个进入真实性能反馈和最终赢家集合的候选必须先独立数值验证。未验候选为 UNKNOWN，不能作为正确性能标签。
4. 检查 NaN/Inf、输入污染、输出覆盖、边界和并行 race/非确定性。
5. 保留原始运行读数；最终赢家、原基线赢家和强对照使用独立输入、随机交错计时。初步至少11个平衡块，差异接近噪声时延长到24/40块。
6. 所有实验组统一 CPU 亲和性、线程数、编译 flags、输入和验证；CPU 编译与测速资源隔离。GPU 仅承担 LLM 推理。
7. 保存 ScheduleAST、骨架 g、参数 θ、solver z、实际 loop tree、产物 hash、编译命令、输入契约和计时原始数据。

## 4. P0：环境复现与物理体检

### 4.1 独立目录与指纹

建议目录 `/root/ComPilot-research/feasibility-v1.1/`，实际路径由 Agent 实查。固定 reference 只读，所有观察器、V-G、M2/M4 分支独立提交。冻结：Git commit/diff、依赖、原生库 SHA256、CPU/GPU/OS、模型权重/量化、Target、编译链接参数、验证协议和线程亲和性。

不沿用此前 RC 的 CPU 核号、线程数、磁盘余量或服务器环境作为当前事实。API key 和私有 endpoint 不进入日志/仓库。

### 4.2 TargetProfile 与 ExecutionProfile

生成机器绑定配置，示例：

```yaml
target_profile:
  arch: x86_64
  cpu_model: AUTO_DETECT
  l1d_bytes_per_core: AUTO_DETECT
  l2_bytes_per_core: AUTO_DETECT
  l3_bytes: AUTO_DETECT
  cache_line_bytes: AUTO_DETECT
  l3_sharing_topology: AUTO_DETECT
  enabled_isa: AUTO_DETECT
  compiler_target: AUTO_DETECT
  simd_width_bytes_effective: AUTO_DETECT
  perf_counters_available: AUTO_DETECT

execution_profile:
  num_threads: P0_FREEZE
  cpu_affinity: P0_FREEZE
  numa_policy: P0_FREEZE
  omp_num_threads: P0_FREEZE
```

`num_threads` 是实验配置，不是 CPU 固有属性。Cache 层级和共享关系从真实机器读取。SIMD 宽度以最终编译 Target 实际启用的 ISA 为准。K3/RISC-V 另生成 profile，不将 RVV VLEN 假定为统一值。

### 4.3 P0 三项硬体检

**P0-1 编译旗标与 Clang -O3 对标**

- 追踪 Tiramisu → 生成代码/Halide → LLVM → 最终 kernel 的实际编译链；
- 保存最终 kernel 的优化等级、Target triple、CPU features、fast-math/FMA、OpenMP、向量化报告、LLVM IR/汇编；
- 将未优化 Tiramisu 与 `clang -O3 -march=native -fopenmp` 参考实现的绝对延迟同表报告；
- 确认语义、dtype、线程、输入和输出契约可比；不能严格对齐时标为参考对照；
- 不要求 Tiramisu 必须超过 Clang -O3 才能进入 P1，目的在于确认基线真实、没有关闭优化制造虚高加速比。

**P0-2 24个开发实例工作集体检**

计算完整程序 `W_program_bytes`、`W/C_L2`、`W/C_L3`，并估算 M2 候选 Tile 的 `W_tile_bytes`（数组活跃区域、元素宽度、Stencil halo）。无法静态估计的标 `FOOTPRINT_UNKNOWN`。MEDIUM 可能常驻 L2/L3 的实例标 `CACHE_RESIDENT_CANDIDATE`，不能仅凭容量比宣称实际驻留。输出 `working_set_report.csv`。

**P0-3 perf 权限与开销校验**

检测 `cycles`、`instructions`、`L1-dcache-load-misses`、`LLC-load-misses`、`branch-misses` 支持情况、multiplex、重复性和采集开销，目标 `<3%`。若事件不支持/权限不足/开销过大，冻结 `perf_counters_available=false`，M4 自动降级为 Tier-1 静态模式，不伪造 Tier-2 数据。

### 4.4 P0 最小闭环与资源计划

先用 gemm、2mm、jacobi-2d、cholesky 做功能测试，每题2次独立 run，先5–10个不同调度，再按预算延长到 T30。验证：程序注释/ID、LLM 请求、ScheduleAST、动态层级重绑定、Tiramisu legality、编译执行、独立验对、反馈和 checkpoint 均可追溯。

输出 `resource_plan.md`：真实每请求耗时、T/h、B/E/T、solver/compile/verify 时间、峰值内存、日志增长、GPU/CPU 并发、磁盘保护线、超时和重试上限。不能按原论文 8.9 分钟或旧 RC 历史吞吐直接承诺实验天数。

**Gate A：P0 完成后停机，等待人工审阅并批准。** `perf=false` 可以 `PASS_WITH_LIMITATIONS`，但必须明确后续 M4 仅静态模式；正确性、编译路径或基本环境不可用则阻断受影响任务。

## 5. P1：原版自然搜索与现象审计

### 5.1 主规模

| 批次 | 工作负载 | 种子 | 单次预算 | 计划运行数 | T 上限 |
|---|---|---|---:|---:|---:|
| Batch 1 | 12程序 × MEDIUM/LARGE | 每实例2个：11、23 | 30 | 48 | 1440 |
| Batch 2 | 12程序 × MEDIUM/LARGE | 每实例补3个：37、53、71 | 30 | 72 | 2160 |
| N/C 校准 | gemm、2mm、jacobi-2d、cholesky（每个程序各1个 P0 冻结的代表性实例） | 11、23 | 30 | N、C 各8次；合计16次 | 每臂240；合计480 |
| 长程子集 | Gate B 后按预登记规则冻结的6个实例 | 11、23、37（独立 run_id） | 75 | 18 | 1350 |
| 合计 | 24开发实例 + 4个 N/C 校准实例 | 5个常规种子 + 3个长程运行 + N/C 校准 | — | 154 | **5430** |

N/C 校准严格使用两个原版交互臂：N=`conversational`，C=官方 `compact`；每个命名程序只取一个在 P0 冻结的代表性输入实例，不额外展开 MEDIUM/LARGE 双尺寸。N、C 各执行 `4个实例 × 2个种子（11、23）× T=30 = 240 T`，两臂合计480 T。该校准独立于 V-G+Compact 主矩阵，不替代 Batch 1/Batch 2，也不与主矩阵混合计算 M3/M5 自然暴露分母。

常规主基线为 `V-G + Compact`，并保留上述 N/C 校准参考。长程子集的 T=75 使用独立 run，不将 T30 轨迹前缀冒充独立 T75。6个长程实例至少覆盖矩阵/多阶段、Stencil、复杂依赖和非 cache-resident LARGE；具体名单在 Gate B 根据工作集报告和类别覆盖冻结，不按模块成绩挑选。

### 5.2 Batch 1 与 Gate B

Batch 1 覆盖所有12个程序和两种规模，每个实例2个 seed。完成后生成：

- 各任务的真实失败漏斗和自然提案类型；
- MEDIUM/LARGE 工作集与 Cache-resident 候选统计；
- 可用参数骨架、自然多步失败、可比性能差异、跨轨迹互补的初步暴露；
- Batch 2 和长程资源计划；
- P3 八个核心实例的候选选择规则。

**Gate B：Batch 1 完成后停机。** 人工决定：是否继续 Batch 2、是否提高 LARGE/非 cache-resident 的 P3 权重、是否值得在 P1 完成后对 M3/M5 进行离线审计。此时仅作后置审计资格判断，**不得编写 M3/M5 实现代码**。

### 5.3 Batch 2 与 P1 完整结束

Gate B 批准后，补齐其余3个种子并执行预登记的6实例×3种子×T75长程子集。P1 所有 run 完成后，冻结原始日志、候选身份、失败分母、计费和独立性能验证；再运行 M3/M5 离线审计。

### 5.4 P1 自然日志审计与 M3/M5 触发

**M3 触发**：定义 `R_M3 =（恢复后独立正确、实际测速且快于原 run 最终赢家的合格失败序列数）/（审计的合格自然多步失败序列数）`。若 `R_M3 >= 5%`，且至少有3个可复核案例分布在至少3个 workload-seed 单元，启动 M3 专项。5%是专项触发线，不是统计显著性结论；合格分母少于30条时标记 `NEED_EXPOSURE`，不能判无效。

**M5 触发**：在相同总 T 下，离线审计多条自然轨迹的骨架互补性；用严格 `as-of` 历史重放一个不读取未来结果的动态预算分配策略，并与固定等额 Best-of-K 比较。只有动态策略相对固定 Best-of-K 的机会超过计时噪声，且至少在3个独立实例出现，才启动 M5 在线专项。若只有全知 hindsight union/oracle 能超过 Best-of-K、因果重放不能，则不触发。全知 oracle 只能报告上界，不能作为在线收益。

M3/M5 的离线审计在 P1 完成后进行；审计触发后，才允许在 P2 编写最小实现。

## 6. P2：M2 专项实验

### 6.1 P2-M2a：ScheduleAST/骨架抽象与重放

从 P1 自然日志提取 `g, θ0, z`。验证：结构骨架、参数槽、稳定 computation/iterator lineage、solver 输出、实际循环树和生成调度是否一致。至少抽样30个不同骨架重放；覆盖 Tile2D/3D、Unroll、Interchange、Fuse、Parallelize、Skew。若自然骨架不足，报告缺口；可用预登记原生合法模板做定向诊断，但不能混入原版自然成功率。

### 6.2 P2-M2b：先验候选地图

- 120个自然骨架，每个最多12–16个先验候选：1440–1920次；
- 另20个分层审计骨架，每个最多64候选：1280次；
- 总计约2720–3200次候选尝试。

`K=12` 为默认 Top-K；仅在预先定义的参数维度/骨架复杂度条件满足时用 K=16。θ0 必须保留并计入预算。非法、编译失败、数值失败均保留在候选漏斗中，不为凑数重复。

20个64候选审计骨架同时用于 `M2-Random` 与 `M2-Coord` 的离线 sequential-reveal 选择策略回放：候选性能标签对策略逐步隐藏，每个策略使用相同预算。回放仅用于诊断，不能替代 P3 的真实在线 M2-Random 对照。

### 6.3 先验召回率

定义：

`Recall@K_5% = Top-K 先验候选中最快的正确实例，其延迟 ≤ 完整64候选池最快正确实例的1.05倍的审计骨架比例`。

同时报告精确最优命中、平均/中位 regret、最差 regret、合法/正确分母。95% 是软目标；20个审计骨架样本不足以支持过强总体结论。未命中时定位具体先验规则并修正，不允许只报告平均值。

### 6.4 参数搜索对照

| 组 | 方法 | 用途 |
|---|---|---|
| Prior | SIMD/循环界/Cache/并行粒度先验排序 | M2 候选方法 |
| Random | 同一候选域均匀随机/无放回 | 简单强对照 |
| Coord | θ0 邻域坐标/局部搜索 | 简单强对照 |
| Full-64 | 64候选完整池 | 仅有限候选经验上界 |

所有候选的编译、独立验对、测速与失败都计费。若 P2 的64候选池由完整真实测量建立，Random/Coord 的回放不得称为独立在线性能实验。

### 6.5 P3 在线 M2 的两阶段微预算

每个骨架先执行 Stage 1：评测 LLM 原始 `θ0`，再评测先验排名第一且与 `θ0` 不同的 `θ1`，最多2次。仅当骨架仍有竞争力或参数敏感性值得继续时进入 Stage 2：T=30 最多追加2次，T=75 最多追加4次。初始门控参考 `best_latency <= 1.25 × global_best`，或 `θ0/θ1` 的性能差异达到约10%且未明显落后未优化基线；这两个数值须在 P0 根据测速噪声校准，作为软触发条件而非普遍规律。M2 的所有参数实例均计入该 run 的 T/A/B/E/V/H，且 M2 总尝试不得超过总 T 的50%。只有两次 Stage 1 探针时，handoff 必须标 `PARAMETER_POTENTIAL_UNKNOWN`，不得告诉 LLM 参数空间已收敛。

## 7. P2：M4 专项实验

### 7.1 数据与状态

从 P1 和 P2-M2 已付费日志抽取100–200个 `as-of` 决策状态，至少覆盖8个独立 workload-seed 单元。必须包括有清晰对比、噪声对比、confounded 和 UNKNOWN 状态，不能只选事后最佳样本。每个状态的模型输入只能包含当时已经发生并可见的信息。

### 7.2 四臂消融

| 组 | 反馈输入 | 控制目标 |
|---|---|---|
| V-Compact | 官方 compact 历史 | 强基线 |
| M4-PlainText-Info | compact + 同样 Tier-1/Tier-2 原始数值 + M2 handoff，普通文本 | 分离信息增量与结构表示增量 |
| M4-StaticOnly | 结构化 Tier-1 + M2 handoff | 检验无 perf 权限时的静态价值 |
| M4-Full | 结构化 Tier-1 + Tier-2 perf + M2 handoff | 完整 M4 |

perf 不可用时，M4-Full 降级并明确标记为静态；不得伪造 Tier-2。

### 7.3 执行方式

每个状态每种反馈表示先做1次配对 Planner 决策；预先抽样部分状态做3次复核。固定候选选择实验可以检查决策是否利用证据，随后必须有真实提案、Tiramisu 合法性、独立验对和测速。输出必须包含决策、证据 ID、结构骨架和剩余预算。评价真实后继质量、是否超过当时/最终正确赢家、T/H/Token，而不是解释文字是否听起来合理。

M4 packet 控制300–400 tokens；PlainText 与 Full 尽可能匹配相同信息和 Token 预算。多变量差异标 CONFOUNDED，缺字段标 UNKNOWN。M2 handoff 在 M2 关闭的臂标 `M2_DISABLED`，不伪造调参收口状态。

## 8. 条件专项：M3/M5（仅 P1 后置触发）

### 8.1 M3 专项

若 P1 后置审计触发，比较：官方 `localize_illegality=true`、简单截断/重提、上下文前缀恢复/局部修复。每个自然失败状态设相同4–8次具体尝试上限和1–3次模型回复上限；所有恢复候选重新绑定并做完整原生合法性与数值验证。报告恢复正确率、超过 run 最终赢家的比例、成本和赢家 lineage。

### 8.2 M5 专项

若 P1 后置审计触发，比较固定单路径、固定等额 Best-of-K、简单轮转/早停重启、动态预算分配。总 T=30/75/150 的资源必须相同；同时报告 LLM 请求、初始化、CPU/GPU 墙钟。不得将 K 条路径当成 K 个独立算法样本；不同 seed/run 才是统计单位。

## 9. P3：在线竞争六臂矩阵

### 9.1 冻结八个核心实例

Gate B/P1 完成后，按预登记类别规则冻结8个开发实例：优先 LARGE、非 cache-resident；覆盖矩阵/多阶段、典型 Stencil、复杂依赖和访存/归约。建议至少5个 LARGE；类别可重叠，但至少包含2个 Stencil、2个复杂依赖、2个矩阵/多阶段实例。不得根据 P2 模块成绩挑选实例。

P3 使用三个新 run seed（例如 `{83,97,109}`），与 P1 的常规 seed 区分。相同 seed 只作为配对标签，不宣称 LLM 轨迹严格确定。

### 9.2 六个实验臂

| 组 | 配置 | 目的 |
|---|---|---|
| A | V-G + Compact；M2关闭，LLM可用 `TUNE_PARAMETERS` 自主迭代调参 | 共同基线 |
| B | V-G + M2-Prior；参数调整委派给 M2-Prior，LLM仅提供可选 `θ0` | M2 增量 |
| C | V-G + M4-Full；M2关闭，LLM可用 `TUNE_PARAMETERS` 自主迭代调参 | M4 增量 |
| D | V-G + M2-Prior + M4-Full；参数调整委派给 M2-Prior，LLM仅提供可选 `θ0` | 组合与交互 |
| E | V-G + M2-Random；参数调整委派给 M2-Random，LLM仅提供可选 `θ0` | 参数先验强对照 |
| F | V-G + M4-PlainText-Info；M2关闭，LLM可用 `TUNE_PARAMETERS` 自主迭代调参 | M4 表示强对照 |

**参数调整公平性规则：** A/C/F 为 M2 关闭臂，LLM 可通过 `TUNE_PARAMETERS` 保持当前骨架不变并自主提出下一组数值参数；每个新参数实例都必须经过相同的原生合法性、编译、独立数值验收和真实测速。B/D/E 为 M2 开启臂，LLM 可在新骨架提案中提供 `θ0`，之后参数调整分别交给 M2-Prior（B/D）或 M2-Random（E）；这些臂禁止 LLM 另行发出 `TUNE_PARAMETERS` 绕过参数搜索器。关闭 M2 不等于冻结参数，避免人为削弱 A/C/F。

若 perf 不可用，C/D 使用 M4-StaticOnly，并在报告中明确降级。若 P2-M4 判定 `M4-StaticOnly` 与 `M4-Full` 持平，C/D 也允许直接采用 `M4-StaticOnly` 作为 P3 默认配置。F 必须与 C 所用 M4 配置提供同样事实字段和近似相同 Token 预算，仅改变组织表示；因此 C/D 降级为 StaticOnly 时，F 同步改为匹配 Tier-1 信息的 PlainText-StaticInfo。

### 9.3 主规模与预算

核心矩阵：

`8实例 × 3种子 × 6实验臂 × T=30 = 4320` 个不同具体 Schedule 提交预算。

M2 参数实例占总 T，并且 M2 总尝试不超过该 run T 的50%；M2-Random 与 M2-Prior 的参数域、可用动作和预算一致。M2 关闭臂的每次 `TUNE_PARAMETERS` 新参数实例同样计入 T/A/S/B/E/V/H，不得免费试参；M2 开启臂的 M2 参数实例也按同一口径计费。所有实验臂共用 V-G、验证、线程、TargetProfile、缓存隔离和计费规则。

### 9.4 T=75 长程子集

从8个核心实例中预先冻结4个代表实例（至少包含一个 LARGE 矩阵、一个 LARGE Stencil、一个复杂依赖、一个多阶段/访存实例）。T=75 长程只运行：A 基线、在 T=30 阶段达到预登记有效性条件的单模块臂（B 和/或 C），以及 D 组合臂；E（M2-Random）和 F（M4-PlainText-Info）不进入 T=75 长程。若 B、C 均达到有效性条件，则执行 A/B/C/D 共4臂；若仅一个达到，则执行 A、该有效单模块臂、D 共3臂；若两者均未达到，则仍只执行 A/D 两臂，作为基线与组合的长程核查。有效性判断必须基于 T=30 的配对结果、测量噪声范围和模块实际触发/暴露，不得由单个最好 seed 决定。

长程预算按实际入选臂数 `k∈{2,3,4}` 计算：`4实例 × 3种子 × k臂 × T=75`，即1800～3600个 Schedule 提交；加上 T=30 主矩阵4320，P3 完整计划上限为6120～7920。E/F 不因长程结果而补跑。长程结果作为独立 T=75 运行报告；不能把 T=30 run 的续跑前缀当成相同初始预算下的独立 T=75 结果。若 P0 资源计划无法支持完整长程，必须在 Gate A 前说明并由用户批准缩减；先完成 T=30 主矩阵，T=75 标记未完成而不是缩成少量 tiny smoke。

若 P2-M4 中 `M4-StaticOnly` 与 `M4-Full` 在配对决策结果/最终选择及测量噪声范围内表现持平，P3 的 C/D 允许直接以 `M4-StaticOnly` 为默认配置；此时 F 同步采用相同 Tier-1 事实字段的 PlainText-StaticInfo 对照，保持信息量公平。若差异无法判断，标记 `M4_TIER2_INCREMENTAL_VALUE_UNKNOWN`，不得将 Full 的额外复杂度当作默认必要条件。

### 9.5 P3 主比较

- B vs A：M2 是否有效；
- E vs A：随机参数搜索本身是否有效；
- B vs E：编译器先验是否优于随机参数搜索；
- C vs A：M4 是否有效；
- F vs A/C：新增信息与结构化差异表示分别有何贡献；
- D vs B/C：组合是否超过最佳单模块；
- 同 T 与同 H 分别比较，避免模块用额外时间换得表面加速。

如果 D 只超过 A，但没有超过 B 或 C，不宣称 M2/M4 具有组合协同。若某个模块没有实际触发，标 `INSUFFICIENT_EXPOSURE`，不能把整组偶然成绩归因给模块。P3 资源计划必须列出 T30 主矩阵4320，以及按 A/D 加 T30 有效单模块臂数计算的 T75 独立长程1800～3600；P3 总上限为6120～7920。P0 以真实吞吐量确认是否能承担计划规模，不能在实验中途静默缩减。

### 9.6 主要阶段预算总览

| 阶段 | 主要候选/请求规模 | 备注 |
|---|---:|---|
| P1 常规自然搜索 | 3600 T | 12程序×2尺寸×5种子×30 |
| P1 N/C 校准 | 480 T | N、C 各240 T；4实例×2种子×30；P1 合计上限5430 T（含独立长程1350 T） |
| P1 独立长程 | 1350 T | 6实例×3种子×75；与常规3600 T、N/C校准480 T合计5430 T |
| P2-M2 参数地图 | 2720–3200 A级候选尝试 | 120骨架×12–16 + 20骨架×64；M4状态请求另计 |
| P3 T30 主矩阵 | 4320 T | 8实例×3种子×6臂×30 |
| P3 T75 独立长程 | 1800–3600 T | 4实例×3种子×2–4臂（A、T30有效单模块臂、D）；P3 合计上限6120–7920 T |

上述为完整执行的计划上限，不包含 P1 后触发的 M3/M5 条件专项、M4 决策请求、重复计时块和最终独立复测；这些都必须另计。P0 必须按本地实测吞吐量给出墙钟区间。若资源不足，先在 Gate A 前提出可审查的缩减方案，不得在运行中静默改预算。

## 10. 统计、门控与调整规则

### 10.1 统计单位

独立程序 × shape × run 是主要统计单位。相同 run 内的候选、参数格点、计时块和决策状态存在相关性，不能当成独立样本。报告每个 workload/seed 的原始数据、胜平负、性能比、置信区间/噪声范围和成本。

### 10.2 Gate 状态

| 状态 | 含义 | 行动 |
|---|---|---|
| PASS | 基本工程与证据满足要求 | 进入下一阶段 |
| PASS_WITH_LIMITATIONS | 例如 perf 不可用，但静态模式可运行 | 限定结论后继续 |
| NEED_EXPOSURE / EXTEND | 机制未触发、自然分母不足、长程不足 | 按预登记方案补充，不判失败 |
| BLOCKED_TASK | 特定工作负载语义/参考不可用 | 阻断该任务，不必阻断全部 |
| BLOCKED_ENV | 关键编译/执行环境不可用 | 暂停受影响阶段 |
| ENABLE / CONDITIONAL | 在线同成本收益明确/仅特定条件有效 | 保留模块并冻结适用范围 |
| ENGINEERING_ONLY | 简单机制解释全部收益 | 仅作为公共工程设施 |
| DO_NOT_ENABLE | 充分暴露、合理修订、强对照后无增量或净负收益 | 停止投入，保存反例 |
| TRAINING_CANDIDATE | 信息有价值但小模型无法利用，且存在可靠标签 | Gate C 后进入 P4 |

### 10.3 调整原则

- M2 先验误剪：将硬过滤降级为排序/挑战集，重新做 Recall@K；不能隐藏漏掉的更优参数。
- M2 两次探针差异小但覆盖不足：标 `PARAMETER_POTENTIAL_UNKNOWN`，不要报告参数空间已收敛。
- M4 静态信息已解释全部收益：不宣称 perf 或结构化表示有额外价值。
- M4 perf 不可用：保留 M4-StaticOnly，不因此否定整个 M4。
- M3/M5 自然触发不足：记录真实分母，按条件扩展；P1 前不得写实现代码。
- 同 T 胜、同 H 负：分析诊断/编译/测速额外成本，可做一次有依据的效率修订。
- 局部候选快但未超过原最终赢家：不能算模块成功。
- 不因一两个 seed 负结果立即淘汰长程模块，也不允许无限换种子找正例。

## 11. Gate C、P4 与微调前终点

### 11.1 Gate C

P3（以及已触发的 M3/M5 条件专项）完成后必须停机。提交：六臂消融、M2/M4 独立增量、同 T/H、T75 长程、正确性与成本、模块触发证据、负面案例。由用户决定是否进入 P4。

### 11.2 P4：仅在 Gate C 批准后

- LOOPerSet 仅离线审计 500–1000 个独立程序的 schema/目标键/程序家族/调度原语兼容性；不全量解压，不进入在线检索；
- ComPilot P1 评测轨迹不能直接作为 SFT 标签；训练轨迹应来自独立训练程序；
- SFT 目标只针对 M4 诊断包驱动的跨骨架结构规划，以及 M2 开关兼容的统一输出接口；不训练模型背具体 Tile 数值；
- 训练输入只能包含决策时刻已知的信息；真实性能/合法性标签来自编译器和真实测速；
- 先提交 `TRAINING_OBJECTIVE.md`、`DATASET_AUDIT.md`、程序家族划分、标签正反例和训练资源计划，再由用户单独批准训练。

### 11.3 P5（本协议不自动执行）

若批准训练，后续采用模型×模块因子对照：原始模型/目标 SFT 模型 × 无模块/已入选模块；比较 D vs B（同微调模型下模块增量）、C vs A（无训练模块增量）、B vs A（微调增量）。保持接口兼容，不让无 M2 的基线因输出格式不兼容而被削弱。P5 另立协议，不属于本轮自动执行。

## 12. 交付目录、文件与 Agent 指令

建议目录：

```text
feasibility-v1.1/
  reference/                 # 原版只读
  observed/                  # V / V-G 公共层
  modules/m2/                # M2 实现
  modules/m4/                # M4 实现
  modules/m3/                # 仅 P1 后触发才创建
  modules/m5/                # 仅 P1 后触发才创建
  configs/                   # target/workload/seed/arm/budget
  runs/<run_id>/             # config、events、objects、checkpoint、raw timings
  analyses/P0/ P1/ P2/ P3/ P4/
  decisions/gate_log.jsonl
  resource_plan.md
  target_profile.yaml
  execution_profile.yaml
  compiler_flags_report.md
  working_set_report.csv
  perf_capability_report.md
  arm_budget.csv
  missing_evidence.md
  final_report.md
  manifest.sha256
```

### 12.1 必须交付

| 阶段 | 交付物 |
|---|---|
| P0 | BASELINE_MAPPING、源码/依赖指纹、TargetProfile、编译旗标报告、工作集报告、perf 报告、resource_plan、P0 正确性与吞吐 |
| P1 Batch 1 | 48个 run 的原始事件/对话/候选、失败漏斗、Gate B 报告和 LARGE 权重建议 |
| P1 完整 | 120个常规 run、18个长程 run、完整自然日志、M3/M5 离线触发审计 |
| P2-M2 | 骨架抽象、参数实例、先验排名、Recall@K、Random/Coord 回放、真实成本 |
| P2-M4 | 四臂决策记录、packet/token、Tier1/Tier2 来源、UNKNOWN/CONFOUNDED 统计 |
| P3 | 六臂逐 run 结果、同 T/H 对比、M2/M4 归因、T75 子集、正确性与产物身份 |
| Gate C/P4 | 模块裁决、训练目标、数据审计、后续资源计划 |

### 12.2 总执行指令

1. 完整阅读两份 v1.1 文档，先核对固定源码与真实 TiraLib/Tiramisu 依赖，不要直接修改整个框架。
2. 从 P0 开始，完成 TargetProfile、编译器物理体检和资源计划；Gate A 前停止。
3. Gate A 获批后运行 P1 Batch 1；完成后 Gate B 停机。此时不得写 M3/M5 实现代码。
4. Gate B 获批后完成 P1 Batch 2 和长程；P1 全部结束后离线审计 M3/M5，自然日志达到触发条件才创建模块实现。
5. P2 只做 M2 与 M4 核心专项；M2 先于 M4。M6 不进入在线流程。
6. P3 使用冻结的8个核心实例、3个种子、六臂 T30；按协议执行 T75 长程子集。
7. Gate C 完成后停止，等待用户决定是否进入 P4/SFT。
8. 所有失败、未完成、未知、超时、性能退化和资源消耗都要保存；不得将历史论文数字或离线 oracle 伪装成本地结果。

**本轮最终回答：M2 是否优于简单参数搜索，M4 是否提供超越 compact/普通文本的跨骨架决策价值，二者组合是否在同成本下改善正确算子交付，以及是否存在值得定向微调的明确模型能力缺口。**

---

## 附录 A：参考文献与代码

- ComPilot： [PACT 2025 DOI](https://doi.org/10.1109/PACT65351.2025.00027)；[全文](https://arxiv.org/html/2511.00592v2)；[固定源码](https://github.com/Mascinissa/ComPilot/tree/0344d337125541272edd068a3a05949ed0f39cd1)
- TiraLib： [固定核查快照](https://github.com/Mascinissa/TiraLib/tree/679fd129f093f6861d69902b3ebbc7de7af45b6)
- LOOPer： [PACT 2025 DOI](https://doi.org/10.1109/PACT65351.2025.00028)；[代码](https://github.com/Mascinissa/LOOPer)
- LOOPerSet： [数据集](https://huggingface.co/datasets/Mascinissa/LOOPerSet)；[数据论文预印本](https://arxiv.org/abs/2510.10209)
- Felix： [代码](https://github.com/uiuc-arc/felix)
- TLM： [OSDI 2024](https://www.usenix.org/conference/osdi24/presentation/zhai)
- ECCO： [ICML 2026](https://proceedings.mlr.press/v306/pan26f.html)
- PolyBench/C 4.2.1： [下载页](https://sourceforge.net/projects/polybench/files/)

## 附录 B：未验证声明

本协议编制时没有访问用户服务器执行任何 P0/P1/P2/P3 实验；TargetProfile、perf 能力、编译旗标、工作集、M2 Recall@K、M4 效果和资源耗时均未实测。所有规模、阈值和模块启用条件是拟议设计。没有实际服务器证据，不得填写 PASS、收益或模块有效结论。
