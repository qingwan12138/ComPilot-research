# ComPilot 研究可行性分析与候选模块设计

> **版本：v1.1｜日期：2026-11-26｜状态：研究设计稿，尚未执行本轮真机实验**  
> 配套执行协议：《ComPilot_微调前预实验执行协议_v1.1.md》  
> 本版依据：v1.0 两份设计文档、2026-11-26 的 M2/M4 架构修订意见，以及对 ComPilot/TiraLib 公开源码的补充核查。  
> 本轮目标：在统一调度预算与端到端成本下，验证“LLM 结构规划 + 编译器先验参数共搜 + 跨骨架差异诊断”是否能交付比原 ComPilot 更快的正确程序；微调只在 Gate C 后、存在明确能力缺口时考虑。

---

## 0. v1.1 总体裁决

**建议正式采用“V-G 公共层 + M2 + M4”的收敛架构。** 不再把 v1.0 的六个模块同时作为在线候选。当前研究主线只保留两个相互补充的模块：

- **M2：编译器先验驱动的骨架—参数共搜。** 在 LLM 已提出的调度骨架内部，构造有限、可解释的数值参数域，并以小预算搜索参数实例；同时保留 LLM 的原始参数提议。
- **M4：编译与微架构双感知的跨骨架差异诊断。** 不重复做 M2 的同骨架参数比较，而是基于可追溯的静态编译事实、可用的硬件计数器和 M2 收口状态，帮助 LLM 判断是否应改变调度结构。

另外三项调整：

1. **V-G 降级为所有实验组共用的公共基础设施**，仅负责受限语法/结构化 ScheduleAST、计算块身份和动态循环树层级绑定，不作为独立创新模块，也不开展 v1.0 中重型依赖探测实验。
2. **M3（失败前缀修复）和 M5（多路径动态预算）延迟启用。** P1 自然搜索结束前不编写这两个模块的实现代码；P1 完成后先离线审计自然日志，只有出现预先定义的机会才启动对应专项实验。
3. **M6（历史调度检索）移出本轮在线流程。** LOOPerSet 只在 P4 做离线数据 Schema、兼容性和训练数据来源审计，不进入 P1/P2/P3 在线搜索。

| 层级 | 名称 | 职责 | v1.1 定位 |
|---|---|---|---|
| 公共层 | V-G | 语法、AST、动态循环树/lineage 绑定 | 全部实验组共享，不计为创新增益 |
| Planner | 本地 7B LLM | 高层结构规划与结构跃迁决策 | 主要决策器 |
| 核心模块 | M2 | 同骨架内数值参数域生成、微预算共搜 | 核心模块 1 |
| 核心模块 | M4 | 跨骨架静态/微架构差异诊断与 M2 交接 | 核心模块 2 |
| 条件模块 | M3 | 多步失败前缀恢复与局部修复 | P1 后置触发 |
| 条件模块 | M5 | 多条独立轨迹间的动态预算分配 | P1 后置触发 |
| 离线资源 | M6 | 历史调度数据审计/后续训练数据池 | P4 离线审计，不参与本轮在线实验 |

不预设 M2/M4 一定有效，也不要求最终凑齐“一主二辅”。若只有一个模块具有独立增益，就只保留一个；若两个模块都不能超过简单强对照，应停止当前设计而不是继续叠加复杂度。

## 1. 研究问题与目标

### 1.1 主研究问题

> 在不让 LLM 负责数值参数穷举、也不让编译器启发式取代高层结构规划的前提下，能否通过编译器先验驱动的骨架内参数共搜（M2）和可追溯的跨骨架差异诊断（M4），提高小模型在有限预算下的结构决策质量，最终交付更快的正确循环程序？

主要评价目标不是合法率或某个局部后继是否更快，而是：

1. **同调度预算下**，最终交付的正确程序是否比共同基线更快；
2. **同端到端墙钟/成本下**，是否更早达到预先冻结的性能目标，或交付更快程序；
3. M2 是否优于同预算随机/坐标参数搜索；M4 是否优于同信息量的普通文本/官方 compact；
4. M2 与 M4 是否互补，而不是重复利用同一份信息；
5. 若需要微调，模型究竟缺少哪项决策能力，训练数据是否有可靠来源。

### 1.2 不作为主目标的内容

- 单纯提高语法正确率、Parser 通过率或调度合法率；这些是公共接口质量指标。
- 仅证明某个参数、某条骨架或某个局部后继更快；必须超过同预算基线最终赢家。
- 仅减少编译次数或分析成本，但没有说明是否改变正确程序质量；成本收益可以独立成立，但须报告同质量 time-to-target。
- 把 Cache Miss、IPC 或延迟变化直接包装为确定的因果瓶颈。
- 以微调后合法率提高作为主要贡献；必须证明微调与 M2/M4 的独立增量。

## 2. 原 ComPilot 基线与已有能力边界

### 2.1 原始方法

ComPilot（Merouani、Bernou、Baghdadi，PACT 2025）使用通用 LLM 提出完整循环调度序列，Tiramisu 负责解析、依赖合法性检查、代码生成和实际执行，再将合法性/性能反馈加入后续对话。原论文强调不针对调度任务微调模型。

原论文的主要规模参考：30 个 PolyBench kernel × 5 种输入规模；主实验每实例进行 40 次独立运行；单次搜索主要报告 T=30，附录考察更长预算。T 指不同调度探索预算，不等于合法程序数、实际编译数或 HTTP 请求数。原论文 Gemini-2.0-Flash 的 RQ3 统计中，runnable 约 36.1%、invalid 约 31.4%、illegal 约 32.5%；这些是原论文特定模型/配置下的现象，不可直接当作本地 7B 的失败率。

原论文的加速包含多核并行化效果，不能与此前 RC 的单线程 CPU 结果直接比较。原文 @30 典型单次约 2.66×、Best-of-5 约 3.54×（相对未优化程序）仅作文献参考，不作为本地必须达到的门槛。

### 2.2 固定源码基线

本轮拟固定：

- ComPilot：`0344d337125541272edd068a3a05949ed0f39cd1`；
- 对应 tree：`14fc7de25df4ae728cb85db2adbc0e4ee57d7cf5`；
- TiraLib 已核查公开快照：`679fd129f093f6861d69902b3ebbc7de7af45b6`，但与当前 Tiramisu/ComPilot 的完整兼容性仍由 P0 实测确认；
- 论文 Tiramisu 参考版本 `041afad` 仅作为核查线索，实际兼容提交必须在 P0 冻结。

链接：
- [ComPilot 固定仓库](https://github.com/Mascinissa/ComPilot/tree/0344d337125541272edd068a3a05949ed0f39cd1)
- [ComPilot 主循环](https://github.com/Mascinissa/ComPilot/blob/0344d337125541272edd068a3a05949ed0f39cd1/src/compilot.py)
- [ComPilot Parser/验证/反馈](https://github.com/Mascinissa/ComPilot/blob/0344d337125541272edd068a3a05949ed0f39cd1/src/compilot_utils.py)
- [TiraLib 固定核查快照](https://github.com/Mascinissa/TiraLib/tree/679fd129f093f6861d69902b3ebbc7de7af45b6)

### 2.3 原版已有能力，不能重新包装成创新

源码核查确认，原版已经具备：

- Parser 对计算块 ID、循环层级、参数数量/类型进行检查；
- 根据当前 Schedule 构造变换并逐步更新循环树；
- 部分变换前提检查，例如完美嵌套、相邻层级、Unroll 的顺序/重复限制；
- Tiramisu 原生依赖合法性检查；
- 可选 `localize_illegality`，对组合调度中的变换单独做定位检查；
- `conversational` 与 `compact` 两种交互模式；compact 已有探索日志、去重和 Top-K 历史摘要；
- 重复调度结果缓存、checkpoint/resume、Best-of-K 独立运行；
- 合法调度的真实执行时间反馈。

因此：

- V-G 不能被表述成“首次引入语法检查/合法性验证”；
- M4 不能仅仅是“把历史记录整理成摘要”或“给 LLM 更多 perf 数字”；
- M3 不能仅仅是“让模型重试”或“开启原有非法定位”；
- M5 不能仅仅是“多跑几个独立 seed”，因为 Best-of-K 已是强对照；
- M2 不能仅仅是“把 Tile 参数从 LLM 输出中拿走”，必须证明参数共搜在同预算下优于简单参数搜索。

### 2.4 需要特别核查的编译链

当前 TiraLib `compiling_service.py` 的公开实现中，调度生成器/中间 C++ 文件的编译命令出现 `-O0`，并链接 Tiramisu、Halide、ISL 等组件；这**不能直接推断最终被计时的算子内核没有优化**。P0 必须追踪完整的 Tiramisu → 生成代码/Halide → LLVM/目标代码路径，记录最终内核实际编译旗标、Target、向量化和链接行为。

参考：[TiraLib compiling_service.py](https://github.com/Mascinissa/TiraLib/blob/679fd129f093f6861d69902b3ebbc7de7af45b6/tiralib/tiramisu/compiling_service.py)

## 3. v1.1 架构总纲与职责边界

### 3.1 系统闭环

```text
PlaintextProgram + TargetProfile + ExecutionProfile
                  ↓
V-G：受限语法 / ScheduleAST / 动态 loop-tree lineage 绑定
                  ↓
LLM Planner（本地 7B）
  输出：NEW_SKELETON / STRUCTURAL_MUTATE / TUNE_PARAMETERS / STOP
  产物：结构骨架 g + 可选初始参数 θ0；当 M2 关闭时可直接迭代提出 θ
                  ↓
原生 Parser / Tiramisu 前提与依赖合法性检查
       ├─ 失败：返回具体错误与当前状态，计入预算
       └─ 合法：按实验臂分配参数决策权
             ├─ M2 开启：M2-Prior / M2-Random 实例化与参数搜索
             └─ M2 关闭：LLM 通过 TUNE_PARAMETERS 自主迭代调参
                  ↓
每个具体参数实例：原生重放/求解 → 编译 → 独立数值验收 → 真实测速
                  ↓
M4：Tier-1 静态事实 + Tier-2 可用 perf 观测 + M2 handoff（关闭时为 M2_DISABLED）
  输出 300–400 token 内的跨骨架差异诊断包
                  ↓
LLM Planner：按实验臂决定 NEW_SKELETON / STRUCTURAL_MUTATE / TUNE_PARAMETERS / STOP
                  ↺
```

### 3.2 LLM Planner 的职责

M2 开启时，LLM 不承担数值参数搜索，也不承担数学合法性证明；M2 关闭时，LLM 可通过 `TUNE_PARAMETERS` 自主迭代数值参数。结构决策仍由 LLM 负责：

- `NEW_SKELETON`：提出一个新的结构骨架 `g`；
- `STRUCTURAL_MUTATE`：对当前骨架做结构性增删/替换，例如 Interchange、Fuse、Parallelize、Skew、是否引入/移除 Unroll，以及目标计算块/循环角色；
- `TUNE_PARAMETERS`：保持当前结构骨架 `g` 不变，仅提出数值参数 `θ` 的下一组取值；该动作只在 M2 关闭的实验臂开放，由 LLM 自主迭代调参。
- `STOP`：在当前剩余预算和证据下停止结构探索。

参数决策权按实验臂明确分配：M2 关闭时（P3 的 A/C/F），LLM 可通过 `TUNE_PARAMETERS` 保持骨架不变并自主迭代 Tile/Unroll 等数值参数；每次提出的新参数实例仍须经过 V-G、Tiramisu 原生合法性检查、编译、独立数值验收和真实测速。M2 开启时（P3 的 B/D/E），LLM 仍可在 `NEW_SKELETON` 或 `STRUCTURAL_MUTATE` 中给出可选 `θ0`，但后续参数调整统一委派给 M2：B/D 使用 `M2-Prior`，E 使用 `M2-Random`；LLM 不得再通过 `TUNE_PARAMETERS` 绕过 M2。

LLM 输出 `g`，可选输出 `θ0` 作为初始参数种子。M2 开启时，`θ0` 作为 M2 的首个评测点；M2 关闭时，LLM 可通过 `TUNE_PARAMETERS` 继续提出具体 `θ`。LLM 不负责选择 Skew 求解器内部变量 `z`，也不负责根据 IPC/Cache Miss 自行宣称根因。

**Unroll 的职责边界：** LLM 决定是否在骨架中加入 Unroll、作用在哪个计算块/循环；M2 开启时由 M2 搜索 Unroll factor，M2 关闭时由 LLM 通过 `TUNE_PARAMETERS` 自主调整 Unroll factor。Tile2D/Tile3D 的变换类型和循环层级属于 `g`，分块因子属于 `θ`。这样避免“Unroll 属于结构还是参数”的接口冲突。

`SWITCH` 在 v1.1 中是“离开当前骨架”的语义标签，不另设独立的执行动作：它可以落实为 `NEW_SKELETON` 或 `STRUCTURAL_MUTATE`。`TUNE_PARAMETERS` 不表示 SWITCH，而是在骨架不变时调整 `θ`。P4 的 SFT 标签可以使用 `SWITCH/STOP`，输出接口仍映射到相应的 V-G decision。

### 3.3 M2 的职责

M2 只负责固定 `g` 内部的数值参数实例化与预算化搜索：

- Tile2D/Tile3D 各维分块因子；
- Unroll factor；
- 其他在当前 TiraLib/Tiramisu 接口中确实可外部设置的离散数值参数。

M2 不改变骨架的计算块、循环层级或结构变换顺序。若参数实例化导致循环树/尾块/作用范围变化，必须重新绑定并标记 `REALIZATION_CHANGED`，不能把旧层级索引继续套用。

### 3.4 M4 的职责

M4 不搜索同骨架数值参数。它负责跨骨架结构变化的证据整理：

- 当前最佳正确调度与候选骨架之间有哪些结构差异；
- 这些差异对应哪些可观测静态特征变化；
- 若 perf 可用，微架构计数器发生了什么变化；
- M2 对当前骨架的参数搜索是否只是“预算耗尽”，还是已经观察到低敏感性/覆盖不足；
- 哪些解释只是假设，哪些是未知。

M4 给 LLM 提供决策证据，不直接替 LLM 选择新骨架。

## 4. 公共基础层 V-G

V-G 是公共接口层，所有 P3 实验臂共享，不单独计为创新模块。

### 4.1 结构化输出

将 LLM 的文本提案解析成统一 `ScheduleAST` / `Skeleton` 表示。建议字段：

```yaml
schedule_ast:
  decision: NEW_SKELETON  # NEW_SKELETON | STRUCTURAL_MUTATE | TUNE_PARAMETERS | STOP
  skeleton:
    - op: Interchange
      comp: comp00
      iterators: [i_role, j_role]
    - op: Tile2D
      comp: comp00
      iterators: [i_role, j_role]
      parameters: [T_i, T_j]
    - op: Unroll
      comp: comp00
      iterator: k_role
      parameter: U
  theta0:                 # optional; evaluated, not trusted as optimal
    T_i: 32
    T_j: 32
    U: 4
```

当 `decision: TUNE_PARAMETERS` 时，`skeleton_id` 指向当前骨架，`theta` 给出本次完整参数实例或明确的参数更新；不得在该动作中增删/替换结构变换。该动作仅在 M2 关闭的实验臂开放。M2 开启的实验臂若收到 `TUNE_PARAMETERS`，应作为接口/策略违规记录并要求 Planner 按委派规则重新输出，不得静默执行 LLM 参数搜索。以上是接口示例，不是 TiraLib 已有 API。实现前要确认 TiraLib 的真实动作对象与参数顺序。

### 4.2 动态循环树绑定

- 使用稳定的 computation identity 与 iterator lineage/role 作为内部引用；
- 每应用一个结构变换后，重新从当前 Schedule tree 解析可用层级；
- 外部展示给 LLM 的 `L0/L1/...` 仅是当前状态的显示编号，不作为跨变换的稳定身份；
- 如果某个变换改变树形、尾块或作用范围，重新构造后续动作绑定；
- 绑定失败时返回 `UNKNOWN/REBIND_REQUIRED`，不能误报成数学依赖非法。

### 4.3 V-G 不做什么

V-G 不构建重型依赖预测器，不用静态启发式替代 Tiramisu 原生合法性检查，不提前做昂贵的全动作枚举。只有语法/类型/当前树可确定的结构约束在提案入口处理；语义合法性最终仍交原生 Tiramisu 验证。

## 5. P0 公共 TargetProfile 与物理体检

### 5.1 TargetProfile / ExecutionProfile 分离

硬件属性与实验运行配置不能混成一个字段。建议：

```yaml
target_profile:
  arch: x86_64
  cpu_model: AUTO_DETECT
  cache_line_bytes: AUTO_DETECT
  l1d_bytes_per_core: AUTO_DETECT
  l2_bytes_per_core: AUTO_DETECT
  l3_bytes: AUTO_DETECT
  l3_sharing_topology: AUTO_DETECT
  compiler_target: AUTO_DETECT
  enabled_isa: AUTO_DETECT
  simd_width_bytes_effective: AUTO_DETECT
  perf_counters_available: AUTO_DETECT
  source: sysfs_and_compiler_probe
  confidence: VERIFIED_OR_UNKNOWN

execution_profile:
  num_threads: P0_FROZEN
  cpu_affinity: P0_FROZEN
  numa_policy: P0_FROZEN
  omp_num_threads: P0_FROZEN
```

不得直接把示例中的 32KB L1、1MB L2、AVX2 32B、4线程写成事实。SIMD 宽度必须反映最终编译 Target 实际启用的 ISA，而不是 CPU 理论支持的最大 ISA。K3/RISC-V 使用独立 TargetProfile；不得把 RVV VLEN 固定假设为 256 bit。

### 5.2 P0 三项硬体检

**A. 编译旗标与 Clang `-O3` 对标**

- 追踪 Tiramisu generator、生成代码/Halide、LLVM 后端和最终 kernel 的完整编译路径；
- 保存实际编译命令、Target triple、CPU/feature flags、优化等级、fast-math/FMA、OpenMP、向量化报告/IR/汇编；
- 将未优化 Tiramisu 基线与 `clang -O3 -march=native -fopenmp` 参考实现的绝对延迟放在同一表中；
- 确认两者计算语义、dtype、输入、输出、线程数和边界处理可比；若不能完全对齐，标记为参考而非严格同等基线；
- 目的在于排除关闭优化或错误编译路径制造的虚高加速比，不要求 Tiramisu 必须超过 Clang `-O3` 才能进入 P1。

**B. 24 个开发实例工作集体检**

对 12 个 PolyBench kernel × MEDIUM/LARGE 两种输入，计算：

- 程序完整工作集 `W_program_bytes`；
- `W_program_bytes / C_L2` 与 `W_program_bytes / C_L3`；
- 对每个候选骨架估计活跃 Tile 工作集 `W_tile_bytes`，包含访问数组、元素宽度和 Stencil halo；
- 无法静态准确估计的间接访问标记 `FOOTPRINT_UNKNOWN`，不得伪造精确值。

若 MEDIUM 的工作集高度可能常驻 L2/L3，标记 `CACHE_RESIDENT_CANDIDATE` 并注明估计依据；不能仅因 `W<C_L2` 就声称实际全部驻留。Gate B 根据该报告决定 P3 核心实例是否提高 LARGE/非 cache-resident 权重，不能在看到模块结果后挑选赢家。

**C. perf 权限、事件支持与开销校验**

尝试采集：`cycles`、`instructions`、`L1-dcache-load-misses`、`LLC-load-misses`、`branch-misses`，并检查事件是否受 CPU 支持、是否 multiplex、采集重复性和相对普通测速的开销。目标开销 `<3%`。

- 若权限不足、事件不支持或开销超过3%，将 `perf_counters_available: false` 冻结；
- M4 自动降级为 Tier-1 静态特征 + M2 handoff 的 `M4-StaticOnly`；
- perf 不可用本身不阻断 P1/P2-M2，但不允许伪造 Tier-2 值或将其作为 P0 失败后偷偷跳过说明。

### 5.3 Gate A

P0 完成后必须停机，提交并由用户人工审阅：

- `target_profile.yaml`、`execution_profile.yaml`；
- `compiler_flags_report.md`；
- `working_set_report.csv`；
- `perf_capability_report.md`；
- `resource_plan.md`（真实 CPU/GPU、墙钟、磁盘、并行度和保护线）；
- P0 正确性、编译路径和吞吐测试报告。

Gate A 未批准，不启动 P1。

## 6. M2：编译器先验驱动的骨架—参数共搜

### 6.1 骨架、数值参数与求解器变量

将 LLM 提案解析为：

- `g`：结构性变换、顺序、计算块和 iterator lineage；包含是否使用 Tile/Unroll、Tile 维度、Unroll 目标等结构选择；
- `θ`：Tile2D/3D 的具体尺寸、Unroll factor 等外部数值参数；
- `z`：Tiramisu 内部求解器变量，例如 Skew 因子、Fuse 可能隐含的 shifting 等。

最终实例为 `S = realize(g, θ, z)`。`z` 由原生 solver 计算，不作为 LLM 或 M2 任意枚举的外部自由参数，但必须记录。不同 `θ` 导致不同 `z` 时标记并单独归因。

保留 LLM 的原始参数 `θ0`，并将其作为首个实际评测点。若没有 `θ0`，按冻结的公共默认规则生成一个种子候选，并标记来源。

### 6.2 动态绑定与 REALIZATION_CHANGED

每个参数候选都从当前骨架状态重新实例化；如果参数改变尾块、循环树、计算块作用范围、可用层级或 solver 结果，记录：

- `skeleton_id`；
- `theta`；
- `z`；
- 实例化前后 loop-tree hash；
- lineage 重绑定结果；
- `REALIZATION_CHANGED` 标记。

只有结构绑定稳定、目标契约一致的候选才进入严格“同骨架参数差异”比较。结构改变的实例仍可作为有效候选，但不能混入同骨架因果对比。

### 6.3 编译器先验参数域 `Θ_prior(g)`

不使用盲目全笛卡尔积。候选由确定性规则构造和排序；**除确定性语义/接口约束外，以下硬件与性能规则默认是软优先级，不是合法性硬门控。**

1. **SIMD 对齐优先级**  
   若最终 Target 的有效 SIMD 宽度已确认，元素宽度为 `d` 字节，则 `V = simd_width_bytes_effective / d`。最内层 Tile 尺寸优先考虑 `V` 的整数倍。若访问不是连续、编译器未启用对应 ISA、或 vectorization 条件未知，则降低该先验权重，不硬剪其他尺寸。

2. **循环界整除与尾部比例**  
   对静态循环界/有效域长度 `N_i`，计算 `r(N_i,T_i)=(N_i mod T_i)/N_i`。整除候选优先；非整除但 `T_i <= N_i/4` 或 `r<=0.15` 的候选列为次优；`T_i>N_i/2` 且不可整除的候选列为高风险低优先级/挑战集，不直接宣称非法，也不从召回率审计中删除。Stencils 必须使用实际内部域（如 `N-2`）而不是外部数组尺寸。

3. **Cache 活跃工作集**  
   估算 `W_tile(T)`，包含各数组 tile 覆盖和必要 halo。先验候选优先覆盖 `0.1*C_L1d` 到 `0.75*C_L2` 的合理区间；可额外关注 `[0.25,0.75]*C_L1d` 与 `[0.25,0.75]*C_L2` 附近的候选，但这些只是探索偏好，不是普遍甜点定律。`FOOTPRINT_UNKNOWN` 时退回通用候选集，不硬剪。

4. **并行粒度与展开度**  
   若外层并行，`∏ceil(N_k/T_k) >= 2*num_threads` 可作为任务粒度优先条件，不作为硬限制；小任务仍可能因其他因素更快。Unroll 主搜索集合优先 `{2,4,8,16}`；32/64 作为少量挑战候选或仅在循环界/编译预算允许时评估，不预设它们必然寄存器溢出。

候选先验分由整除性、SIMD 适配、Tile 工作集、并行粒度和展开代价等透明特征组成。权重在 P0/P2 前冻结；若没有数据校准，先采用分层排序而非编造精确权重。先验负责排序，不替代原生 legality/compile/verify/measure。

### 6.4 两阶段微预算

对每个新骨架：

- **Stage 1：最多2次。** 第一次评测 `θ0`；第二次评测先验排名最高且与 `θ0` 有区分度的 `θ1`。
- **Stage 2：条件追加。** T=30 时最多再追加2次；T=75 时最多再追加4次。仅当骨架仍有竞争力、参数变化表现出明显敏感性，或当前观测尚不足以区分候选时触发。
- M2 参数实例化/尝试总数不得超过当前 run 的总 `T` 的50%，为 LLM 发现新结构保留预算。
- `θ0`、先验候选、非法候选、编译失败、数值失败、真实测速均按统一预算口径计费；前置分析也计入 A/S/H。
- 若只有两次尝试，M2 只能报告 `PARAMETER_POTENTIAL_UNKNOWN`，不能声称该骨架已经调参收敛。

初始竞争力门控可用 `best_latency <= 1.25 * global_best`、参数变化观察差异约10%等作为候选阈值，但必须用 P0 的测速噪声和 P2 数据校准；不得把示例阈值当作通用规律。

### 6.5 P2-M2 规模与先验召回率审计

- 主先验搜索：120 个骨架，每个最多12–16个参数候选，约1440–1920次实例化尝试；
- 先验召回审计：另选20个分层代表骨架，每个执行最多64个完整参数候选，约1280次尝试；
- 合计约2720–3200次参数候选尝试。实际候选不足64、非法或编译失败均如实保留，不为凑数重复提交。

20个审计骨架同时用于 M2-Random/M2-Coord 的离线 sequential-reveal 对照：完整64候选池先完成真实性能标签；随后将未揭示标签隐藏，模拟每种策略在相同预算下逐步选候选。该结果是候选选择策略诊断，不是独立在线成本证明；P3 仍须有真实 M2-Random 在线强对照。

召回指标：

`Recall@K_5% = 审计骨架中，先验 Top-K 最佳正确候选延迟不超过完整64候选池最佳正确延迟的1.05倍的骨架比例`。

同时报告精确最优命中率、平均/中位性能遗憾、最差骨架遗憾、无合法正确候选的骨架数。95% 是预期目标/软门控，不是20个骨架上的绝对硬门槛。若召回不足，定位具体规则并调整；不能仅报告平均值掩盖最差案例。

### 6.6 M2 对照与启用条件

- `M2-Prior`：编译器先验排序 + 微预算；
- `M2-Random`：同参数域、同预算的均匀随机/无放回；
- `M2-Coord`：以 `θ0` 为中心的无先验邻域/坐标搜索；
- 完整64候选池仅作为有限候选经验上界。

M2 只有在多个独立任务/骨架上显示真实参数潜力，且有限预算下优于简单随机/坐标对照，才进入 P3。全池穷举发现更快参数但在线小预算找不到，不足以证明 M2 在线有效。

## 7. M4：静态编译与微架构双感知的跨骨架差异诊断

### 7.1 目标与边界

M4 只回答“当前结构是否值得继续保留、是否应发生结构跃迁、下一种结构方向可能是什么”，不重复搜索同骨架 Tile/Unroll 数值。M4 的所有结论必须可追溯到实际静态分析或实测数据；不允许 LLM 或 M4 根据延迟猜测未采集的 Cache Miss、寄存器 spill 或 IPC。

将“零幻觉瓶颈归因”改为更准确的名称：**可追溯的编译与微架构证据诊断**。计数器与静态特征支持的是证据和假设，不自动构成因果证明。

### 7.2 Tier-1：静态编译事实（始终优先）

从 Tiramisu/ISL AST、循环界、访存映射和实际 schedule 提取，字段可能包括：

- `inner_contiguous_ratio`：最内层访问连续性；无法可靠解析则 UNKNOWN；
- `est_parallel_tasks`：估计并行任务数；
- `tile_to_l1_ratio`、`tile_to_l2_ratio`：Tile 工作集估计与缓存容量比；
- `remainder_risk`：尾块/余数风险；
- 已应用的 Interchange/Fuse/Parallelize/Skew/Unroll 等结构标签；
- 实际循环树与结构 hash。

建议标签：`STRIDED_INNER_ACCESS`、`PARALLEL_STARVED`、`NO_PARALLELISM`、`TILE_OVERFLOW_L2_ESTIMATE`、`REMAINDER_RISK`。名称中的 `_ESTIMATE` 必须保留估计属性。无法静态确定的字段输出 UNKNOWN，不填推测值。

### 7.3 Tier-2：轻量 perf 观测（能力门控）

仅在 P0 确认事件可用、采集开销低于3%、计数器没有严重 multiplex 后使用。字段包括：

- cycles、instructions；
- L1D load misses / references（若事件均可用）；
- LLC load misses / references（若事件均可用）；
- branch misses / branches（若事件均可用）；
- `effective_cores = CPU_time / wall_time`（明确计时口径）。

可能标签：`HIGH_LLC_MISS`、`LOW_EFFECTIVE_PARALLELISM`、`LOW_IPC_LOW_CACHE_MISS`。阈值必须按平台/工作负载校准，不设跨 CPU 通用15%或固定 IPC 阈值。`LOW_IPC_LOW_CACHE_MISS` 不等于已证明 compute-bound。

perf 不可用时，Tier-2 字段统一为 `UNAVAILABLE`，M4 使用 Tier-1 静态模式。

### 7.4 M2 handoff：防止重复参数搜索

M4 需要收到 M2 对当前骨架的真实收口摘要，例如：

```yaml
last_skeleton_handoff:
  skeleton_id: S07
  tried_count: 4
  best_latency_ms: 14.2
  parameter_coverage: 0.35
  observed_sensitivity: LOW
  status: BUDGET_EXHAUSTED_NOT_GLOBAL_OPTIMUM
  realization_changed: false
```

推荐状态：`BUDGETED_SEARCH_EXHAUSTED`、`LOW_OBSERVED_SENSITIVITY`、`PARAMETER_POTENTIAL_UNKNOWN`、`REALIZATION_CHANGED`。尝试4次不等于穷尽参数域；只有在覆盖和观测足够时才报告低观测敏感性。不得向 LLM 声称找到了全局最优参数。

### 7.5 跨骨架差异证据

每条 contrast 必须包含：相同 program/shape/dtype/input contract/target/thread/编译环境；两个 Schedule 的结构差异；各自正确性状态；配对测量摘要；Tier-1/Tier-2 实际证据；证据等级。用于比较的骨架代表实例，是各骨架完成相同 M2 预算策略后得到的最佳正确、已实测实例。

骨架编辑距离只在规范化结构骨架 `g` 上计算：先剥离数值参数 `θ` 与求解器内部变量 `z`，再按结构变换的插入、删除或替换（包含其计算块/迭代器角色目标变化）计编辑数。两个骨架各自经 M2 调参后得到的最佳 `θ` 不同是预期现象，必须单独记录为 `PARAMETER_DIFFERENCE`，**不得仅因此标记 `CONFOUNDED`**。

- 优先选择骨架编辑距离为1的可比对：标记 `SKELETON_SINGLE_EDIT`；
- 若不存在合格的1-edit 对，允许回退到编辑距离为2的可比对：标记 `MULTI_STRUCTURAL_EDIT`；
- 超过2项结构编辑，或 program/shape/dtype/input contract/target/thread/编译环境不匹配，或存在无法拆分的额外实现差异：标记 `CONFOUNDED` 或 `UNKNOWN`，不进入优先 Top-2 结构对比；
- 测量噪声过大：标记 `NOISY`；
- 若不同 `θ` 导致实际循环树/实现发生变化，另标 `REALIZATION_CHANGED` 并记录对应 `z`，不得把该变化隐去。

`SKELETON_SINGLE_EDIT` 和 `MULTI_STRUCTURAL_EDIT` 仅描述骨架编辑距离，不代表已证明某一结构变换的因果效应；参数差异、求解器结果和实现变化均须随 contrast 一并展示。M4 不允许用一个多变量差异包直接声称某个单独变换造成了加速。必要的单因素/2×2 诊断实验要另行计费。

### 7.6 诊断包与 Token 控制

每轮 M4 packet 控制在300–400 tokens，按实际 Planner tokenizer 统计；至少包括：

1. 当前全局最佳正确调度及已知证据；
2. 当前骨架的 M2 handoff；
3. 最多 Top-2 有价值的跨骨架结构对比；
4. `as_of_T`、`remaining_T` 和 UNKNOWN/CONFOUNDED 状态。

结构化包示例：

```yaml
m4_packet:
  as_of_T: 12
  remaining_T: 18
  current_best:
    schedule_id: S07
    latency_ms: 14.2
    static_facts: [STRIDED_INNER_ACCESS]
    perf_facts: [HIGH_LLC_MISS]
  m2_handoff:
    skeleton_id: S07
    tried_count: 4
    status: PARAMETER_POTENTIAL_UNKNOWN
  contrasts:
    - pair: [S03, S07]
      changed_structure: [Parallelize(L0)]
      evidence: [effective_cores: "1.0 -> 3.7"]
      status: STRUCTURE_SINGLE_CHANGE
```

以上数值为格式示意，不能用于真实报告。所有实验臂的证据来源、已知字段和 Token 预算必须匹配。

### 7.7 M4 四组专项消融

| 组 | 输入 | 科学问题 |
|---|---|---|
| V-Compact | 官方 compact 历史 | 强基线 |
| M4-PlainText-Info | compact + 同样 Tier-1/Tier-2 原始值 + M2 handoff，普通文本平铺 | 新增信息本身是否有用 |
| M4-StaticOnly | 结构化 Tier-1 + M2 handoff | 无 perf 权限时静态证据是否足够 |
| M4-Full | 结构化 Tier-1 + Tier-2 perf + M2 handoff | 完整证据包是否有额外收益 |

M4-PlainText-Info 与 M4-Full 的信息内容和 Token 上限尽可能相同，区别仅在表示方式。若 PlainText 已解释收益，则不声称结构化表示本身有独立增益。

## 8. M3/M5：P1 后置触发，不提前实现

### 8.1 M3：多步失败前缀修复

P1 全部自然搜索结束前，不编写 M3 实现代码。P1 结束后离线审计自然日志，统计多步提案中是否存在可恢复前缀/局部修复机会，以及恢复出的候选是否独立正确、实际测速并优于原 run 的最终赢家（超过测量噪声）。

建议启动触发条件：定义 `R_M3 =（恢复后独立正确、实际测速且快于原 run 最终赢家的合格失败序列数）/（审计的合格自然多步失败序列数）`。当 `R_M3 >= 5%`，且至少有3个可复核案例分布在至少3个 workload-seed 单元时，启动 M3 专项。5% 是触发专项验证的经验线，不是统计显著性门槛；若合格分母少于30条，标记 `NEED_EXPOSURE`，不能按0%否决。

若触发，再与官方 `localize_illegality=true`、简单截断/重提对照。完整组合必须重新做原生合法性检查；前缀可构造不等于最终依赖合法。

### 8.2 M5：跨轨迹动态预算

P1 全部自然搜索结束前，不编写 M5 实现代码。P1 结束后离线审计多条自然轨迹的互补性：不同轨迹是否发现不同骨架/赢家；在相同总 T 下，基于当时可见历史的因果预算分配策略是否有机会超过固定 Best-of-K。

全知 hindsight oracle 只能作为上界，不可作为在线策略。只有当基于 `as-of` 历史的重放显示动态分配在相同总 T 下相对固定等额 Best-of-K 有超过计时噪声的稳定机会，并至少在3个独立实例出现，才启动在线 M5。若只有全知 oracle 能超过 Best-of-K、因果重放不能，或普通 Best-of-K 已解释收益，则不启用复杂多路径机制。

## 9. M6：移出在线流程，仅作 P4 离线数据审计

LOOPerSet 不参与 P1/P2/P3 在线候选检索、初始种群或模型提示。P4 若 Gate C 批准数据审计，再检查：数据 schema、目标硬件/工具链键、程序家族隔离、骨架抽象兼容性和可重放性。不得把公开数据中的旧 CPU 最优参数当作当前 x86/K3 的最优参数。

LOOPerSet 数据卡显示大规模调度记录和合成程序，但记录数不等于独立程序数，也不等于多轮 Agent 决策轨迹。优先流式抽取小 split，不全量解压。链接：[LOOPerSet 数据集](https://huggingface.co/datasets/Mascinissa/LOOPerSet)，[数据论文预印本](https://arxiv.org/abs/2510.10209)。

## 10. 微调目的与 P4 目标

本轮不预先训练。只有 Gate C 批准进入 P4 后，才根据 M2/M4 结果决定是否启动 QLoRA。

若启动，训练目标严格收敛到：

1. **基于 M4 诊断包的跨骨架结构规划。** 给定已知静态/微架构差异和 M2 handoff，判断是否离开当前骨架，并输出高潜力骨架 `g`。监督决策以 `SWITCH/STOP` 为核心；`SWITCH` 具体落实为 `NEW_SKELETON` 或 `STRUCTURAL_MUTATE`。
2. **统一接口兼容。** 同一模型输出必须在 M2 开启和关闭时都能被消费：输出结构骨架、参数槽和证据 ID；`θ0` 可选。不能训练模型去记忆具体 Tile 数值，也不能让模型只有在 M2 开启时才会输出可运行结构。

编译器合法性、参数实例化和真实性能由确定性工具/搜索器处理。建议 3B 先做 QLoRA pilot，再考虑 7B；不默认全参/RL。数据来源、程序家族划分和真实标签必须在 P4 单独冻结。

## 11. 相关工作与近邻风险

| 工作 | 关联点 | 本研究必须证明的差异 |
|---|---|---|
| ComPilot, PACT 2025 | LLM 直接提出完整循环调度并利用 Tiramisu 反馈 | M2/M4 在原生反馈/compact 之上的独立增量 |
| LOOPer, PACT 2025 | Tiramisu 多面体调度与学习型优化器 | M2 不能只是重复其调度参数搜索/代价模型 |
| Felix, ASPLOS 2024 | 调度参数与约束下的优化 | 不能把联合参数搜索本身当作新颖性 |
| TLM, OSDI 2024 | 学习型 Tensor 调度决策 | 骨架规划/参数接口必须有额外贡献 |
| ECCO, ICML 2026 | 证据驱动编译优化与搜索 | M4 需要针对循环结构差异和 M2 handoff 的新证据价值 |
| HintPilot, Findings of ACL 2026 | LLM 生成编译器优化提示 | 与 Tiramisu loop schedule 的任务边界不同，不能直接等同 |

参考链接：
- [ComPilot PACT 2025](https://doi.org/10.1109/PACT65351.2025.00027)；[全文](https://arxiv.org/html/2511.00592v2)
- [LOOPer PACT 2025](https://doi.org/10.1109/PACT65351.2025.00028)；[代码](https://github.com/Mascinissa/LOOPer)
- [Felix ASPLOS 2024](https://github.com/uiuc-arc/felix)
- [TLM OSDI 2024](https://www.usenix.org/conference/osdi24/presentation/zhai)
- [ECCO ICML 2026](https://proceedings.mlr.press/v306/pan26f.html)
- [HintPilot Findings of ACL 2026](https://aclanthology.org/2026.findings-acl.1251/)
- [PolyBench/C 4.2.1](https://sourceforge.net/projects/polybench/files/)

本文件不是穷尽式查新，也不提前承诺论文等级。正式选题前还需对 M2 参数搜索、M4 结构差异诊断、性能计数器引导调度和小模型 SFT 做更系统的近邻检索。

## 12. v1.1 关键修改记录

| v1.0 | v1.1 |
|---|---|
| 六个模块并行作为候选 | 核心收敛到 M2 + M4 |
| M1 是独立条件化动作模块 | 降级为 V-G 公共语法/动态绑定层 |
| M3/M5 可在 P1 同步开发 | P1 完成前不写代码，事后审计触发 |
| M6 可参与在线检索 | 移出在线流程，仅 P4 离线数据审计 |
| M2 大规模 240×64 地图 | 120×12–16 + 20×64 召回审计 |
| M4 偏同骨架延迟比较 | 改为 Tier-1/Tier-2 + M2 handoff 的跨骨架差异诊断 |
| M4 控制不够完整 | V-Compact / PlainText-Info / StaticOnly / Full 四臂 |
| P3 模块矩阵按模块扩展 | 收敛为六臂：2×2 核心 + M2-Random + M4-PlainText-Info |
| 无人工阶段审批 | Gate A/B/C 三个人工停机闸门 |
| 微调目标较宽 | 只训练跨骨架规划与统一兼容输出，不训练 Tile 数值 |

## 13. 未验证事项

本设计编制时尚未在用户服务器运行 ComPilot/Tiramisu；未确认实际 CPU、Cache、ISA、perf 权限、最终内核编译旗标；未执行 24 个实例的工作集计算；未验证 M2 先验召回；未验证 M4 的 perf 计数器和结构差异包；未验证 LOOPerSet 在当前 TiraLib 的完整重放兼容性；未确认 K3 的完整 Tiramisu/TiraLib 后端。所有实验规模、阈值、参数域和模块启用条件均为拟议方案，P0 可依据实测环境在揭示 P1 模块结果前做有记录的修订。

**最终原则：V-G 统一公共接口；M2 搜数值参数；M4 诊断结构变化；LLM 做高层结构决策。先用原始模型证明 M2/M4 的实际价值，再由 Gate C 决定是否微调。**
