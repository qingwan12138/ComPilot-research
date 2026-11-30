# 双种子 Pilot 机制审计（P1–P3）

本报告审计提交 `212669db9137d2ad58897bbb03ac42cc53056aa1` 所归档的 18 条 MEDIUM 轨迹，C 组执行的是 M3 v1.1。A、B、C 分别代表 B′、B′+M4、B′+M4+M3。每个种子三组都在同一台 Xeon 6982P-C 上串行运行。

## 审计结论

1. **3mm/s23 的 B 组主要损失在提案格式。** 29 个优化请求中有 21 个格式错误、1 个无法提取、6 个重复，仅 p014 成功。B 的 1.273× 相对同种子 A 的 6.290× 为 0.202×。只有一个请求收到过 M4 短事实，反馈的独立效应无法从这一条轨迹估计。
2. **gemm/s23 的 C 组没有合法的 Interchange 节点。** p011 针对只暴露 L0/L1 的 comp00 提交 Interchange(L1,L2)，绑定失败。已有正确并行前缀的 n000001 在 p003、p004、p006、p007 被选中，四次都返回原调度。下文列出 29 轮、82 个前沿分数。
3. **3mm 两个冠军都由回访 root 后的一条宏边直接生成。** s11 为 p011 / n000004，s23 为 p018 / n000013。两个种子都在冠军诞生前探索过其他分支；这一证据支持“回到根继续探索”，不能把冠军解释为在早期非根节点上连续微调所得。

## 审计范围与实验限制

本批数据定位为**探索性 Pilot**。P1 核查 3mm 与 gemm 的 M4 反馈和两种子的 A/B 提案分布；P2 复算 C 组 gemm/s23 的全部选父；P3 追溯 C 组 3mm/s11、s23 的冠军。机制结论仅覆盖上述代表性案例。18 条运行提供同场成本与环境背景，fdtd-2d 的机制和其他规模、种子的表现均在本次审计范围之外。

本研究涵盖一套归档环境、三个 MEDIUM 算子、s11/s23 两个种子与 A/B/C 三臂。Stage 1 原门槛要求四个 kernel×threads 组合相对各自中位数的最大偏离均小于 2%。44 项线程放置检查通过，gemm/1T 的最大偏离为 3.61254%（全幅 6.52485%），使总门结算 HOLD。Stage 2 预登记载明 manual_authorization=true、stage1_gate_retained=true、并发 1、每 run 30 次 HTTP；完整性回执记录 Stage 1 gate 文件保持原值。小幅差异须与该实测噪声并列解释。 [门槛计算](../pilot-c9i-multiseed/stage1/check.sh) · [HOLD 与分组噪声](../pilot-c9i-multiseed/reports/stage1-gate.md) · [人工授权与运行矩阵](../pilot-c9i-multiseed/stage2/prereg.json) · [门槛文件封存回执](../pilot-c9i-multiseed/stage2/integrity.json)

归档计时虚机的 lscpu 显示 Intel(R) Xeon(R) 6982P-C（KVM，4 核、8 个逻辑 CPU）；B′ 冻结 system prompt 的 Effective target 和 cpu_model 均写 Intel(R) Xeon(R) Gold 6430。逐份核对 18 个 run 的 q001–q030，三个臂各 180 份、合计 540 份实际 system 消息的 UTF-8 SHA-256 均为 5a0a6bc731392db65c0d1e5513931fec7a5da469d35127138b02bdd5c30ccf1b。硬件描述偏差横跨所有臂；它限制了把结果解释为“准确识别实际机器后进行调度”以及外推至其他 CPU 的依据。三臂共享同一硬件描述和实际计时平台，内部对照的这两项条件一致；错误描述与各臂新增上下文的交互影响没有单独测量。 [实测机型](../pilot-c9i-multiseed/stage1/lscpu.txt) · [A 实际请求](../pilot-c9i-multiseed/runs/A/3mm-MEDIUM-s23/q002.json) · [B 实际请求](../pilot-c9i-multiseed/runs/B/3mm-MEDIUM-s23/q002.json) · [C 实际请求](../pilot-c9i-multiseed/runs/C/3mm-MEDIUM-s23/q002.json) · [18 组请求回执](../pilot-c9i-multiseed/stage2/request-validation.json)

### q020 的硬件描述与 p018 的执行契约

C 组 `3mm/s23` 的 q020 对应逻辑提案 p018（n000013）。下表将同一提案的系统消息、虚拟机拓扑、测量键和逐块计时对齐。该 `MeasurementCacheKey` 摘要为 `e488e84cbf8de8c5720c0abbc84fa1bf943595f7d49e087254f11e4b4c733e5a`。[q020 原始系统消息](../pilot-c9i-multiseed/runs/C/3mm-MEDIUM-s23/q020.json) · [p018 回执](../pilot-c9i-multiseed/runs/C/3mm-MEDIUM-s23/p018/attempt.json) · [p018 测量键](../pilot-c9i-multiseed/runs/C/3mm-MEDIUM-s23/p018/measurement-contract.json)

| 项目 | 冻结 B′ 告知模型的值 | 实际记录与解释 |
|---|---|---|
| CPU affinity | 四线程 `[23, 85, 89, 94]`，单线程 CPU 23 | 虚拟机逻辑 CPU 仅有 0–7。测量键记录 `threads=4`、`cpu_affinity=[4, 2, 6, 0]`。排除预热后，p018 三个搜索块的候选均以 4 线程落在这四核；同块未调度基线实际只用 CPU 4。 |
| L1d / L2 | 每核 48 KiB / 2 MiB | `lscpu` 显示 L1d 为 192 KiB / 4 实例，L2 为 8 MiB / 4 实例。按实例折算分别为 48 KiB、2 MiB，与提示对应。 |
| 共享 L3 | 60 MiB | 虚拟机可见 504 MiB / 1 实例。该值描述访客机可见拓扑；本实验未测量虚拟机可独占的 L3 容量。 |
| SIMD 与编译目标 | 32 B；`x86-64-linux-avx-large_buffers-sse41` | 虚拟 CPU 标志含 `avx512f` 等 AVX-512 能力。实际冻结的 Halide 编译目标启用 AVX / SSE4.1，有效向量宽度上限为 32 B。p018 测量键中的 `compile_options` 引用了该编译追踪报告的 SHA-256；该候选的静态指令计数为 YMM 4,231、ZMM 0。 |

绑核与访客缓存规格取自[虚拟机拓扑](../pilot-c9i-multiseed/stage1/lscpu.txt)和[搜索期原始块](../pilot-c9i-multiseed/runs/C/3mm-MEDIUM-s23/p018/times.jsonl)。目标字符串由冻结链路的 `Halide Module::compile` 追踪取得，候选的机器码另有[编译旗标证据](https://github.com/qingwan12138/ComPilot-research/blob/1a855e076421c110dade3d4ba833c27b66f95efd/compiler_flags_report.md)和[p018 静态记录](../pilot-c9i-multiseed/runs/C/3mm-MEDIUM-s23/p018/static.json)可供核对。

## 测量口径与 3mm 终验

未调度程序在四线程配置下统一记为 **Unscheduled under 4T profile (actual 1T)**。从每条 run 的 `three-tier/times.jsonl` 按块匹配、排除预热，核对全部 18 条轨迹的实际线程和已发布的中位数。下表的端到端加速是各块“单线程未调度耗时 / 赢家耗时”之中位数。“相对 B′”再除以本算子同种子 A 组的端到端加速。

| 算子 / 种子 | 组 | Unscheduled 1T (ms) | Unscheduled under 4T profile (actual 1T) (ms) | 赢家 ms / 实际线程 | 端到端 | 相对 B′ |
| --- | --- | --- | --- | --- | --- | --- |
| 3mm / 11 | A | 9.852886 | 9.860039 | 2.424002 / 4T | 4.0638× | 1.0000× |
| 3mm / 11 | B | 9.983063 | 9.989977 | 2.733946 / 4T | 3.6533× | 0.8990× |
| 3mm / 11 | C | 10.020018 | 10.026932 | 2.007008 / 4T | 4.9975× | 1.2298× |
| 3mm / 23 | A | 9.523869 | 9.491920 | 1.507044 / 4T | 6.2899× | 1.0000× |
| 3mm / 23 | B | 9.716988 | 9.715080 | 7.647991 / 4T | 1.2727× | 0.2023× |
| 3mm / 23 | C | 9.331942 | 9.330034 | 1.142979 / 4T | 8.1659× | 1.2983× |

### 同口径成本

T 为实际计费 HTTP 次数（含初始化及重试）；S/B/V/E 为搜索期物理原生检查、编译、独立验对、新配对测速批次；H 为外层串行调度器观测到的整条 run 墙钟秒数，含设置与终验。Token 取每个 HTTP 的实际 usage。每组汇总包含三个算子、两个种子各六条 run。

| 算子 / 种子 | 组 | T | S | B | V | E | H (s) | 输入 Token | 输出 Token |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3mm / 11 | A | 30 | 91 | 12 | 12 | 12 | 207.453 | 149731 | 6202 |
| 3mm / 11 | B | 30 | 166 | 12 | 12 | 12 | 194.138 | 157783 | 4744 |
| 3mm / 11 | C | 30 | 100 | 15 | 10 | 10 | 158.128 | 138302 | 3694 |
| 3mm / 23 | A | 30 | 208 | 15 | 15 | 15 | 472.052 | 160801 | 6311 |
| 3mm / 23 | B | 30 | 3 | 1 | 1 | 1 | 102.365 | 139131 | 4674 |
| 3mm / 23 | C | 30 | 143 | 18 | 15 | 15 | 199.246 | 128591 | 4606 |
| fdtd-2d / 11 | A | 30 | 74 | 12 | 12 | 12 | 97.673 | 117971 | 2271 |
| fdtd-2d / 11 | B | 30 | 90 | 13 | 13 | 13 | 110.135 | 122395 | 2630 |
| fdtd-2d / 11 | C | 30 | 43 | 7 | 5 | 5 | 111.284 | 128653 | 4308 |
| fdtd-2d / 23 | A | 30 | 28 | 0 | 0 | 0 | 92.384 | 128978 | 4072 |
| fdtd-2d / 23 | B | 30 | 46 | 0 | 0 | 0 | 101.399 | 129995 | 4349 |
| fdtd-2d / 23 | C | 30 | 40 | 0 | 0 | 0 | 96.012 | 122786 | 4082 |
| gemm / 11 | A | 30 | 30 | 6 | 6 | 6 | 85.027 | 115550 | 3328 |
| gemm / 11 | B | 30 | 44 | 3 | 3 | 3 | 118.227 | 114847 | 5241 |
| gemm / 11 | C | 30 | 49 | 9 | 5 | 5 | 92.379 | 109795 | 3606 |
| gemm / 23 | A | 30 | 81 | 15 | 15 | 15 | 125.362 | 113056 | 4252 |
| gemm / 23 | B | 30 | 40 | 3 | 3 | 3 | 94.027 | 108781 | 4146 |
| gemm / 23 | C | 30 | 68 | 15 | 8 | 8 | 87.475 | 104642 | 2884 |
| 全部两种子合计 | A | 180 | 512 | 60 | 60 | 60 | 1079.951 | 786087 | 26436 |
| 全部两种子合计 | B | 180 | 389 | 32 | 32 | 32 | 720.291 | 772932 | 25784 |
| 全部两种子合计 | C | 180 | 443 | 64 | 43 | 43 | 744.523 | 732769 | 23180 |

报告内 p 表示一次逻辑优化提案，q 表示实际 HTTP；具体反馈与赢家树路径见后续三节。路径均相对 AutoDL 沙盒内的 pilot-c9i-multiseed/。

## P1　M4 实际投递、后续提案和合法率

以下只读原 AutoDL 的 pilot-c9i-multiseed/runs/{组}/{算子}-MEDIUM-s{种子}/。qNNN.json 为实际 HTTP 请求与回复。qNNN.intent.json 和事件触发次数均不能证明事实已投递。pNNN/planner.json 或 attempt.json 提供逻辑步结算；按 logical_id 将重试的每次物理请求归还同一个 p。

### 两个逐请求反例：模型如何使用或误述 M4

**gemm/s23，C，q012 → p011。** 物理请求的 logical_id 为 `gemm/opt/11`。冻结调度指令位于 `system`，活动父、排行榜、M4 栏和近期尝试都在同一条 `user` 消息；归档回复角色为 `assistant`。选父为 root，活动调度为 []。以下摘录保留消息内原始字段与动作顺序。 [物理请求及回复](../pilot-c9i-multiseed/runs/C/gemm-MEDIUM-s23/q012.json) · [逻辑结算](../pilot-c9i-multiseed/runs/C/gemm-MEDIUM-s23/p011/attempt.json)

请求中从排行榜至事实栏结束的逐字摘录：

```text
Global Top-2 skeletons
{"id":"n000001","reward":0.3561619068783162,"skeleton":"a2dce0e905d07c354df16daa7db652dc1b2cee23f75a120397803ef8f2560cee"}
["n000001",["comp00.Parallelize(L0)"]]
Scoped failed prefixes

Latest M4 evidence
Compiler observation:
comp00/C_init could not bind L2.
Visible levels: L0, L1.
Recent attempts at this parent
```

当次 assistant 完整回复：

```text
Reasoning: Based on the failure in binding `comp00/C_init` to `L2`, it seems that flattening the iteration space might be more effective than trying to tile or skew deeper levels directly. Let's start with parallelizing the outer loop `L0` and then interchange `L1` and `L2` within the inner traversal.

<schedule>comp00.Parallelize(L0) + comp00.Interchange(L1,L2)</schedule>
```

p008 在根节点的 Tile2D 尝试生成了 comp00/C_init 无法绑定 L2 的事实。当前排行榜只有 p001 创建的 n000001，调度为 comp00.Parallelize(L0)。模型在理由中准确复述绑定失败，却在第二个动作再次使用 comp00 的 L2。p011 在该动作结算 BIND_FAILED，记录了 M4_DELIVERY_RECEIPT，m4_evidence_delivered=true，B/V/E 均为 0。此例直接反驳“提及事实即纠正后续动作”。 [p008 前端事件](../pilot-c9i-multiseed/runs/C/gemm-MEDIUM-s23/p008/attempt.json) · [p001 节点来源](../pilot-c9i-multiseed/runs/C/gemm-MEDIUM-s23/p001/attempt.json)

**3mm/s23，C，q020 → p018。** 物理请求的 logical_id 为 `3mm/opt/18`。冻结调度指令位于 `system`，活动父、排行榜、M4 栏和近期尝试都在同一条 `user` 消息；归档回复角色为 `assistant`。选父为 root，活动调度为 []。以下摘录保留消息内原始字段与动作顺序。 [物理请求及回复](../pilot-c9i-multiseed/runs/C/3mm-MEDIUM-s23/q020.json) · [逻辑结算](../pilot-c9i-multiseed/runs/C/3mm-MEDIUM-s23/p018/attempt.json)

请求中从排行榜至事实栏结束的逐字摘录：

```text
Global Top-2 skeletons
{"id":"n000003","reward":1.4413677680507935,"skeleton":"3b434678bfd233d0fc27c03326e081b650c78883162c8bc2a008f95521a6a394"}
{"id":"n000006","reward":1.4009273717723092,"skeleton":"f09e78dc193dbccfe1ed8b889659d39e7305c486d54ea98e7c26dd875c0a3b00"}
["n000003",["comp00.Parallelize(L0)","comp02.Parallelize(L0)","comp04.Parallelize(L0)","comp01.Tile2D(L1,L2,4,8)","comp03.Tile2D(L1,L2,4,8)","comp05.Tile2D(L1,L2,4,8)"]]
["n000006",["comp00.Parallelize(L0)","comp02.Parallelize(L0)","comp04.Parallelize(L0)","comp01.Tile2D(L1,L2,8,16)","comp03.Tile2D(L1,L2,8,16)","comp05.Tile2D(L1,L2,8,16)","comp01.Reverse(L1)","comp03.Reverse(L1)","comp05.Reverse(L1)"]]
Scoped failed prefixes

Latest M4 evidence

Recent attempts at this parent
```

当次 assistant 完整回复：

```text
Reasoning: Let’s analyze the current progress and make informed adjustments based on the provided information. The previous proposals focused on parallelizing the outer loops and tilting the inner loops. Given the latest evidence from M4, it seems we need further refinement, possibly involving more aggressive tiling and potentially reversing the inner iterations again.

Let’s propose a new sequence focusing on more aggressive tiling and considering the latest validation results.

### Proposed Schedule
Reasoning: Introduce more aggressive tiling and re-reverse some inner iterations to see if it improves performance according to M4 metrics.

<schedule>comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L1,L2,16,32)+comp03.Tile2D(L1,L2,16,32)+comp05.Tile2D(L1,L2,16,32)+comp01.Reverse(L1)+comp03.Reverse(L1)+comp05.Reverse(L1)</schedule>

---

Return the next full schedule, or STOP.

---
```

本次 Latest M4 evidence 为空，m4_evidence_delivered=false。回复两次将调整联系到 M4。请求中实际可见的 n000003 来自 p004（三阶段并行 + 三处 4×8 分块）；n000006 来自 p008（三阶段并行 + 三处 8×16 分块 + 三处 Reverse）。新提案保留 n000006 的操作和顺序，将三个分块改为 16×32。近期尝试 a000015 也展示了 16×32。文本相似能指认这些上下文来源，无法确定模型内在决策依据。p018 新增一次 B、V、E，结算 CONFIRMED，生成 n000013，随后成为本 run 终验赢家；该步编译后生成的 M4_EVENT 发生在回复之后。 [p004 节点来源](../pilot-c9i-multiseed/runs/C/3mm-MEDIUM-s23/p004/attempt.json) · [p008 节点来源](../pilot-c9i-multiseed/runs/C/3mm-MEDIUM-s23/p008/attempt.json) · [p015 近期尝试](../pilot-c9i-multiseed/runs/C/3mm-MEDIUM-s23/p015/attempt.json) · [赢家终验](../pilot-c9i-multiseed/runs/C/3mm-MEDIUM-s23/confirmation/result.json)

**反例的适用边界。** 两例均取自 C 组（M3+M4），分别证明组合架构中存在已投递信息未被正确利用、空反馈被模型归因为 M4 的风险；单靠这两例无法认定 M4 是 B 组退化的唯一原因。

### A/B 两种子、两算子的失败分母

| 算子/种子/组 | 优化 HTTP / 逻辑步 P | rebind_required | format_invalid | no_proposal | 原生 illegal | duplicate | stop | 其他 | 归档合法数/优化 HTTP | 新 E |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3mm/s11/A | 29 / 27 | 3 | 2 | 4 | 0 | 5 | 1 | — | 12/29 | 12 |
| 3mm/s11/B | 29 / 29 | 9 | 2 | 1 | 0 | 4 | 1 | — | 12/29 | 12 |
| 3mm/s23/A | 29 / 29 | 4 | 6 | 0 | 2 | 2 | 0 | — | 15/29 | 15 |
| 3mm/s23/B | 29 / 29 | 0 | 21 | 1 | 0 | 6 | 0 | — | 1/29 | 1 |
| gemm/s11/A | 29 / 29 | 3 | 10 | 1 | 1 | 8 | 0 | — | 6/29 | 6 |
| gemm/s11/B | 29 / 29 | 20 | 1 | 1 | 1 | 1 | 2 | — | 3/29 | 3 |
| gemm/s23/A | 29 / 29 | 4 | 2 | 3 | 0 | 5 | 0 | — | 16/29 | 15 |
| gemm/s23/B | 29 / 29 | 20 | 1 | 0 | 0 | 5 | 0 | — | 3/29 | 3 |

归档合法率分母用优化 HTTP，逻辑失败类别求和用 P；两者在重试时不同。合法提案与新 E 也可能不同。format_invalid 是形式或操作签名失败；no_proposal 含标签/围栏等无法提取提案的回复；原生 illegal 单列。A/3mm/s11 的 q007–q008 属 p006，q011–q012 属 p009，因此 29 次优化 HTTP 对应 27 个逻辑步。

### 3mm 的全部赢家及 s23/B 崩落

| 种子/组 | 步 | 完整 DSL（沿原顺序） | 原生动作序列 | 三档 1T/冠军 ms | 优化比 1T（块比值中位数） | 相对同种子 A |
| --- | --- | --- | --- | --- | --- | --- |
| s11/A | p010 | comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L0,L1,8,16)+comp03.Tile2D(L0,L1,8,16)+comp05.Tile2D(L0,L1,8,16)+comp01.Unroll(L-1,2)+comp03.Unroll(L-1,2)+comp05.Unroll(L-1,2) | P(L0,comps=['AB_init', 'AB'])&#124;P(L0,comps=['CD_init', 'CD'])&#124;P(L0,comps=['E_init', 'E'])&#124;T2(L0,L1,8,16,comps=['AB_init', 'AB'])&#124;T2(L0,L1,8,16,comps=['CD_init', 'CD'])&#124;T2(L0,L1,8,16,comps=['E_init', 'E'])&#124;U(L4,2,comps=['AB'])&#124;U(L4,2,comps=['CD'])&#124;U(L4,2,comps=['E']) | 9.852886 / 2.424002 | 4.063758 | 1.000000 |
| s11/B | p007 | comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L0,L1,360,190)+comp03.Tile2D(L0,L1,380,210)+comp05.Tile2D(L0,L1,360,210) | P(L0,comps=['AB_init', 'AB'])&#124;P(L0,comps=['CD_init', 'CD'])&#124;P(L0,comps=['E_init', 'E'])&#124;T2(L0,L1,360,190,comps=['AB_init', 'AB'])&#124;T2(L0,L1,380,210,comps=['CD_init', 'CD'])&#124;T2(L0,L1,360,210,comps=['E_init', 'E']) | 9.983063 / 2.733946 | 3.653275 | 0.898989 |
| s11/C | p011 | comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L1,L2,16,32)+comp03.Tile2D(L1,L2,16,32)+comp05.Tile2D(L1,L2,16,32) | P(L0,comps=['AB_init', 'AB'])&#124;P(L0,comps=['CD_init', 'CD'])&#124;P(L0,comps=['E_init', 'E'])&#124;T2(L1,L2,16,32,comps=['AB_init', 'AB'])&#124;T2(L1,L2,16,32,comps=['CD_init', 'CD'])&#124;T2(L1,L2,16,32,comps=['E_init', 'E']) | 10.020018 / 2.007008 | 4.997504 | 1.229774 |
| s23/A | p013 | comp01.Tile2D(L1,L2,10,10)+comp03.Tile2D(L1,L2,10,10)+comp05.Tile2D(L1,L2,10,10)+comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0) | T2(L1,L2,10,10,comps=['AB_init', 'AB'])&#124;T2(L1,L2,10,10,comps=['CD_init', 'CD'])&#124;T2(L1,L2,10,10,comps=['E_init', 'E'])&#124;P(L0,comps=['AB_init', 'AB'])&#124;P(L0,comps=['CD_init', 'CD'])&#124;P(L0,comps=['E_init', 'E']) | 9.523869 / 1.507044 | 6.289853 | 1.000000 |
| s23/B | p014 | comp00.Parallelize(L0) | P(L0,comps=['AB_init', 'AB']) | 9.716988 / 7.647991 | 1.272676 | 0.202338 |
| s23/C | p018 | comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L1,L2,16,32)+comp03.Tile2D(L1,L2,16,32)+comp05.Tile2D(L1,L2,16,32)+comp01.Reverse(L1)+comp03.Reverse(L1)+comp05.Reverse(L1) | P(L0,comps=['AB_init', 'AB'])&#124;P(L0,comps=['CD_init', 'CD'])&#124;P(L0,comps=['E_init', 'E'])&#124;T2(L1,L2,16,32,comps=['AB_init', 'AB'])&#124;T2(L1,L2,16,32,comps=['CD_init', 'CD'])&#124;T2(L1,L2,16,32,comps=['E_init', 'E'])&#124;R(L1,comps=['AB_init', 'AB'])&#124;R(L1,comps=['CD_init', 'CD'])&#124;R(L1,comps=['E_init', 'E']) | 9.331942 / 1.142979 | 8.165866 | 1.298260 |

s23/B 的 30 次 HTTP 包括初始化 1 次、优化 29 次，0 次重试。归档 native_legal_proposals/native_legal_denominator 为 1/29（3.45%）。唯一执行的是 p014，仅并行 AB 阶段。其余 28 步含 21 次 format_invalid、1 次 no_proposal 和 6 次重复候选；rebind 和原生 illegal 均为零。0.2023 是组内优化相对未调度 1T 的配对加速再除以 A 的同口径加速。

- p001，format_invalid。原记录首行：action 2 is incomplete or has unexpected text: comp01.Tile3D(L0,L1,L2,4,8,16); comp02.Parallelize(L0)

- p002，format_invalid。原记录首行：action 1 is incomplete or has unexpected text: comp00.Parallelize(L0); comp01.Parallelize(L0); comp02.Parallelize(L0); comp03.Parallelize(L0); comp

- p003，no_proposal。原记录首行：ambiguous or incomplete code fences

- p014，ran。原记录首行：Verified, median 7.87997 ms (paired 1.264x).

### 3mm 真实短文本 → 当次回复 → 逻辑结算

C 的 Latest M4 evidence 段既可能含 Compiler observation，也可能仅含 M3 的 DUPLICATE_ARTIFACT；二者分开计数。完整正常 schedule 保留在表内。解析异常、无完整标签、截断或 STOP 的原回复列在表后，保留全部换行。只有原请求 user 内容非空才列入投递表。

#### 3mm/s11/B

生成事件 {'非空 suffix': 18}。29 次优化 HTTP 中有 17 个非空事实段，含编译观察 17 个、仅树的重复 ELF 通知 0 个。

| 物理 q → 逻辑 p | 实际事实短文本 | 当次完整 schedule 或异常索引 | HTTP 终止 / 逻辑最终结算 |
| --- | --- | --- | --- |
| q003 → p002 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +80, memory ops +9.<br>Parallel region generated. | comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L0,L1,180,95)+comp03.Tile2D(L0,L1,190,105)+comp05.Tile2D(L0,L1,180,105)+comp01.Unroll(L2,2)+comp03.Unroll(L2,2)+comp05.Unroll(L2,2) | stop / rebind_required |
| q004 → p003 | Compiler observation:<br>comp01/AB could not bind L2. | comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L0,L1,180,95)+comp03.Tile2D(L0,L1,190,105)+comp05.Tile2D(L0,L1,180,105)+comp01.Unroll(L2,3)+comp03.Unroll(L2,3)+comp05.Unroll(L2,3) | stop / rebind_required |
| q005 → p004 | Compiler observation:<br>comp01/AB could not bind L2. | comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L0,L1,10,10)+comp03.Tile2D(L0,L1,10,10)+comp05.Tile2D(L0,L1,10,10) | stop / ran |
| q006 → p005 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +80, memory ops +153.<br>Parallel region generated. | comp01.Tile2D(L0,L1,10,10)+comp03.Tile2D(L0,L1,10,10)+comp05.Tile2D(L0,L1,10,10)+comp01.Unroll(L2,3)+comp03.Unroll(L2,3)+comp05.Unroll(L2,3) | stop / rebind_required |
| q009 → p008 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +80, memory ops +9.<br>Parallel region generated. | comp00.Tile2D(L0,L1,180,95)+comp02.Tile2D(L0,L1,190,105)+comp04.Tile2D(L0,L1,180,105)+comp01.Tile2D(L0,L1,180,95)+comp03.Tile2D(L0,L1,190,105)+comp05.Tile2D(L0,L1,180,105) | stop / rebind_required |
| q010 → p009 | Compiler observation:<br>comp01/AB could not bind L0. | 见下方 q010 原回复 | stop / no_proposal |
| q012 → p011 | Compiler observation:<br>comp01/AB could not bind L0. | STOP | stop / stop |
| q014 → p013 | Compiler observation:<br>Static SIMD delta: XMM +9, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +0, memory ops +1.<br>Kernel code differs from baseline. | comp00.Tile2D(L0,L1,90,38)+comp01.Tile2D(L0,L1,380,700)+comp02.Tile2D(L0,L1,95,105)+comp03.Tile2D(L0,L1,220,105)+comp04.Tile2D(L0,L1,90,105)+comp05.Tile2D(L0,L1,180,105) | stop / ran |
| q015 → p014 | Compiler observation:<br>Static SIMD delta: XMM +6, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +64, memory ops +15.<br>Kernel code differs from baseline. | comp01.Unroll(L2,6)+comp03.Unroll(L2,6)+comp05.Unroll(L2,6) | stop / rebind_required |
| q017 → p016 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +80, memory ops +9.<br>Parallel region generated. | comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L0,L1,90,190)+comp03.Tile2D(L0,L1,190,210)+comp05.Tile2D(L0,L1,90,210) | stop / ran |
| q018 → p017 | Compiler observation:<br>Same as prior; Δ vs base. Parallel.<br>XMM -3, YMM +0, ZMM +0.<br>frame B +80, stack ops +9. | comp01.Tile2D(L1,L3,190,200)+comp03.Tile2D(L1,L3,210,220)+comp05.Tile2D(L1,L3,210,220) | stop / rebind_required |
| q019 → p018 | Compiler observation:<br>comp01/AB could not bind L3.<br>Visible levels: L0, L1, L2. | comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L0,L1,90,190)+comp03.Tile2D(L0,L1,190,210)+comp05.Tile2D(L0,L1,90,210) | stop / duplicate |
| q022 → p021 | Compiler observation:<br>Static SIMD delta: XMM +27, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +0, memory ops +0.<br>Kernel code differs from baseline. | comp01.Tile2D(L0,L1,180,95)+comp03.Tile2D(L0,L1,190,105)+comp05.Tile2D(L0,L1,180,105)+comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0) | stop / ran |
| q023 → p022 | Compiler observation:<br>Same as prior; Δ vs base. Parallel.<br>XMM -3, YMM +0, ZMM +0.<br>frame B +80, stack ops +9. | comp01.Tile2D(L0,L1,170,95)+comp03.Tile2D(L0,L1,190,95)+comp05.Tile2D(L0,L1,180,105)+comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0) | stop / ran |
| q024 → p023 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +80, memory ops +11.<br>Parallel region generated. | 见下方 q024 原回复 | stop / format_invalid |
| q028 → p027 | Compiler observation:<br>Static SIMD delta: XMM -1, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +32, memory ops +5.<br>Parallel region generated. | comp00.Interchange(L0,L1)+comp02.Interchange(L0,L1)+comp04.Interchange(L0,L1)+comp01.Tile2D(L0,L1,180,95)+comp03.Tile2D(L0,L1,190,105)+comp05.Tile2D(L0,L1,180,105) | stop / duplicate |
| q030 → p029 | Compiler observation:<br>comp00/AB_init could not bind L1. | comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L0,L1,90,95)+comp03.Tile2D(L0,L1,95,210)+comp05.Tile2D(L0,L1,90,210) | stop / ran |

<details><summary>q010 / p009 的逐字原回复</summary>

<pre>Reasoning: The compiler observed that comp01/AB could not bind L0, indicating a mismatch between the expected and resolved loop levels. To resolve this, we need to ensure that the inner levels are correctly handled.

Let&#x27;s try adjusting the tile sizes and ensuring proper binding of the inner levels.

```cpp
&lt;schedule&gt;comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L0,L1,180,95)+comp03.Tile2D(L0,L1,190,105)+comp05.Tile2D(L0,L1,180,105)&lt;/schedule&gt;
```

If this still results in issues, let&#x27;s try a different tile size and binding strategy.

```cpp
&lt;schedule&gt;comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L0,L1,10,10)+comp03.Tile2D(L0,L1,10,10)+comp05.Tile2D(L0,L1,10,10)&lt;/schedule&gt;
```

If neither approach works, it might be necessary to explore other scheduling strategies or refine the loop structures more thoroughly.

However, since we are running out of ideas based on the current constraints and feedback, let&#x27;s stop here and re-evaluate if needed.

```cpp
&lt;schedule&gt;STOP&lt;/schedule&gt;
```</pre>

</details>

<details><summary>q024 / p023 的逐字原回复</summary>

<pre>```schedule&gt;comp01.Tile2D(L0,L1,180,95)+comp03.Tile2D(L0,L1,190,105)+comp05.Tile2D(L0,L1,180,105)+comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)&lt;/schedule&gt;</pre>

</details>

#### 3mm/s11/C

生成事件 {'M4_EVENT': 15, 'M4_FRONTEND': 4}。29 次优化 HTTP 中有 24 个非空事实段，含编译观察 23 个、仅树的重复 ELF 通知 1 个。

| 物理 q → 逻辑 p | 实际事实短文本 | 当次完整 schedule 或异常索引 | HTTP 终止 / 逻辑最终结算 |
| --- | --- | --- | --- |
| q004 → p003 | DUPLICATE_ARTIFACT: Current candidate produced the same binary as node n000001. No new machine code was generated. | 见下方 q004 原回复 | stop / PARSE_FAILED |
| q006 → p005 | Compiler observation:<br>Static SIMD delta: XMM -1, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +32, memory ops +5.<br>Parallel region generated. | 见下方 q006 原回复 | stop / PARSE_FAILED |
| q007 → p006 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +80, memory ops +9.<br>Parallel region generated. | comp01.Tile2D(L1,L2,16,32)+comp03.Tile2D(L1,L2,16,32)+comp05.Tile2D(L1,L2,16,32) | stop / CONFIRMED |
| q008 → p007 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +80, memory ops +9.<br>Parallel region generated. | comp01.Reverse(L2)+comp03.Reverse(L2)+comp05.Reverse(L2) | stop / NATIVE_ILLEGAL |
| q009 → p008 | Compiler observation:<br>FIRST_OBSERVED_ILLEGAL_PREFIX: step 1. | 见下方 q009 原回复 | stop / PARSE_FAILED |
| q010 → p009 | Compiler observation:<br>FIRST_OBSERVED_ILLEGAL_PREFIX: step 1. | 见下方 q010 原回复 | stop / PARSE_FAILED |
| q011 → p010 | Compiler observation:<br>Static SIMD delta: XMM +2615, YMM +2863, ZMM +0.<br>Static stack delta: frame bytes +1904, memory ops +2946.<br>Kernel code differs from baseline. | comp01.Interchange(L1,L2)+comp01.Skew(L1,L2)+comp03.Interchange(L1,L2)+comp03.Skew(L1,L2)+comp05.Interchange(L1,L2)+comp05.Skew(L1,L2) | stop / UNKNOWN_BINDING_FAILURE |
| q013 → p012 | Compiler observation:<br>Static SIMD delta: XMM +934, YMM +901, ZMM +0.<br>Static stack delta: frame bytes +1552, memory ops +1073.<br>Parallel region generated. | comp01.Tile2D(L1,L2,8,16)+comp03.Tile2D(L1,L2,8,16)+comp05.Tile2D(L1,L2,8,16) | stop / CONFIRMED |
| q014 → p013 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +112, memory ops +82.<br>Kernel code differs from baseline. | comp01.Tile2D(L1,L2,16,32)+comp03.Tile2D(L1,L2,16,32)+comp05.Tile2D(L1,L2,16,32)+comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0) | stop / CONFIRMED |
| q015 → p014 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +112, memory ops +82.<br>Kernel code differs from baseline.<br>DUPLICATE_ARTIFACT: Current candidate produced the same binary as node n000004. No new machine code was generated. | 见下方 q015 原回复 | stop / PARSE_FAILED |
| q016 → p015 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +112, memory ops +82.<br>Kernel code differs from baseline. | comp01.Reverse(L3)+comp01.Tile2D(L1,L2,8,16)+comp03.Reverse(L3)+comp03.Tile2D(L1,L2,8,16)+comp05.Reverse(L3)+comp05.Tile2D(L1,L2,8,16) | stop / BIND_FAILED |
| q017 → p016 | Compiler observation:<br>comp01/AB could not bind L3.<br>Visible levels: L0, L1, L2. | STOP | stop / STOP |
| q018 → p017 | Compiler observation:<br>Static SIMD delta: XMM +934, YMM +901, ZMM +0.<br>Static stack delta: frame bytes +1552, memory ops +1073.<br>Parallel region generated. | comp01.Tile2D(L1,L2,32,64)+comp03.Tile2D(L1,L2,32,64)+comp05.Tile2D(L1,L2,32,64) | stop / CONFIRMED |
| q019 → p018 | Compiler observation:<br>Static SIMD delta: XMM +934, YMM +901, ZMM +0.<br>Static stack delta: frame bytes +1552, memory ops +1073.<br>Parallel region generated. | 见下方 q019 原回复 | stop / PARSE_FAILED |
| q020 → p019 | Compiler observation:<br>Static SIMD delta: XMM +934, YMM +901, ZMM +0.<br>Static stack delta: frame bytes +1552, memory ops +1073.<br>Parallel region generated. | comp01.Tile2D(L1,L2,8,16)+comp03.Tile2D(L1,L2,8,16)+comp05.Tile2D(L1,L2,8,16) | stop / DUPLICATE_ARTIFACT |
| q021 → p020 | Compiler observation:<br>Same as prior; Δ vs base. Parallel.<br>XMM +934, YMM +901, ZMM +0.<br>frame B +1552, stack ops +1073. | comp01.Tile2D(L1,L2,32,64)+comp03.Tile2D(L1,L2,32,64)+comp05.Tile2D(L1,L2,32,64) | stop / CONFIRMED |
| q022 → p021 | Compiler observation:<br>Static SIMD delta: XMM -1, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +32, memory ops +5.<br>Parallel region generated. | comp01.Tile2D(L1,L2,4,8)+comp03.Tile2D(L1,L2,4,8)+comp05.Tile2D(L1,L2,4,8)+comp01.Skew(L1,L2)+comp03.Skew(L1,L2)+comp05.Skew(L1,L2) | stop / NATIVE_ILLEGAL |
| q024 → p023 | Compiler observation:<br>Static SIMD delta: XMM +153, YMM +164, ZMM +0.<br>Static stack delta: frame bytes +1088, memory ops +211.<br>Kernel code differs from baseline. | 见下方 q024 原回复 | stop / PARSE_FAILED |
| q025 → p024 | Compiler observation:<br>FIRST_OBSERVED_ILLEGAL_PREFIX: step 4. | comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0) + comp01.Tile2D(L1,L2,16,32) + comp03.Tile2D(L1,L2,16,32) + comp05.Tile2D(L1,L2,16,32) + comp01.Skew(L1,L2) + comp03.Skew(L1,L2) + comp05.Skew(L1,L2) | stop / NATIVE_ILLEGAL |
| q026 → p025 | Compiler observation:<br>Static SIMD delta: XMM +153, YMM +164, ZMM +0.<br>Static stack delta: frame bytes +1088, memory ops +211.<br>Kernel code differs from baseline. | comp01.Tile2D(L1,L2,32,64)+comp03.Tile2D(L1,L2,64,128)+comp05.Tile2D(L1,L2,32,64) | stop / CONFIRMED |
| q027 → p026 | Compiler observation:<br>Static SIMD delta: XMM +153, YMM +164, ZMM +0.<br>Static stack delta: frame bytes +1088, memory ops +211.<br>Kernel code differs from baseline. | comp01.Tile2D(L1,L2,64,128)+comp03.Tile2D(L1,L2,64,128)+comp05.Tile2D(L1,L2,64,128) | stop / CONFIRMED |
| q028 → p027 | Compiler observation:<br>Static SIMD delta: XMM +31, YMM +34, ZMM +0.<br>Static stack delta: frame bytes +240, memory ops +81.<br>Kernel code differs from baseline. | comp01.Unroll(L-1,2)+comp03.Unroll(L-1,2)+comp05.Unroll(L-1,2) | stop / CONFIRMED |
| q029 → p028 | Compiler observation:<br>Static SIMD delta: XMM +0, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +0, memory ops +0.<br>Kernel code differs from baseline. | comp01.Tile2D(L1,L2,32,64)+comp03.Tile2D(L1,L2,32,64)+comp05.Tile2D(L1,L2,32,64) | stop / CONFIRMED |
| q030 → p029 | Compiler observation:<br>Static SIMD delta: XMM +0, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +0, memory ops +0.<br>Kernel code differs from baseline.<br>DUPLICATE_ARTIFACT: Current candidate produced the same binary as node n000007. No new machine code was generated. | comp01.Tile2D(L1,L2,32,64)+comp03.Tile2D(L1,L2,32,64)+comp05.Tile2D(L1,L2,32,64)+comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0) | stop / CONFIRMED |

<details><summary>q004 / p003 的逐字原回复</summary>

<pre>Reasoning: Parallelizing the outer loops can significantly improve concurrency, especially since the loops operate independently. Given the large sizes of the matrices involved, tiling the inner loops could also be beneficial for reducing false sharing and improving cache efficiency.

&lt;schedule&gt;comp00.Parallelize(L0)
comp02.Parallelize(L0)
comp04.Parallelize(L0)
comp01.Tile2D(L0,L1,4,8)
comp03.Tile2D(L0,L1,4,8)
comp05.Tile2D(L0,L1,4,8)&lt;/schedule&gt;</pre>

</details>

<details><summary>q006 / p005 的逐字原回复</summary>

<pre>Reasoning: Expanding on the previous schedule, let&#x27;s try parallelizing the inner loops of each section as well to increase parallelism further. Additionally, we&#x27;ll explore interchanging levels to potentially improve data locality and cache efficiency.

New schedule:
```schedule
comp00.Parallelize(L0)
comp00.Parallelize(L1)
comp02.Parallelize(L0)
comp02.Parallelize(L1)
comp04.Parallelize(L0)
comp04.Parallelize(L1)
```

This schedule introduces additional parallelism in the inner loops, aiming to fully leverage the available compute resources and improve overall throughput. If necessary, further refinement like tiling or other optimizations can be explored.</pre>

</details>

<details><summary>q009 / p008 的逐字原回复</summary>

<pre>Reasoning: From the observed illegal prefixes, it appears that certain reversals of inner loops may not be legal. We&#x27;ll revert the inner loop transformations and introduce skewing instead to potentially improve cache locality and parallelism.

&lt;schedule&gt;
comp00.Parallelize(L0)
comp01.Parallelize(L0)
comp02.Parallelize(L0)
comp03.Parallelize(L0)
comp04.Parallelize(L0)
comp05.Parallelize(L0)
comp02.Skew(L1,L2)
comp03.Skew(L1,L2)
comp05.Skew(L1,L2)
&lt;/schedule&gt;</pre>

</details>

<details><summary>q010 / p009 的逐字原回复</summary>

<pre>Reasoning: Analyze the current state and apply transformations that can improve the performance, avoiding any illegal prefixes identified in previous attempts.

Given the partial failure of previous actions, let&#x27;s refine our approach by focusing on individual components and their interactions. We&#x27;ll start with parallelizing the outer loops but ensure each component respects the constraints.

Current State Analysis:
- **Parallelizing Outer Loops**: This reduces overhead but requires careful consideration of inner loop dependencies.
- **Tile2D Inner Loops**: This enhances memory locality and reduces false sharing but must balance tile sizes.

Step-by-Step Proposals:
1. **Parallelize Outer Loops**: Start by parallelizing the outer loops of each component.
2. **Tile2D Inner Loops**: After parallelizing outer loops, focus on tiling the inner loops of critical sections.

New Proposal:
```schedule&gt;
comp00.Parallelize(L0)
comp02.Parallelize(L0)
comp04.Parallelize(L0)
comp01.Tile2D(L1,L2,16,32)
comp03.Tile2D(L1,L2,16,32)
comp05.Tile2D(L1,L2,16,32)
&lt;/schedule&gt;
```

This schedule aims to maximize parallelism by distributing the workload across multiple threads while ensuring efficient data access patterns through appropriate tiling.</pre>

</details>

<details><summary>q015 / p014 的逐字原回复</summary>

<pre>Reasoning: Explore more tiling and parallelization configurations, and also consider reversing the inner loops.

Next Full Schedule:
```schedule&gt;comp01.Tile2D(L1,L2,16,32)+comp03.Tile2D(L1,L2,16,32)+comp05.Tile2D(L1,L2,16,32)+comp01.Reverse(L1)+comp03.Reverse(L1)+comp05.Reverse(L1)&lt;/schedule&gt;</pre>

</details>

<details><summary>q019 / p018 的逐字原回复</summary>

<pre>Reasoning: Explore other tiling factor combinations and potentially introduce skewing or reversal of inner loops to optimize data access patterns.

Next Full Schedule
{&quot;comp01.Tile2D(L1,L2,32,64)&quot;,&quot;comp03.Tile2D(L1,L2,32,64)&quot;,&quot;comp05.Tile2D(L1,L2,32,64)&quot;}

Stopping criteria:
Explore additional tiling factor combinations to find the optimally balanced configuration while also considering possible beneficial effects of skewing or reversal on data access efficiency.</pre>

</details>

<details><summary>q024 / p023 的逐字原回复</summary>

<pre>```schedule&gt;comp01.Tile2D(L1,L2,16,32)+comp03.Tile2D(L1,L2,16,32)+comp05.Tile2D(L1,L2,16,32)+comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)&lt;/schedule&gt;</pre>

</details>

#### 3mm/s23/B

生成事件 {'非空 suffix': 1}。29 次优化 HTTP 中有 1 个非空事实段，含编译观察 1 个、仅树的重复 ELF 通知 0 个。

| 物理 q → 逻辑 p | 实际事实短文本 | 当次完整 schedule 或异常索引 | HTTP 终止 / 逻辑最终结算 |
| --- | --- | --- | --- |
| q016 → p015 | Compiler observation:<br>Static SIMD delta: XMM -1, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +32, memory ops +5.<br>Parallel region generated. | 见下方 q016 原回复 | stop / format_invalid |

<details><summary>q016 / p015 的逐字原回复</summary>

<pre>Reasoning: Based on the observed performance and the need to minimize verified paired runtime on the target platform, focusing on parallelizing the outer loops first seems like a good approach. The verification shows that parallelizing `comp00`, `comp02`, and `comp04` improves the running time significantly. Let&#x27;s explore further by tiling the inner loops to enhance cache utilization and potentially improve performance further.

Proposed Schedule:
```&lt;schedule&gt;comp00.Parallelize(L0); comp01.Tile2D(L1,L2,16,8); comp02.Parallelize(L0); comp03.Tile2D(L1,L2,16,8); comp04.Parallelize(L0); comp05.Tile2D(L1,L2,16,8)&lt;/schedule&gt;```</pre>

</details>

#### 3mm/s23/C

生成事件 {'M4_EVENT': 18, 'M4_FRONTEND': 6}。29 次优化 HTTP 中有 19 个非空事实段，含编译观察 19 个、仅树的重复 ELF 通知 0 个。

| 物理 q → 逻辑 p | 实际事实短文本 | 当次完整 schedule 或异常索引 | HTTP 终止 / 逻辑最终结算 |
| --- | --- | --- | --- |
| q006 → p005 | Compiler observation:<br>Static SIMD delta: XMM +68, YMM +68, ZMM +0.<br>Static stack delta: frame bytes +112, memory ops +110.<br>Parallel region generated. | comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L1,L2,4,8)+comp03.Tile2D(L1,L2,4,8)+comp05.Tile2D(L1,L2,4,16)+comp05.Reverse(L2) | stop / NATIVE_ILLEGAL |
| q007 → p006 | Compiler observation:<br>Static SIMD delta: XMM +67, YMM +68, ZMM +0.<br>Static stack delta: frame bytes +288, memory ops +112.<br>Kernel code differs from baseline. | comp01.Tile2D(L1,L2,6,12)+comp03.Tile2D(L1,L2,6,12)+comp05.Tile2D(L1,L2,6,12) | stop / CONFIRMED |
| q008 → p007 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +80, memory ops +9.<br>Parallel region generated. | comp01.Tile2D(L1,L2,4,8)+comp03.Tile2D(L1,L2,4,8)+comp05.Tile2D(L1,L2,4,8) | stop / CONFIRMED |
| q010 → p009 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +80, memory ops +69.<br>Parallel region generated. | comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Interchange(L0,L2)+comp03.Interchange(L0,L2)+comp05.Interchange(L0,L2)+comp01.Tile2D(L0,L1,8,16)+comp03.Tile2D(L0,L1,8,16)+comp05.Tile2D(L0,L1,8,16) | stop / UNKNOWN_BINDING_FAILURE |
| q014 → p012 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +80, memory ops +9.<br>Parallel region generated. | comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L1,L2,4,8)+comp03.Tile2D(L1,L2,4,8)+comp05.Tile2D(L1,L2,4,8) | stop / CONFIRMED |
| q015 → p013 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +80, memory ops +9.<br>Parallel region generated.<br>DUPLICATE_ARTIFACT: Current candidate produced the same binary as node n000003. No new machine code was generated. | comp01.Tile2D(L1,L2,2,16)+comp03.Tile2D(L1,L2,2,16)+comp05.Tile2D(L1,L2,2,16) | stop / CONFIRMED |
| q016 → p014 | Compiler observation:<br>Static SIMD delta: XMM +3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +64, memory ops +42.<br>Kernel code differs from baseline. | comp01.Tile2D(L1,L2,2,32)+comp03.Tile2D(L1,L2,2,32)+comp05.Tile2D(L1,L2,2,32) | stop / CONFIRMED |
| q018 → p016 | Compiler observation:<br>Static SIMD delta: XMM +3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +64, memory ops +42.<br>Kernel code differs from baseline. | comp01.Tile2D(L1,L2,4,32)+comp03.Tile2D(L1,L2,4,32)+comp05.Tile2D(L1,L2,4,32) | stop / CONFIRMED |
| q019 → p017 | Compiler observation:<br>Static SIMD delta: XMM +3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +64, memory ops +42.<br>Kernel code differs from baseline. | comp00.Tile2D(L1,L2,4,8)+comp02.Tile2D(L1,L2,4,8)+comp04.Tile2D(L1,L2,4,8) | stop / BIND_FAILED |
| q021 → p019 | Compiler observation:<br>Static SIMD delta: XMM +656, YMM +4231, ZMM +0.<br>Static stack delta: frame bytes +7040, memory ops +3102.<br>Parallel region generated. | comp00.Tile2D(L0,L1,16,32)+comp02.Tile2D(L0,L1,16,32)+comp04.Tile2D(L0,L1,16,32)+comp01.Reverse(L1)+comp03.Reverse(L1)+comp05.Reverse(L1) | stop / UNCONFIRMED |
| q022 → p020 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +80, memory ops +76.<br>Kernel code differs from baseline. | comp00.Tile2D(L0,L1,8,16)+comp02.Tile2D(L1,L2,8,16)+comp04.Tile2D(L1,L2,8,16)+comp01.Reverse(L1)+comp03.Reverse(L1)+comp05.Reverse(L1) | stop / BIND_FAILED |
| q023 → p021 | Compiler observation:<br>comp00/AB_init could not bind L2.<br>Visible levels: L0, L1. | comp00.Tile2D(L1,L2,4,32)+comp02.Tile2D(L1,L2,4,32)+comp04.Tile2D(L1,L2,4,32) | stop / BIND_FAILED |
| q024 → p022 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +80, memory ops +9.<br>Parallel region generated. | comp01.Reverse(L2)+comp03.Reverse(L2)+comp05.Reverse(L2)+comp01.Tile2D(L1,L2,4,16)+comp03.Tile2D(L1,L2,4,16)+comp05.Tile2D(L1,L2,4,16) | stop / NATIVE_ILLEGAL |
| q025 → p023 | Compiler observation:<br>FIRST_OBSERVED_ILLEGAL_PREFIX: step 7. | comp00.Tile2D(L1,L2,16,32)+comp00.Tile3D(L1,L2,L3,16,32,8)+comp01.Unroll(L3,2)+comp02.Tile2D(L1,L2,16,32)+comp02.Tile3D(L1,L2,L3,16,32,8)+comp03.Unroll(L3,2)+comp04.Tile2D(L1,L2,16,32)+comp04.Tile3D(L1,L2,L3,16,32,8)+comp05.Unroll(L3,2) | stop / BIND_FAILED |
| q026 → p024 | Compiler observation:<br>comp02/CD_init could not bind L2.<br>Visible levels: L0, L1. | comp00.Tile2D(L0,L1,8,16)+comp02.Tile2D(L0,L1,8,16)+comp04.Tile2D(L0,L1,8,16) | stop / UNCONFIRMED |
| q027 → p025 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +64, memory ops +41.<br>Kernel code differs from baseline. | 见下方 q027 原回复 | stop / PARSE_FAILED |
| q028 → p026 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +64, memory ops +41.<br>Kernel code differs from baseline. | comp00.Tile2D(L0,L1,8,16)+comp02.Tile2D(L0,L1,8,16)+comp04.Tile2D(L0,L1,8,16)+comp01.Tile2D(L1,L2,4,8)+comp03.Tile2D(L1,L2,4,4)+comp05.Tile2D(L1,L2,8,8) | stop / UNCONFIRMED |
| q029 → p027 | Compiler observation:<br>Static SIMD delta: XMM -3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +208, memory ops +150.<br>Kernel code differs from baseline. | comp00.Unroll(L-1,2)+comp02.Unroll(L-1,2)+comp04.Unroll(L-1,2) | stop / UNCONFIRMED |
| q030 → p028 | Compiler observation:<br>Static SIMD delta: XMM +3, YMM +0, ZMM +0.<br>Static stack delta: frame bytes +0, memory ops +1.<br>Kernel code differs from baseline. | comp00.Parallelize(L0)+comp02.Parallelize(L0)+comp04.Parallelize(L0)+comp01.Tile2D(L1,L2,8,16)+comp03.Tile2D(L1,L2,8,16)+comp05.Tile2D(L1,L2,8,16)+comp01.Reverse(L1)+comp03.Reverse(L1)+comp05.Reverse(L1) | stop / CONFIRMED |

<details><summary>q027 / p025 的逐字原回复</summary>

<pre>Reasoning: The inner loops `l`, `m`, `m_1`, `k`, `j`, and `l_3` benefit from tiling to optimize cache usage and SIMD vectorization. We observe that tiling with factor sizes that align well with cache lines (e.g., 16 and 32) can enhance performance. Additionally, reversing the inner loops can help in reducing cache miss patterns due to sequential access through these loops.

&lt;schedule&gt;
    comp00.Tile2D(L0,L1,16,32)
    comp02.Tile2D(L0,L1,16,32)
    comp04.Tile2D(L0,L1,16,32)
    comp01.Reverse(L1)
    comp03.Reverse(L1)
    comp05.Reverse(L1)
&lt;/schedule&gt;</pre>

</details>

重试归属：q011 和 q012 同属 p010，前者 finish=length，最终结算 REQUEST_FAILED。

### SIMD/栈事实与无事实请求的回复方向

每个物理优化 HTTP 计一次，分母包含缺标签和截断。操作只从唯一完整 schedule 块（含签名错误的块）取 compID.Operation 字面操作名；不将解释段中的单词算作调度。操作列给出包含该动作的回复数，一条可入多列。Tile 合并 2D/3D。重现率分母为当前与前一不同逻辑提案均有可识别动作的物理回复，前件取该上一提案最终回复。交集非空表示至少一个操作名重复；完全相同表示动作名集合相同，均不代表参数或完整调度相同。

| 算子/种子/组 | 事实分组 | HTTP | 可识别操作 | 显式 Vectorize/SIMD | Unroll | Tile | 与前步重现/可比 | 同操作集合/可比 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3mm/s11/B | SIMD/栈 | 11 | 10 | 0 | 3 | 9 | 8/10 | 3/10 |
| 3mm/s11/B | 无事实 | 12 | 12 | 0 | 2 | 10 | 7/8 | 1/8 |
| 3mm/s11/B | 其他事实 | 6 | 4 | 0 | 1 | 4 | 4/4 | 1/4 |
| 3mm/s11/C | SIMD/栈 | 19 | 15 | 0 | 1 | 12 | 7/10 | 2/10 |
| 3mm/s11/C | 无事实 | 5 | 4 | 0 | 0 | 1 | 2/3 | 1/3 |
| 3mm/s11/C | 其他事实 | 5 | 3 | 0 | 0 | 2 | 1/2 | 0/2 |
| 3mm/s23/B | SIMD/栈 | 1 | 1 | 0 | 0 | 1 | 1/1 | 0/1 |
| 3mm/s23/B | 无事实 | 28 | 27 | 0 | 5 | 15 | 15/25 | 6/25 |
| 3mm/s23/B | 其他事实 | 0 | 0 | 0 | 0 | 0 | 0/0 | 0/0 |
| 3mm/s23/C | SIMD/栈 | 16 | 16 | 0 | 1 | 15 | 14/16 | 5/16 |
| 3mm/s23/C | 无事实 | 10 | 10 | 0 | 0 | 6 | 8/9 | 1/9 |
| 3mm/s23/C | 其他事实 | 3 | 3 | 0 | 1 | 3 | 3/3 | 0/3 |
| gemm/s11/B | SIMD/栈 | 3 | 3 | 0 | 1 | 3 | 2/3 | 0/3 |
| gemm/s11/B | 无事实 | 24 | 20 | 0 | 7 | 15 | 10/15 | 2/15 |
| gemm/s11/B | 其他事实 | 2 | 2 | 0 | 0 | 2 | 2/2 | 1/2 |
| gemm/s11/C | SIMD/栈 | 18 | 17 | 0 | 0 | 3 | 10/16 | 4/16 |
| gemm/s11/C | 无事实 | 10 | 8 | 0 | 0 | 2 | 3/5 | 1/5 |
| gemm/s11/C | 其他事实 | 1 | 1 | 0 | 0 | 1 | 1/1 | 1/1 |
| gemm/s23/B | SIMD/栈 | 2 | 2 | 0 | 0 | 2 | 1/2 | 0/2 |
| gemm/s23/B | 无事实 | 26 | 25 | 0 | 1 | 18 | 21/23 | 7/23 |
| gemm/s23/B | 其他事实 | 1 | 1 | 0 | 0 | 1 | 1/1 | 0/1 |
| gemm/s23/C | SIMD/栈 | 13 | 12 | 0 | 1 | 6 | 9/11 | 5/11 |
| gemm/s23/C | 无事实 | 2 | 2 | 0 | 0 | 0 | 1/1 | 1/1 |
| gemm/s23/C | 其他事实 | 14 | 14 | 0 | 0 | 5 | 10/14 | 4/14 |
| 两算子合计 | SIMD/栈 | 83 | 76 | 0 | 7 | 51 | 52/69 | 19/69 |
| 两算子合计 | 无事实 | 117 | 108 | 0 | 15 | 67 | 67/89 | 20/89 |
| 两算子合计 | 其他事实 | 32 | 28 | 0 | 2 | 18 | 22/27 | 7/27 |

此处的无事实对照来自同组实际轨迹。短文本、父节点、既有动作和历史性能共同决定上下文；能生成代码的提案本身更可能有 SIMD/栈事实，C 还会重复送达同一父的事实。显式向量化不在冻结操作列表中。计数不能推断模型因观察到 SIMD 或栈变化而决定向量化、分块或展开，也不能把 0.2023 归因于这一提示。

### 相邻提案是否重复调整了同一个分块或展开参数

以下逐 HTTP 对比当前回复与前一个不同逻辑步的最终回复。分母要求两边均有可识别调度；参数比较只取形参个数正确、正整数因子明确的动作。同一槽位须同时满足 compID、操作和有序层号文本相同。“改因子”指该槽位出现前一次没有的数值组合。此处比较 DSL 文本，分支间的动态迭代器身份可能不同。

| 实际反馈 | 可比回复对 | 重复同槽 Tile | 其中改因子 | 重复同槽 Unroll | 其中改因子 |
| --- | --- | --- | --- | --- | --- |
| SIMD/栈 | 69 | 26 | 20 | 0 | 0 |
| 无事实 | 89 | 38 | 24 | 1 | 1 |
| 其他事实 | 27 | 8 | 6 | 1 | 1 |

## P2　gemm-MEDIUM / seed 23 的 C 组选择前沿

### P2 的四层证据

| 案例 | ① 精确匹配的评分 / 选父 | ② 多候选 / 全部（比例） | 仅一候选 | 多候选中最高分平局 | ③ 多候选中建子 / 选父 | 新测且严格胜亲代 / 双方可比的新测子 | 多候选中新全局纪录 | ④ 三档终验 C / 同种子 B′ | C 相对 B′ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gemm / s23 | 82 / 29 | 18/29（62.1%） | 11 | 0 | 7/18 | 1/3 | 0 | 1.947× / 4.106× | 0.474× |

全部选择轮次（包括只有一个父节点的轮次）的后继与纪录如下。

| 案例 | 新子 / 有确认奖励子 | 有奖励子但父奖励缺失 | 严格胜父 / 可比（含缓存） | 严格胜父 / 可比（仅新测） | 首个有效纪录 | 随后刷新全局纪录的提案 |
| --- | --- | --- | --- | --- | --- | --- |
| gemm / s23 | 10 / 9 | 4 | 3/5 | 2/4 | p001 | p016 |

18 个多候选轮次中，只有 p021 的新测直接后继在可比口径下严格胜父。它没有刷新全局纪录。最终赢家 p016 在单候选轮次刷新纪录；此步验证了提案质量，却无法检验 UCB 在多个父节点之间择优的能力。

**后继的统计口径。** 每次逻辑扩展计一次选父；单候选轮次只验证前沿规则。多个候选并列最高分时按冻结的 seed 与节点 ID 决胜。子节点须有实际树边，父的奖励取选中前、子的奖励取首次建点后；两者均为通过独立验对、配对测速确认且未标噪的同场对数奖励，严格大于才计为胜父。缓存复用与新测另列。单独报告相对于选择前全局有效纪录的严格刷新，首次建立纪录单列。三条轨迹的 root 奖励均缺失，统计保持缺失值。最终交付采用独立终验，三档数值为同块“单线程未调度 / 优化”耗时比的中位数。运行之间的父节点质量和模型回复随历史而变，单条已走路径无法估计其他选父策略的反事实收益。

### 归档结论

C 的 29 次选择中只有第 11 步（q012）提议 Interchange。它从 root 提议 `comp00.Parallelize(L0)+comp00.Interchange(L1,L2)`，在绑定阶段返回 `ValueError: comp00/C_init cannot bind L2 unambiguously`。绑定见证中 C_init 只含 L0、L1，C_out 含 L0、L1、L2。第 12 步的回复文字提到此前的 Interchange，提交的 schedule 只有 Parallelize。合法 Interchange 节点数为 0，因此没有节点出生步、入前沿轮次、被选父次数或衍生 Tile2D 的机会。

A/p007 成功绑定并验证的完整提案为 `comp00.Parallelize(L0)+comp01.Interchange(L1,L2)+comp01.Tile2D(L1,L2,16,16)`，其 Interchange 和 Tile2D 都作用于 comp01/C_out。C 从未提交这个前缀或完整调度。C 的 n000003、n000005、n000006、n000008 和 n000009 有 Tile2D，但都不含 Interchange。最接近的合法父节点 n000001 已有相同的首个 Parallelize，被选为父四次（第 3、4、6、7 步）；四次均原样重复父调度，结果 NO_OP，随后达到单节点上限 4。第 11 步错误的 comp00 目标来自选中 root 后的提案。该记录支持将错失定位在已选父上的提案及绑定阶段；无法据此推断增加该父节点预算后会提议正确的后缀。

### 复核口径

输入为 `pilot-c9i-multiseed/runs/C/gemm-MEDIUM-s23/controller/history.jsonl` 的 30 个连续快照，覆盖初始树和 29 个已提交步骤。每行快照 SHA-256 校验通过，末行与同目录 state.json 一致。对每轮选择前的快照恢复 nodes、skeleton_stats、artifact_hits，调用与提交 `212669d` 逐字节一致的 choose；独立枚举全部节点、重算分数及排序元组，并与原函数实际 rank 回调的每个节点及完整浮点值核对。29 轮的最终父节点均与下一条归档 attempt 一致。

取 t 为已完成 attempt 数，Q 为去重测量回传值 Q_stats 的算术均值（空取 0），N 为节点扩展数，N_skel 为该骨架扩展数。原始奖励探索项 U = sqrt(log(1+t)/(1+N+0.5×N_skel))。D 为同 ELF 除数，只有 duplicate_artifact 为真才取 sqrt(max(2,artifact_hits))；h 为节点 duplicate_hits，线性扣分为 0.35h；最终分数 = Q+U/D−0.35h。表中浮点数显示 9 位有效数字；排序与断言使用未舍入值。优先比较分数，再比较 SHA256(23/node_id) 字节序，最后比较节点 ID，均取最大。

### 节点字典

逐步表中的 id 同时指向本表给出的完整 SkeletonKey 和 active_schedule。出生步按首次成为 child_id 的 attempt 编号；根为初始节点。

|节点|出生步|完整 SkeletonKey|完整 active_schedule|
|---|---:|---|---|
|root|0|`3cee15a2e9a072f12003cc53e38a0d869c493cb023459ae7a36a2c875c8e2e57`|`[]`|
|n000001|1|`a2dce0e905d07c354df16daa7db652dc1b2cee23f75a120397803ef8f2560cee`|`comp00.Parallelize(L0)`|
|n000002|15|`c633414866d7301bdb6803ce9e2ff14784abf3b996f75f3ebee685e7dfb419cc`|`comp01.Parallelize(L0)`|
|n000003|16|`6f8ed2da6243f1774d2681c66d327085efded6a87a39f5c4b83eb772162f9923`|`comp00.Parallelize(L0)+comp01.Parallelize(L0)+comp01.Tile2D(L1,L2,8,16)`|
|n000004|19|`ca8100ea98c982409d63225f8c1c217a5db11d6538fc15e6175bed7c74b9b87c`|`comp01.Skew(L1,L2)+comp01.Reverse(L2)`|
|n000005|21|`186d65648180bc07f50e25f7fe07fe08087e746e09141fcf5d5d9f0d9b9c7564`|`comp01.Tile2D(L1,L2,16,32)+comp01.Tile2D(L1,L2,8,16)`|
|n000006|23|`c6782317af84487fd654a9e6acae09012fa16fa78fd7cbcb2b4152f991f51ca9`|`comp01.Tile2D(L1,L2,16,32)`|
|n000007|24|`8ee885bc7b008a4e13ea78a6bad202a22ad6f6023238b5f845e9aa2ee7ae5084`|`comp00.Fuse(comp01,L0)`|
|n000008|25|`6f8ed2da6243f1774d2681c66d327085efded6a87a39f5c4b83eb772162f9923`|`comp00.Parallelize(L0)+comp01.Parallelize(L0)+comp01.Tile2D(L1,L2,8,8)`|
|n000009|27|`d726bac7e54a4941b4083745f8c2e904d5800fad919fd4e857c17f78e588014d`|`comp00.Fuse(comp01,L0)+comp01.Tile2D(L1,L2,4,8)`|
|n000010|29|`a2dce0e905d07c354df16daa7db652dc1b2cee23f75a120397803ef8f2560cee`|`comp00.Parallelize(L0)`|

### 各轮前沿、排除项和提案结果

#### 第 1 步 · q002 · 选 root

决胜依据为唯一候选。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|root|0|0|0|0|1|1|0|0|0|✓|

排除：无。

所提完整 schedule 为 `comp00.Parallelize(L0)`，归档结果 `CONFIRMED`，子节点 n000001。

#### 第 2 步 · q003 · 选 root

决胜依据为最高分。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|root|0.356161907|1|1|0.52655377|1|1|0|0|0.882715676|✓|
|n000001|0|0|0|0.832554611|1|1|0|0|0.832554611||

排除：无。

所提完整 schedule 为 `comp00.Parallelize(L0)`，归档结果 `DUPLICATE_ARTIFACT`，子节点 无。

#### 第 3 步 · q004 · 选 n000001

决胜依据为最高分。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000001|0|0|0|1.04814707|2|1|0|0|1.04814707|✓|
|root|0.356161907|2|2|0.524073537|1|1|1|0.35|0.530235444||

排除：无。

所提完整 schedule 为 `comp00.Parallelize(L0)`，归档结果 `NO_OP`，子节点 无。

#### 第 4 步 · q005 · 选 n000001

决胜依据为最高分。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000001|0|1|1|0.744659482|2|1|0|0|0.744659482|✓|
|root|0.356161907|2|2|0.588705011|1|1|1|0.35|0.594866918||

排除：无。

所提完整 schedule 为 `comp00.Parallelize(L0)`，归档结果 `NO_OP`，子节点 无。

#### 第 5 步 · q006 · 选 root

决胜依据为最高分。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|root|0.356161907|2|2|0.634318121|1|1|1|0.35|0.640480027|✓|
|n000001|0|2|2|0.634318121|2|1|0|0|0.634318121||

排除：无。

所提完整 schedule 为 `comp00.Parallelize(L0)`，归档结果 `DUPLICATE_ARTIFACT`，子节点 无。

#### 第 6 步 · q007 · 选 n000001

决胜依据为唯一候选。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000001|0|2|2|0.6692831|3|1|0|0|0.6692831|✓|

排除：root（暂饱和(h=2,连续无增益=2)）。

所提完整 schedule 为 `comp00.Parallelize(L0)`，归档结果 `NO_OP`，子节点 无。

#### 第 7 步 · q008 · 选 n000001

决胜依据为最高分。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000001|0|3|3|0.594812445|3|1|0|0|0.594812445|✓|
|root|0.356161907|3|3|0.594812445|1|1|2|0.7|0.250974352||

排除：无。

所提完整 schedule 为 `comp00.Parallelize(L0)`，归档结果 `NO_OP`，子节点 无。

#### 第 8 步 · q009 · 选 root

决胜依据为唯一候选。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|root|0.356161907|3|3|0.61488233|1|1|2|0.7|0.271044237|✓|

排除：n000001（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp00.Tile2D(L1,L2,4,8)`，归档结果 `BIND_FAILED`，子节点 无。

#### 第 9 步 · q010 · 选 root

决胜依据为唯一候选。根保底（无未饱和备选）。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|root|0.356161907|4|4|0.560258177|1|1|2|0.7|0.216420084|✓|

排除：n000001（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `无可解析调度`，归档结果 `PARSE_FAILED`，子节点 无。

#### 第 10 步 · q011 · 选 root

决胜依据为唯一候选。根保底（无未饱和备选）。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|root|0.356161907|5|5|0.520473211|1|1|2|0.7|0.176635118|✓|

排除：n000001（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp00.Parallelize(L0)+comp00.Skew(L1,L0)`，归档结果 `UNKNOWN_BINDING_FAILURE`，子节点 无。

#### 第 11 步 · q012 · 选 root

决胜依据为唯一候选。根保底（无未饱和备选）。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|root|0.356161907|6|6|0.489683089|1|1|2|0.7|0.145844995|✓|

排除：n000001（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp00.Parallelize(L0)+comp00.Interchange(L1,L2)`，归档结果 `BIND_FAILED`，子节点 无。

#### 第 12 步 · q013 · 选 root

决胜依据为唯一候选。根保底（无未饱和备选）。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|root|0.356161907|7|7|0.464842811|1|1|2|0.7|0.121004718|✓|

排除：n000001（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp00.Parallelize(L0)`，归档结果 `DUPLICATE_ARTIFACT`，子节点 无。

#### 第 13 步 · q014 · 选 root

决胜依据为唯一候选。根保底（无未饱和备选）。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|root|0.356161907|8|8|0.44418892|1|1|3|1.05|-0.249649173|✓|

排除：n000001（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp00.Parallelize(L0)`，归档结果 `DUPLICATE_ARTIFACT`，子节点 无。

#### 第 14 步 · q015 · 选 root

决胜依据为唯一候选。根保底（无未饱和备选）。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|root|0.356161907|9|9|0.426619214|1|1|4|1.4|-0.617218879|✓|

排除：n000001（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp00.Parallelize(L0)`，归档结果 `DUPLICATE_ARTIFACT`，子节点 无。

#### 第 15 步 · q016 · 选 root

决胜依据为唯一候选。根保底（无未饱和备选）。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|root|0.356161907|10|10|0.411403862|1|1|5|1.75|-0.982434231|✓|

排除：n000001（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp01.Parallelize(L0)`，归档结果 `CONFIRMED`，子节点 n000002。

#### 第 16 步 · q017 · 选 n000002

决胜依据为唯一候选。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000002|0|0|0|1.66510922|7|2.64575131|0|0|0.62935213|✓|

排除：n000001（EXPANSION_LIMIT、N≥4）；root（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp00.Parallelize(L0)+comp01.Parallelize(L0)+comp01.Tile2D(L1,L2,8,16)`，归档结果 `CONFIRMED`，子节点 n000003。

#### 第 17 步 · q018 · 选 n000003

决胜依据为最高分。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000003|0|0|0|1.68321518|1|1|0|0|1.68321518|✓|
|n000002|0.672182107|1|1|1.06455875|7|2.64575131|0|0|1.07454749||

排除：n000001（EXPANSION_LIMIT、N≥4）；root（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `无可解析调度`，归档结果 `PARSE_FAILED`，子节点 无。

#### 第 18 步 · q019 · 选 n000002

决胜依据为最高分。根扩展窗口。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000002|0.672182107|1|1|1.07524356|7|2.64575131|0|0|1.07858597|✓|
|n000003|0|1|1|1.07524356|1|1|0|0|1.07524356||

排除：n000001（EXPANSION_LIMIT、N≥4）；root（EXPANSION_LIMIT、N≥4、暂饱和(h=6,连续无增益=0)）。

所提完整 schedule 为 `comp00.Skew(L0,L1)+comp00.Tile2D(L0,L1,32,16)+comp01.Skew(L0,L1)+comp01.Tile2D(L0,L1,32,16)`，归档结果 `UNKNOWN_BINDING_FAILURE`，子节点 无。

#### 第 19 步 · q020 · 选 n000003

决胜依据为最高分。根扩展窗口。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000003|0|1|1|1.0852537|1|1|0|0|1.0852537|✓|
|n000002|0.672182107|2|2|0.857968382|7|2.64575131|0|0|0.996463674||

排除：n000001（EXPANSION_LIMIT、N≥4）；root（EXPANSION_LIMIT、N≥4、暂饱和(h=6,连续无增益=0)）。

所提完整 schedule 为 `comp01.Skew(L1,L2)+comp01.Reverse(L2)`，归档结果 `CONFIRMED`，子节点 n000004。

#### 第 20 步 · q021 · 选 n000004

决胜依据为最高分。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000004|0|0|0|1.73081838|1|1|0|0|1.73081838|✓|
|n000002|-0.185714103|2|2|0.865409191|7|2.64575131|0|0|0.141379826||
|n000003|-1.04361031|2|2|0.865409191|1|1|0|0|-0.178201121||

排除：n000001（EXPANSION_LIMIT、N≥4）；root（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp01.Tile2D(L1,L2,16,32)+comp01.Unroll(L-1,4)`，归档结果 `NATIVE_ILLEGAL`，子节点 无。

#### 第 21 步 · q022 · 选 n000004

决胜依据为最高分。根扩展窗口。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000004|0|1|1|1.10354383|1|1|0|0|1.10354383|✓|
|n000002|-0.185714103|2|2|0.872427997|7|2.64575131|0|0|0.144032685||
|n000003|-1.04361031|2|2|0.872427997|1|1|0|0|-0.171182316||

排除：n000001（EXPANSION_LIMIT、N≥4）；root（EXPANSION_LIMIT、N≥4、暂饱和(h=6,连续无增益=0)）。

所提完整 schedule 为 `comp01.Tile2D(L1,L2,16,32)+comp01.Tile2D(L1,L2,8,16)`，归档结果 `CONFIRMED`，子节点 n000005。

#### 第 22 步 · q023 · 选 n000005

决胜依据为最高分。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000005|0|0|0|1.75813607|1|1|0|0|1.75813607|✓|
|n000004|-0.0177427734|2|2|0.879068037|1|1|0|0|0.861325263||
|n000003|-0.530676543|2|2|0.879068037|1|1|0|0|0.348391494||
|n000002|-0.12972366|2|2|0.879068037|7|2.64575131|0|0|0.202532828||

排除：n000001（EXPANSION_LIMIT、N≥4）；root（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp00.Parallelize(L0)+comp01.Parallelize(L0)+comp00.Tile2D(L1,L2,16,32)+comp01.Tile2D(L1,L2,16,32)+comp00.Skew(L1,L2)+comp01.Skew(L1,L2)`，归档结果 `BIND_FAILED`，子节点 无。

#### 第 23 步 · q024 · 选 n000005

决胜依据为最高分。根扩展窗口。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000005|0|1|1|1.11990968|1|1|0|0|1.11990968|✓|
|n000004|-0.0177427734|2|2|0.885366339|1|1|0|0|0.867623565||
|n000003|-0.530676543|2|2|0.885366339|1|1|0|0|0.354689796||
|n000002|-0.12972366|2|2|0.885366339|7|2.64575131|0|0|0.204913362||

排除：n000001（EXPANSION_LIMIT、N≥4）；root（EXPANSION_LIMIT、N≥4、暂饱和(h=6,连续无增益=0)）。

所提完整 schedule 为 `comp01.Tile2D(L1,L2,16,32)`，归档结果 `CONFIRMED`，子节点 n000006。

#### 第 24 步 · q025 · 选 n000006

决胜依据为最高分。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000006|0|0|0|1.78270969|1|1|0|0|1.78270969|✓|
|n000004|-0.0201412179|2|2|0.891354844|1|1|0|0|0.871213626||
|n000005|-0.0225396623|2|2|0.891354844|1|1|0|0|0.868815181||
|n000003|-0.361297583|2|2|0.891354844|1|1|0|0|0.530057261||
|n000002|-0.10292766|2|2|0.891354844|7|2.64575131|0|0|0.233972803||

排除：n000001（EXPANSION_LIMIT、N≥4）；root（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp00.Fuse(comp01,L0)`，归档结果 `UNCONFIRMED`，子节点 n000007。

#### 第 25 步 · q026 · 选 n000007

决胜依据为最高分。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000007|0|0|0|1.79412258|2|1.41421356|0|0|1.26863624|✓|
|n000004|-0.0201412179|2|2|0.897061289|1|1|0|0|0.876920071||
|n000005|-0.0225396623|2|2|0.897061289|1|1|0|0|0.874521627||
|n000006|0|1|1|1.13470275|1|1|1|0.35|0.78470275||
|n000003|-0.361297583|2|2|0.897061289|1|1|0|0|0.535763706||
|n000002|-0.10292766|2|2|0.897061289|7|2.64575131|0|0|0.236129637||

排除：n000001（EXPANSION_LIMIT、N≥4）；root（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp00.Parallelize(L0)+comp01.Parallelize(L0)+comp01.Tile2D(L1,L2,8,8)`，归档结果 `CONFIRMED`，子节点 n000008。

#### 第 26 步 · q027 · 选 n000008

决胜依据为最高分。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000008|0|0|2|1.27634175|1|1|0|0|1.27634175|✓|
|n000007|0.44320087|1|1|1.14159477|2|1.41421356|0|0|1.25043027||
|n000006|0.44320087|1|1|1.14159477|1|1|1|0.35|1.23479564||
|n000005|0.210330604|2|2|0.902509908|1|1|0|0|1.11284051||
|n000004|0.134306145|2|2|0.902509908|1|1|0|0|1.03681605||
|n000003|-0.16017297|2|2|0.902509908|1|1|0|0|0.742336939||
|n000002|0.00629804571|2|2|0.902509908|7|2.64575131|0|0|0.347414728||

排除：n000001（EXPANSION_LIMIT、N≥4）；root（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp00.Tile2D(L1,L2,8,8)+comp01.Tile2D(L1,L2,8,16)+comp01.Parallelize(L0)`，归档结果 `BIND_FAILED`，子节点 无。

#### 第 27 步 · q028 · 选 n000007

决胜依据为最高分。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000007|0.44320087|1|1|1.14818759|2|1.41421356|0|0|1.2550921|✓|
|n000006|0.44320087|1|1|1.14818759|1|1|1|0.35|1.24138846||
|n000005|0.210330604|2|2|0.907721993|1|1|0|0|1.1180526||
|n000004|0.134306145|2|2|0.907721993|1|1|0|0|1.04202814||
|n000008|0|1|3|0.970395629|1|1|0|0|0.970395629||
|n000003|-0.16017297|2|3|0.855808502|1|1|0|0|0.695635533||
|n000002|0.00629804571|2|2|0.907721993|7|2.64575131|0|0|0.34938471||

排除：n000001（EXPANSION_LIMIT、N≥4）；root（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp00.Fuse(comp01,L0)+comp01.Tile2D(L1,L2,4,8)`，归档结果 `CONFIRMED`，子节点 n000009。

#### 第 28 步 · q029 · 选 n000009

决胜依据为最高分。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000009|0|0|0|1.82543269|1|1|0|0|1.82543269|✓|
|n000008|0|1|3|0.975734816|1|1|0|0|0.975734816||
|n000004|-0.0804604325|2|2|0.912716346|1|1|0|0|0.832255913||
|n000005|-0.101366319|2|2|0.912716346|1|1|0|0|0.811350027||
|n000006|-0.140779647|1|1|1.154505|1|1|1|0.35|0.663725357||
|n000003|-0.273090408|2|3|0.860517223|1|1|0|0|0.587426815||
|n000007|-0.140779647|2|2|0.912716346|2|1.41421356|0|0|0.50460827||
|n000002|-0.115544989|2|2|0.912716346|7|2.64575131|0|0|0.229429363||

排除：n000001（EXPANSION_LIMIT、N≥4）；root（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp00.Fuse(comp01,L0)+comp00.Tile2D(L1,L2,10,10)+comp00.Parallelize(L2)+comp00.Skew(L1,L2)+comp01.Tile2D(L1,L2,10,10)+comp01.Parallelize(L2)+comp01.Skew(L1,L2)`，归档结果 `BIND_FAILED`，子节点 无。

#### 第 29 步 · q030 · 选 n000009

决胜依据为最高分。

|节点|Q|N|N_skel|U|ELF命中数|D|h|线性扣分|最终分数|选中|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|n000009|0|1|1|1.16056811|1|1|0|0|1.16056811|✓|
|n000008|0|1|3|0.980859074|1|1|0|0|0.980859074||
|n000004|-0.0804604325|2|2|0.91750965|1|1|0|0|0.837049217||
|n000005|-0.101366319|2|2|0.91750965|1|1|0|0|0.816143331||
|n000006|-0.140779647|1|1|1.16056811|1|1|1|0.35|0.66978846||
|n000003|-0.273090408|2|3|0.865036394|1|1|0|0|0.591945985||
|n000007|-0.140779647|2|2|0.91750965|2|1.41421356|0|0|0.507997648||
|n000002|-0.115544989|2|2|0.91750965|7|2.64575131|0|0|0.231241062||

排除：n000001（EXPANSION_LIMIT、N≥4）；root（EXPANSION_LIMIT、N≥4）。

所提完整 schedule 为 `comp00.Parallelize(L0)`，归档结果 `CONFIRMED`，子节点 n000010。

共核对 82 个实际候选分数，11 轮只有一项候选，0 轮最高分相等需按哈希决胜。

## P3　3mm 两个 seed 的冠军来自哪条边

C/3mm-MEDIUM 的两个冠军都是深度 1 的节点。两次搜索都先扩展了旁支，再回到 root，分别由第 11 和第 18 个优化提案一次生成完整冠军。以下用 p 表示逻辑优化提案，用 q 表示 HTTP 回执。q001 为初始化。seed 23 的 p010 有两份请求回执 q011、q012，因此 p018 对应 q020。节点号仅在各自运行内有效。

| seed | 唯一冠军边 | 完整提案返回（UTC，2026-11-30） | 搜索配对加速 | 独立确认（11 个配对块） | 三档终验 / Unscheduled 1T | 三档终验 / Unscheduled under 4T profile (actual 1T) |
|---|---|---|---:|---:|---:|---:|
| 11 | root → n000004，p011/q012，宏边，6 项 ADD | 14:41:54.686 | 5.0418× | 4.9717× | **4.9975×** | 5.0059× |
| 23 | root → n000013，p018/q020，宏边，9 项 ADD | 14:53:41.857 | 8.3428× | 8.3548× | **8.1659×** | 8.1594× |

两行分别核对了树的 global_best、summary 中的 selected_node / selected_folder、搜索测量产物、最终确认和三臂复核所用 ELF。三档终验最后两列分别采用单线程和 **Unscheduled under 4T profile (actual 1T)** 的独立配对块，冠军实用 4 线程。搜索、最终确认及三臂复核各有独立配对样本。

两条祖先路径的起点均为未调度 root。按归档 cpilot.py 的构造顺序，自最后一个基线计时块结束至初始化 HTTP 发起可界定 root 的创建区间（2026-11-30 UTC）：s11 14:41:07.509–14:41:08.151；s23 14:51:42.598–14:51:43.213。归档未给出赋值瞬间的时间戳。

### P3 的四层证据

| 案例 | ① 精确匹配的评分 / 选父 | ② 多候选 / 全部（比例） | 仅一候选 | 多候选中最高分平局 | ③ 多候选中建子 / 选父 | 新测且严格胜亲代 / 双方可比的新测子 | 多候选中新全局纪录 | ④ 三档终验 C / 同种子 B′ | C 相对 B′ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3mm / s11 | 107 / 29 | 28/29（96.6%） | 1 | 3 | 12/28 | 1/7 | 1 | 4.998× / 4.064× | 1.230× |
| 3mm / s23 | 259 / 28 | 27/28（96.4%） | 1 | 4 | 17/27 | 2/4 | 2 | 8.166× / 6.290× | 1.298× |

全部选择轮次（包括只有一个父节点的轮次）的后继与纪录如下。

| 案例 | 新子 / 有确认奖励子 | 有奖励子但父奖励缺失 | 严格胜父 / 可比（含缓存） | 严格胜父 / 可比（仅新测） | 首个有效纪录 | 随后刷新全局纪录的提案 |
| --- | --- | --- | --- | --- | --- | --- |
| 3mm / s11 | 13 / 13 | 3 | 3/10 | 1/7 | p001 | p011 |
| 3mm / s23 | 18 / 14 | 8 | 3/6 | 2/4 | p001 | p004、p018 |

s11 的冠军 p011 和 s23 的冠军 p018 都在多候选轮次从 root 发出，均刷新了当时的全局纪录。两个 root 的搜索奖励均为缺失，故这些冠军可计作“全局改善”，不计入严格父子对比的分子或分母。两例显示实际选中的根产生了赢家；未被选父节点在同一步会产生什么提案，归档无法回答。

### seed 11：先试两个旁支，再从 root 合并并行和分块

**冠军的完整动作**（root 的动作为空，按提交顺序）：

```text
comp00.Parallelize(L0)
comp02.Parallelize(L0)
comp04.Parallelize(L0)
comp01.Tile2D(L1,L2,16,32)
comp03.Tile2D(L1,L2,16,32)
comp05.Tile2D(L1,L2,16,32)
```

p001 从 root 生成三段外层并行 n000001；p004 从 root 生成只并行第一段的 n000002。p005 在 n000002 解析失败。p006 切到同胞 n000001，生成去掉并行、改为三段 16×32 分块的 n000003。p007–009 又在 n000001 尝试；p010 从其子节点 n000003 发出互换加倾斜的提案，绑定失败。**p011 随后回到 root**。其实际提示列出的 Top-2 恰是 n000001（三段并行）和 n000003（三段分块）；完整回复同时包含两组动作。冠军与 n000001、n000002 同为 root 的子节点。n000003 是 n000001 的子节点。提示可证两组动作同时可见，归因给某一提示或动作仍需消融。

**root 为何胜出。** p010 后已有 10 次提案和 3 个非根骨架。root 达到常规节点上限 4；三个家族均已有扩展，root 的 N=4 低于额外根访问上限 12，家族数低于 6，因此重入候选集。n000001 已到节点上限，其余候选为 n000002、n000003。root 的 Q=0.837265，骨架访问数 Vₛ=4，探索项 0.585283。它本身不是重复 ELF，先前 p002 重复了 p001 的产物，使 root 的 duplicate_hits=1，扣 0.35 后得 **1.072548**。n000002、n000003 均为 N=1、Vₛ=1、Q=0、得分 0.979366，落后 0.093182。两者同分时哈希让 n000002 排前；冠军父节点的胜出无需破同分。

q012 自 14:41:52.199 发起，14:41:54.686 返回；p011 搜索原始时序含预热的首尾为 14:42:00.383–14:42:00.503。归档未给节点入树单独打点，按“最后一条搜索测量结束到 q013 发起”将其限定在 **14:42:00.503–14:42:00.575**。该提案实际完成一次新构建、验证与搜索测量（B/V/E 各 1），产物为 `3bf710b17a974b461067b958d6e3e506f0eeed55fe26865067b09d0ac008aeb1`。之后 p012 才扩展 n000004，p013 从其子节点 n000005 生成动作顺序不同但复用 p011 测量的 n000006。这次同 ELF 命中发生在冠军生成之后。最终确认原始时序为 14:43:35.834–14:43:36.224 UTC。

### seed 23：先在已有旁支试更改块大小，再从 root 生成含反转的冠军

**冠军的完整动作**（root 的动作为空，按提交顺序）：

```text
comp00.Parallelize(L0)
comp02.Parallelize(L0)
comp04.Parallelize(L0)
comp01.Tile2D(L1,L2,16,32)
comp03.Tile2D(L1,L2,16,32)
comp05.Tile2D(L1,L2,16,32)
comp01.Reverse(L1)
comp03.Reverse(L1)
comp05.Reverse(L1)
```

p004 从 root 生成 n000003（三段并行加 4×8 分块）；p005、p006、p007 分别访问不同 root 子节点 n000003、n000002、n000001。p008 回到 root，生成三段并行、8×16 分块及 L1 反转的 n000006，p009 扩展它时绑定失败。p011 从 root 生成 n000007，p012 和 p013 在该节点生成 n000008 和 n000009；p014 在 n000009 生成 n000010。p015 回 root 生成 n000011。**p016–017 又回到 n000007 的子节点 n000009**，先生成 n000012，再遭遇绑定失败；**p018 从 root 生成冠军 n000013**。提示的 Top-2 为 n000003 和 n000006，后者的 8×16 分块在冠军中变为 16×32。n000006 与冠军是同胞；这次完整提案相对空 root 记录九项 ADD，而不是从 n000006 沿一条调参边生成。p019 才扩展冠军得到噪声未确认的 n000014；p028 在 n000017 下复用的是 p008 的测量。

**root 为何胜出。** p017 后有 17 次提案、5 个非根骨架，均已有扩展。root 累积 N=8，处于常规扩展上限状态，但满足家族数 <6、N<12 的根节点重入条件。13 个节点参与排名。root 的 Q=0.712232，Vₛ=8，探索项 0.471525，重复命中扣分为 0，得 **1.183757**。次名为刚扩展的旁支 n000009（N=3、Vₛ=4、Q=0.442969、探索项 0.694067，合计 1.137035），相差 0.046722；第三名 n000007 扣除一次重复命中的 0.35 后为 1.120266。n000005 和 n000008 分别与 p003、p004 的产物相同，同 ELF 次数均为 2，探索项按 √2 折减后，最终得分分别为 0.694067 和 0.981559。首位没有同分。

q020 自 14:53:37.591 发起，14:53:41.857 返回；p018 搜索原始时序含预热为 14:53:50.400–14:53:50.510，节点入树窗口为 **14:53:50.510–14:53:50.607**（q021 发起前）。该提案实际完成一次新构建、验证与搜索测量（B/V/E 各 1），产物为 `e1a31d9254c8bb3f8c33ce7269abc70c74b9027095607d801772e8e634f1123a`。最终确认原始时序为 14:54:52.678–14:54:53.023 UTC。

**复核口径。** 从各次选择之前的 controller/history.jsonl 快照获取父节点的 Q（按测量身份去重的后代对数奖励均值）、N（节点扩展次数）、Vₛ（同骨架历史扩展次数）和重复记录。探索项为 √[ln(1+历史提案数)/(1+N+0.5Vₛ)]；对标记为重复产物的节点，再除以 √max(2, 同 ELF 次数)。最终分数为 Q + 探索项 − 0.35 × duplicate_hits。比较未饱和的候选，精确同分时依次比较 SHA-256(seed/node_id) 和节点号，取较大值。两个 seed 的全部 29+28 次重算均与回执 parent_id 相符。时间取自各自 q*.json 的 started_unix / finished_unix 和 times.jsonl 的 kernel_start_unix / kernel_end_unix，显示到毫秒。动作和祖先取自 p*/attempt.json、controller/state.json 的 edges 和 nodes，确认与三臂结果分别取自 summary.json 和 three-tier/result.json。

## 复算 P2/P3

在沙盒根目录运行下列命令。脚本只读归档和固定版本的比较函数，仅在标准输出给出 JSON。示例将输出保存在临时文件。

```sh
python3 -I -B scripts/recompute_ucb_audit.py --archive pilot-c9i-multiseed > /tmp/ucb-p2-p3-replay.json
cmp /tmp/ucb-p2-p3-replay.json reports/ucb-recompute-p2-p3.json
```

每轮使用**选父前**的带哈希快照，独立重建前沿和排名，再与冻结选择器实际返回的每一项分数、决胜键及归档父节点逐项核对。后一个快照仅用于确认这一步产生的边、子奖励和全局纪录。三个案例共 86 轮、448 个候选分数。JSON 的 `rounds[].frontier` 记录所有实际竞争者，`excluded` 给出排除原因，`effect` 记录收益是否可比以及是否刷新纪录；`all_rounds` 和 `competitive_only` 分别保留全体和多候选分母。[复算脚本](../scripts/recompute_ucb_audit.py) · [机器可读结果](ucb-recompute-p2-p3.json)

## 数据与分支复核

v1.2 草稿及其 231 项测试记录保存在本地分支 `exp/m3-v1.2-draft`，提交 `b7077a6724fbcda5cd649707480822c863d6b791`。首版报告基于 `212669d` 的实验归档；本次补审以原沙盒分支的 `642d544` 为基线。冻结仓库状态、6 份回执和 1,477 个封存文件均已核对，Pilot 的 12,988 项文件与符号链接清单与原归档逐字节一致。三项审计均未产生新模型请求、编译、验对或测速。
