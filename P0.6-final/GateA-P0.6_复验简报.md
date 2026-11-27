# GateA-P0.6 复验简报

**Gate A 最终结论为 HOLD。** B 通过离线门槛。在 seed 11、每题 T=10 的正式验收中，只有 gemm-LARGE 产生经过原生合法性检查、编译、独立数值验对、交错测速和 GC 的新候选。两题均须成功的条件未达到。模型服务已关闭，P1 保持停机。[离线门控](evidence/gate.json) · [停机与磁盘实测](evidence/shutdown.json)

|B 臂正式闭环|计入预算 T|新候选编译 / 验对 / 测速|进程完整墙钟|终验选中|
|---|---:|---:|---:|---|
|gemm-LARGE|10|3 / 3 / 3|123.0 s|未调度|
|cholesky-LARGE|10|0 / 0 / 0|93.0 s|未调度|

GEMM 的 p001、p002、p009 各完成一次预热与 3 个交错计时块，配对加速比分别为 0.9983×、0.4473×、0.9728×。最终 7 块确认选中未调度；Cholesky 的 5 块确认比较的是未调度基线自身。两次自对照读数均不计入新模型候选。两个进程由独立 watchdog 监督，各运行到 T=10；模型请求合计 23，截断、旧硬件表述和早停尝试均为 0。计时的单线程均落在 CPU 23，两个正式运行 GC 后的临时 .cpp/.o/.so 均为 0。[GEMM 逐候选及计时](formal/P06F-gemm-LARGE-s11) · [Cholesky 逐候选](formal/P06F-cholesky-LARGE-s11) · [GEMM 审计](evidence/gemm-formal-audit.json) · [Cholesky 审计](evidence/cholesky-formal-audit.json) · [进程墙钟](evidence/session-05.json)

Cholesky 收到 11 个提案，其中 1 个全文重复。计入预算的 10 条中，8 条 Tile2D 指向不同计算的兄弟循环，1 条 Interchange 的计算作用范围不一致。这 9 条在 V-G 绑定阶段被拒。另 1 条 Unroll 提交了原生合法性检查，结果为 false。[逐条失效位置及原始回执](evidence/cholesky-formal-diagnostic.md)

六臂离线比较中，B 和 A 的未见原生合法提案分别为 16/48 和 8/48。再按同上下文的两个种子去重后为 15/48 和 7/48，两种口径的差均为 +16.7 个百分点，按上下文聚类的 95% CI 均为 [+4.2, +29.2]。B 的决策合规有效提案 12/48，A 为 0/48。原生合法二元指标对应的上下文级精确 McNemar p=0.109；其终点与提案数的 Bootstrap 不同。在 8 个原 P0 成功上下文 × 2 种子上，B 的合规 Model Retention 为 8/16，R 为 2/16。判定出的异常提前 STOP 与 STOP_UNJUDGED 均为 0；另有 C 的 3 个截断回复含 STOP 字样。[原始分母](evidence/funnel.csv) · [全部配对比较](evidence/paired-contrasts.csv)

C 臂 45/48、D 臂 1/48 个逻辑请求最终截断。C 的 45 个在两次尝试中均未写到约定的 Decision 分隔行。两臂共用同一外层约束，D 增加配对示例。A、B 的最终截断均为 0/48。关于动态循环角色，A 有一条裸操作缺少 compID 而解析失败，C 有一条裸操作落在截断回复里；其余臂在调度块里均未观察到角色标记。没有可比较的已解析 @role 调度，因而无法由此估计角色误绑定率。[截断原文对照](evidence/C-truncation-diagnostic.md) · [角色与重复诊断](evidence/role-stop-examples.csv)

首次 vLLM 启动遇到 IPC 临时路径过长，改用项目短路径后恢复。两次预检未达标的外层约束都保留了回执。正式面板使用显式 xgrammar、禁止后端回退，保留自由多行推理和任意调度正文；C/D 屏蔽绕过语法结束检查的附加 EOS，主 EOS 保留。全部 288 个正式逻辑请求只采样一次面板。统计结果的 JSON 序列化异常仅重算了已归档判定账本；正式闭环在相同配置重新启动的服务上完成。[历次探针回执](interface/probe) · [通过的实机探针](interface/probe-status.json) · [原始面板账本](interface/requests.jsonl)


**B 为门控记录中的胜出臂。**

- **B** 门控记录为通过，合规有效提案 12 条，配对 95% CI 下界 +12.50 个百分点。
- **C** 决策合规有效率较 A 的提升不足 10 个百分点；决策合规有效率差的 95% CI 下界未高于 0；新颖原生合法率较 A 的提升不足 10 个百分点；新颖原生合法率差的 95% CI 下界未高于 0；跨 seed 去重的新颖原生合法率较 A 的提升不足 10 个百分点；跨 seed 去重的新颖原生合法率差的 95% CI 下界未高于 0；有效保留分子为零或低于同配对 R。
- **D** 新颖原生合法率差的 95% CI 下界未高于 0；跨 seed 去重的新颖原生合法率差的 95% CI 下界未高于 0。

[`evidence/gate.json`](evidence/gate.json) · [`evidence/gate-policy.json`](evidence/gate-policy.json) · [`evidence/preflight.json`](evidence/preflight.json)

## 底层复核与历史 41 条回放

原生测试报告记录 21 例，篡改负测 7 例，可执行检查 8 例。报告状态为「通过」。原生案例结果包括接受 15、要求重绑 5、原生非法 1。

[`vg/native-test-summary.json`](vg/native-test-summary.json) · [`vg/tamper-tests.json`](vg/tamper-tests.json) · [`vg/native-tests.log`](vg/native-tests.log) · [`vg/坐标核对说明.md`](vg/%E5%9D%90%E6%A0%87%E6%A0%B8%E5%AF%B9%E8%AF%B4%E6%98%8E.md) · [`evidence/semantics-tests.log`](evidence/semantics-tests.log) · [`interface/unit-tests.log`](interface/unit-tests.log)

| 批次 | 已入账 | 解析 | 绑定 | 规范式一致 | 原生合法 | 编成 | 验对有效 | 独立审计条数 | 实际结果 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| attempt-01 | 41 | 41 | 37 | 37 | 37 | 37 | 37 | 41 | `VALID` 37、`rebind_required` 4 |
| attempt-02 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | `VALID` 41 |

预检记录列明严格接口回归 41/41，同规范式且原生合法 41/41，独立重编译并验对 41/41。

[`replay/inventory.json`](replay/inventory.json) · [`replay/attempt-01/summary.json`](replay/attempt-01/summary.json) · [`replay/attempt-01/audit.json`](replay/attempt-01/audit.json) · [`replay/attempt-01/ledger.csv`](replay/attempt-01/ledger.csv) · [`replay/attempt-02/summary.json`](replay/attempt-02/summary.json) · [`replay/attempt-02/audit.json`](replay/attempt-02/audit.json) · [`replay/attempt-02/ledger.csv`](replay/attempt-02/ledger.csv) · [`evidence/preflight.json`](evidence/preflight.json)

## 六臂接口与配对统计

冻结计划含 24 个历史语境，分层为 初始 4、先前合法 8、先前失败 8、多步且树变化 4。每臂使用 seed 11、23，共有 288 个预定逻辑请求。

| 臂 | 完成/逻辑 | 解析/完成 | 绑定/解析 | 原生合法/绑定 | 新颖原生合法/逻辑 | 决策合规且有效/逻辑 | 有效保留/成功历史子集 | 原样复现/成功历史子集 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | 39/48 (81.2%) | 19/39 (48.7%) | 10/19 (52.6%) | 9/10 (90.0%) | 8/48 (16.7%) | 0/48 (0.0%) | 0/16 (0.0%) | 0/16 (0.0%) |
| B | 48/48 (100.0%) | 41/48 (85.4%) | 27/41 (65.9%) | 16/27 (59.3%) | 16/48 (33.3%) | 12/48 (25.0%) | 8/16 (50.0%) | 0/16 (0.0%) |
| C | 3/48 (6.2%) | 0/3 (0.0%) | 0/0 | 0/0 | 0/48 (0.0%) | 0/48 (0.0%) | 0/16 (0.0%) | 0/16 (0.0%) |
| D | 46/48 (95.8%) | 38/46 (82.6%) | 26/38 (68.4%) | 14/26 (53.8%) | 14/48 (29.2%) | 12/48 (25.0%) | 7/16 (43.8%) | 1/16 (6.2%) |
| R | 32/48 (66.7%) | 19/32 (59.4%) | 7/19 (36.8%) | 5/7 (71.4%) | 4/48 (8.3%) | 4/48 (8.3%) | 2/16 (12.5%) | 0/16 (0.0%) |
| R' | 46/48 (95.8%) | 24/46 (52.2%) | 13/24 (54.2%) | 12/13 (92.3%) | 9/48 (18.8%) | 9/48 (18.8%) | 2/16 (12.5%) | 0/16 (0.0%) |

保留率的分母是同臂对原 P0 候选成功语境发出的逻辑请求数。原样复现使用同一历史子集。

[`interface/preregistration.json`](interface/preregistration.json) · [`interface/prompts`](interface/prompts) · [`interface/http`](interface/http) · [`interface/requests.jsonl`](interface/requests.jsonl) · [`interface/stage-counts.json`](interface/stage-counts.json) · [`evidence/funnel.csv`](evidence/funnel.csv)

| 相对 A | 有效率差与 95% CI（百分点） | 新颖原生合法率差与 95% CI（百分点） | 原生合法不一致配对 10/01 | McNemar p（语境） | p（seed 11） | p（seed 23） |
| --- | --- | --- | --- | --- | --- | --- |
| B | +25.00 [+12.50, +37.50] | +16.67 [+4.17, +29.17] | 8/2 | 0.1094 | 0.4531 | 0.2188 |
| C | +0.00 [+0.00, +0.00] | -16.67 [-29.17, -6.25] | 0/7 | 0.0156 | 0.0625 | 0.1250 |
| D | +25.00 [+14.58, +37.50] | +12.50 [-2.08, +27.08] | 8/4 | 0.3877 | 0.7266 | 0.3750 |

配对 Bootstrap 按 workload 分层，以语境为重采样单位，同一语境的两个 seed 一起进入样本。策略记录 50000 次重采样。语境层 McNemar 用两个 seed 中至少一次原生合法定义配对结果，另列两个 seed 的精确双侧检验。各对比为小样本探索性结果。

| 臂 | 去重新颖原生合法/逻辑 | 去重决策合规有效/逻辑 | 去重新颖原生合法率较 A 差与 95% CI（百分点） |
| --- | --- | --- | --- |
| A | 7/48 (14.6%) | 0/48 (0.0%) | — |
| B | 15/48 (31.2%) | 11/48 (22.9%) | +16.67 [+4.17, +29.17] |
| C | 0/48 (0.0%) | 0/48 (0.0%) | -14.58 [-25.00, -6.25] |
| D | 14/48 (29.2%) | 12/48 (25.0%) | +14.58 [+0.00, +29.17] |
| R | 4/48 (8.3%) | 4/48 (8.3%) | — |
| R' | 9/48 (18.8%) | 9/48 (18.8%) | — |

同臂同语境内，两个 seed 产生的相同规范式计一次，分母保留全部逻辑请求。

[`evidence/paired-contrasts.csv`](evidence/paired-contrasts.csv) · [`evidence/context-counts.csv`](evidence/context-counts.csv) · [`evidence/gate-policy.json`](evidence/gate-policy.json)

| 臂 | 仅 L | 仅 L 且已绑定 | 仅 role | 混合 | 原文含 role | 首个未解引用为 role | 同回复 L 已解 | 配对他臂仅 L 合法 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | 19 | 10 | 0 | 0 | 1 | 0 | 0 | 0 |
| B | 41 | 27 | 0 | 0 | 0 | 0 | 0 | 0 |
| C | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| D | 38 | 26 | 0 | 0 | 0 | 0 | 0 | 0 |
| R | 19 | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| R' | 24 | 13 | 0 | 0 | 0 | 0 | 0 | 0 |

| 臂 | 文本重复 | AST 重复 | 任一重复 | 有见证异常 STOP | STOP 未判定 |
| --- | --- | --- | --- | --- | --- |
| A | 2 | 1 | 2 | 0 | 0 |
| B | 3 | 0 | 3 | 0 | 0 |
| C | 0 | 0 | 0 | 0 | 0 |
| D | 3 | 0 | 3 | 0 | 0 |
| R | 1 | 1 | 1 | 0 | 0 |
| R' | 4 | 3 | 4 | 0 | 0 |

异常 STOP 由同源、相对于当时历史未见过的原生合法后续见证支持。逐条复核可从示例链接查看配对和见证路径。

[`evidence/role-stop-duplicates.csv`](evidence/role-stop-duplicates.csv) · [`evidence/role-stop-examples.csv`](evidence/role-stop-examples.csv) · [`interface/judgments`](interface/judgments)

## 真实端点与正式闭环

端点 `http://127.0.0.1:17604/v1`，模型 `p0-qwen`，传输探针状态为「通过」。

| 检查 | 探针记录 |
| --- | --- |
| server_version | 通过 |
| server_schema | 通过 |
| models | 通过 |
| control_violates | 通过 |
| guided_obeys | 通过 |
| unsupported_regex_is_rejected | 通过 |
| arbitrary_syntax_returned | 通过 |
| regex_body_is_unrestricted | 通过 |
| service_log | 通过 |

[`interface/probe-status.json`](interface/probe-status.json) · [`interface/probe/20261127-194117`](interface/probe/20261127-194117) · [`evidence/model-04.log`](evidence/model-04.log)

| 臂 | 逻辑请求 | HTTP 尝试 | HTTP 截断 | 最终仍截断 | 输入 token | 输出 token | 回复含旧硬件引用 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 48 | 48 | 0 | 0 | 168434 | 3604 | 0 |
| B | 48 | 48 | 0 | 0 | 191042 | 3778 | 0 |
| C | 48 | 93 | 90 | 45 | 327135 | 57884 | 0 |
| D | 48 | 49 | 2 | 1 | 194960 | 5286 | 0 |
| R | 48 | 49 | 1 | 0 | 153073 | 15150 | 0 |
| R' | 48 | 48 | 0 | 0 | 166274 | 5262 | 0 |
| 合计 | 288 | 335 | 93 | 46 | 1200918 | 90964 | 0 |

传输审计记录 335 个不同的服务请求 ID。

本次 P0.6-final 审计在 335 次实际 HTTP 回复中匹配到 0 次旧硬件文本（0/335）。所发系统消息命中 0 次，用户消息命中 0 次。

[`evidence/transport-audit.json`](evidence/transport-audit.json) · [`interface/http`](interface/http)

P0.5 原始闭环的历史台账记录旧硬件说法 0/44。P0.6-final 本次观测使用自己的实际 HTTP 回复分母。

[`../P0.5/evidence/request-metrics.csv`](../P0.5/evidence/request-metrics.csv) · [`../P0.5/GateA-P0.5_复验简报.md`](../P0.5/GateA-P0.5_%E5%A4%8D%E9%AA%8C%E7%AE%80%E6%8A%A5.md)

| 会话 | 阶段 | 记录结果 | 服务退出码 | 结束后端口仍开放 |
| --- | --- | --- | --- | --- |
| [`evidence/session-01.json`](evidence/session-01.json) | service | RuntimeError('service exited during startup') | 1 | 否 |
| [`evidence/session-02.json`](evidence/session-02.json) | probe | RuntimeError('probe exited 1') | 0 | 否 |
| [`evidence/session-03.json`](evidence/session-03.json) | probe | RuntimeError('probe exited 1') | 0 | 否 |
| [`evidence/session-04.json`](evidence/session-04.json) | analysis | RuntimeError('analysis exited 1') | 0 | 否 |
| [`evidence/session-05.json`](evidence/session-05.json) | formal | 两条正式驱动完成 | 0 | 否 |

| 实例 | 状态 | 驱动退出码 | 停止原因 | T | P | Q | B | V | E | 终验中位毫秒 | 终验配对加速比 | 记录 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gemm-LARGE | 已完成 | 0 | T10 | 10 | 10 | 11 | 3 | 3 | 3 | 635.246038 | 0.9946774142026468 | [`formal/P06F-gemm-LARGE-s11/summary.json`](formal/P06F-gemm-LARGE-s11/summary.json) · [`formal/P06F-gemm-LARGE-s11/http.jsonl`](formal/P06F-gemm-LARGE-s11/http.jsonl) · [`formal/P06F-gemm-LARGE-s11/confirmation/result.json`](formal/P06F-gemm-LARGE-s11/confirmation/result.json) · [`formal/P06F-gemm-LARGE-s11/q001.json.zst`](formal/P06F-gemm-LARGE-s11/q001.json.zst) |
| cholesky-LARGE | 已完成 | 0 | T10 | 10 | 11 | 12 | 0 | 0 | 0 | 1376.713037 | 0.9984660549631726 | [`formal/P06F-cholesky-LARGE-s11/summary.json`](formal/P06F-cholesky-LARGE-s11/summary.json) · [`formal/P06F-cholesky-LARGE-s11/http.jsonl`](formal/P06F-cholesky-LARGE-s11/http.jsonl) · [`formal/P06F-cholesky-LARGE-s11/confirmation/result.json`](formal/P06F-cholesky-LARGE-s11/confirmation/result.json) · [`formal/P06F-cholesky-LARGE-s11/q001.json.zst`](formal/P06F-cholesky-LARGE-s11/q001.json.zst) |

[`evidence/formal-watchdog.jsonl`](evidence/formal-watchdog.jsonl) · [`evidence/watchdog-jobs.json`](evidence/watchdog-jobs.json) · [`evidence/gate.json`](evidence/gate.json)

## 冻结环境与三档资源

冻结复核状态为「通过」。reference 版本为 `0344d337125541272edd068a3a05949ed0f39cd1`，模型修订为 `c03e6d358207e414f1eca0bb1891e29f1db0e242`。

| 指纹组 | 已核条目 | 变化条目 |
| --- | --- | --- |
| P05-before | 483 | 0 |
| P05-data-before | 133 | 0 |
| reference-before | 4 | 0 |
| frozen-stack | 21 | 0 |
| arm-inputs | 7 | 0 |

CPU 为 Intel(R) Xeon(R) Gold 6430，核绑定 `[23, 85, 89, 94]`，线程数 4，SIMD 32 字节。M4 模式为 `StaticOnly`，perf 计数器不可用。

冻结 QA 记录 24 项正例通过、15 项负例被拒。

[`evidence/freeze-audit.json`](evidence/freeze-audit.json) · [`evidence/frozen-stack.sha256`](evidence/frozen-stack.sha256) · [`evidence/arm-inputs.sha256`](evidence/arm-inputs.sha256) · [`../target_profile.yaml`](../target_profile.yaml) · [`../P0.5/execution_profile.yaml`](../P0.5/execution_profile.yaml) · [`../P0.5/verify/qa.json`](../P0.5/verify/qa.json) · [`../P0.5/config/review.yaml`](../P0.5/config/review.yaml) · [`../perf_capability_report.md`](../perf_capability_report.md)

资源校准记录 288 个逻辑请求和 335 次 HTTP 尝试，服务窗口 274.1 秒，逻辑吞吐 1.051 请求/秒。

正式轨迹校准 E/T 为 15.0%。

| 阶段 | 压力（小时） | 现实（小时） | 乐观（小时） | 数据盘现实（GiB） | 系统盘现实（GiB） |
| --- | --- | --- | --- | --- | --- |
| P1 Batch 1 | 2.32–7.51 | 3.01–9.60 | 5.08–14.48 | 1.43–1.99 | 0.21–0.60 |
| P1 full | 7.62–32.15 | 10.01–43.78 | 17.18–70.94 | 1.47–2.07 | 0.46–1.58 |
| P2-M2 3000 A | 3.49–46.92 | 4.93–64.53 | 9.24–105.61 | 1.48–2.08 | 0.31–0.98 |
| P3 T30 | 7.96–44.52 | 10.51–61.50 | 18.17–101.13 | 1.47–2.06 | 0.39–1.30 |
| P3 total k=2 | 10.72–65.40 | 14.33–92.95 | 25.15–157.22 | 1.48–2.08 | 0.50–1.74 |
| P3 total k=3 | 11.97–75.59 | 16.11–108.42 | 28.52–185.02 | 1.48–2.09 | 0.55–1.96 |
| P3 total k=4 | 13.23–85.78 | 17.89–123.89 | 31.88–212.81 | 1.49–2.10 | 0.61–2.18 |

[`resource_plan.md`](resource_plan.md) · [`resources/stage-estimates.csv`](resources/stage-estimates.csv) · [`resources/calibration.json`](resources/calibration.json) · [`../P0.5/resources/measured-inputs.csv`](../P0.5/resources/measured-inputs.csv)

## 18 项验收表

| 验收项 | 状态 | 可复核证据 |
| --- | --- | --- |
| 01 Snapshot 身份与绑定 | 通过，身份、归属、边界与父子核对 | [7 类篡改](vg/tamper-tests.json) · [`vg/native-test-summary.json`](vg/native-test-summary.json) · [`vg/tamper-tests.json`](vg/tamper-tests.json) · [`vg/坐标核对说明.md`](vg/%E5%9D%90%E6%A0%87%E6%A0%B8%E5%AF%B9%E8%AF%B4%E6%98%8E.md) |
| 02 八类操作与组合 | 通过，21 个原生用例、10 个常量轴用例、8 次真实编译执行 | [常量轴专项](vg/native-elision-summary.json) · [`vg/native-test-summary.json`](vg/native-test-summary.json) · [`vg/tamper-tests.json`](vg/tamper-tests.json) · [`vg/坐标核对说明.md`](vg/%E5%9D%90%E6%A0%87%E6%A0%B8%E5%AF%B9%E8%AF%B4%E6%98%8E.md) |
| 03 截断重试同 seed | 通过，47 次 length 重试均复用逻辑 seed | [335 次 HTTP 审计](evidence/transport-audit.json) · [`evidence/semantics-tests.log`](evidence/semantics-tests.log) · [`vg/test_semantics.py`](vg/test_semantics.py) · [`vg/semantics.py`](vg/semantics.py)。test_logical_retry 覆盖 opt/init 各自两档预算、同 seed 和 HTTP ID |
| 04 四类决策 | 通过，四种决策的合法与非法边界均已测 | [测试日志](evidence/semantics-tests.log) · [`evidence/semantics-tests.log`](evidence/semantics-tests.log) · [`vg/test_semantics.py`](vg/test_semantics.py)。test_actions_and_decisions 覆盖 NEW_SKELETON、STRUCTURAL_MUTATE、TUNE_PARAMETERS、STOP |
| 05 六臂原始 HTTP 请求与响应 | 通过，288 个逻辑、335 个 HTTP | [原始收发回执](interface/http) · [`interface/requests.jsonl`](interface/requests.jsonl) · [`interface/preregistration.json`](interface/preregistration.json) · [`interface/http/`](interface/http) · [`interface/probe-status.json`](interface/probe-status.json)。首次尝试回执 288/288；逐请求台账引用每次尝试。[`evidence/transport-audit.json`](evidence/transport-audit.json) |
| 06 24 × 2 配对与 role | 完成，24 个上下文、每题 6 个、2 种子；角色诊断受样本限制 | [角色样例](evidence/role-stop-examples.csv) · [`interface/preregistration.json`](interface/preregistration.json) · [`interface/requests.jsonl`](interface/requests.jsonl) · [`interface/stage-counts.json`](interface/stage-counts.json) · [`evidence/role-stop-duplicates.csv`](evidence/role-stop-duplicates.csv) · [`evidence/role-stop-examples.csv`](evidence/role-stop-examples.csv) · [`interface/contexts/`](interface/contexts) · [`interface/unit-tests.log`](interface/unit-tests.log)。每臂 24 个历史语境 × seeds 11、23；查 role/L、混合与首个未解析引用 |
| 07 原始分母、McNemar、Bootstrap | 完成，原始分母、精确 McNemar、50,000 次聚类 Bootstrap | [配对统计](evidence/paired-contrasts.csv) · [`evidence/funnel.csv`](evidence/funnel.csv) · [`evidence/paired-contrasts.csv`](evidence/paired-contrasts.csv) · [`evidence/context-counts.csv`](evidence/context-counts.csv) · [`evidence/gate-policy.json`](evidence/gate-policy.json) · [`evidence/gate.json`](evidence/gate.json) · [`interface/requests.jsonl`](interface/requests.jsonl) |
| 08 历史 41 条接口回归 | 通过，41/41 同 DSL、同 canonical、原生合法 | [逐条重放](replay/attempt-02/ledger.csv) · [`replay/inventory.json`](replay/inventory.json) · [`evidence/preflight.json`](evidence/preflight.json) · [`replay/attempt-01/summary.json`](replay/attempt-01/summary.json) · [`replay/attempt-01/audit.json`](replay/attempt-01/audit.json) · [`replay/attempt-01/ledger.csv`](replay/attempt-01/ledger.csv) · [`replay/attempt-02/summary.json`](replay/attempt-02/summary.json) · [`replay/attempt-02/audit.json`](replay/attempt-02/audit.json) · [`replay/attempt-02/ledger.csv`](replay/attempt-02/ledger.csv)。attempt-01 已记 41/41，已审计 41；attempt-02 已记 41/41，已审计 41 |
| 09 STOP 与重复 | 完成，异常 STOP 0、STOP_UNJUDGED 0，重复独立计数 | [重复与 STOP](evidence/role-stop-duplicates.csv) · [`interface/requests.jsonl`](interface/requests.jsonl) · [`evidence/role-stop-duplicates.csv`](evidence/role-stop-duplicates.csv) · [`evidence/role-stop-examples.csv`](evidence/role-stop-examples.csv) · [`interface/judgments/`](interface/judgments) · [`interface/stage-counts.json`](interface/stage-counts.json)。使用逐条见证、文本/规范 AST 去重字段核对 |
| 10 历史 41 条独立编译验对重放 | 通过，41/41 新编并独立验对，产物哈希匹配历史 | [回放复核](replay/回放核验.md) · [`replay/inventory.json`](replay/inventory.json) · [`replay/fixture.log`](replay/fixture.log) · [`replay/attempt-01/summary.json`](replay/attempt-01/summary.json) · [`replay/attempt-01/audit.json`](replay/attempt-01/audit.json) · [`replay/attempt-01/ledger.csv`](replay/attempt-01/ledger.csv) · [`replay/attempt-02/summary.json`](replay/attempt-02/summary.json) · [`replay/attempt-02/audit.json`](replay/attempt-02/audit.json) · [`replay/attempt-02/ledger.csv`](replay/attempt-02/ledger.csv)。attempt-01 已记 41/41，已审计 41；attempt-02 已记 41/41，已审计 41 |
| 11 gemm-LARGE 正式轨迹 | 通过，T=10，E=3 | [已测速的 GEMM p001](formal/P06F-gemm-LARGE-s11/p001/candidate.json) · [`formal/P06F-gemm-LARGE-s11/summary.json`](formal/P06F-gemm-LARGE-s11/summary.json) · [`formal/P06F-gemm-LARGE-s11/http.jsonl`](formal/P06F-gemm-LARGE-s11/http.jsonl) · [`formal/P06F-gemm-LARGE-s11/confirmation/result.json`](formal/P06F-gemm-LARGE-s11/confirmation/result.json) · [`evidence/gate.json`](evidence/gate.json) · [`formal/P06F-gemm-LARGE-s11/`](formal/P06F-gemm-LARGE-s11) · [`formal/P06F-gemm-LARGE-s11/checkpoint.json`](formal/P06F-gemm-LARGE-s11/checkpoint.json) · [`formal/P06F-gemm-LARGE-s11/q001.json.zst`](formal/P06F-gemm-LARGE-s11/q001.json.zst) · [`formal/P06F-gemm-LARGE-s11/p001/candidate.json`](formal/P06F-gemm-LARGE-s11/p001/candidate.json)。摘要记录 T=10、E=3 |
| 12 cholesky-LARGE 正式轨迹 | 未通过，T=10，E=0 | [拒绝原因](evidence/cholesky-formal-diagnostic.md) · [`formal/P06F-cholesky-LARGE-s11/summary.json`](formal/P06F-cholesky-LARGE-s11/summary.json) · [`formal/P06F-cholesky-LARGE-s11/http.jsonl`](formal/P06F-cholesky-LARGE-s11/http.jsonl) · [`formal/P06F-cholesky-LARGE-s11/confirmation/result.json`](formal/P06F-cholesky-LARGE-s11/confirmation/result.json) · [`evidence/gate.json`](evidence/gate.json) · [`formal/P06F-cholesky-LARGE-s11/`](formal/P06F-cholesky-LARGE-s11) · [`formal/P06F-cholesky-LARGE-s11/checkpoint.json`](formal/P06F-cholesky-LARGE-s11/checkpoint.json) · [`formal/P06F-cholesky-LARGE-s11/q001.json.zst`](formal/P06F-cholesky-LARGE-s11/q001.json.zst) · [`formal/P06F-cholesky-LARGE-s11/p001/candidate.json`](formal/P06F-cholesky-LARGE-s11/p001/candidate.json)。摘要记录 T=10、E=0 |
| 13 真实模型 → 编译 → 验对 → 测速 | 部分通过，仅 GEMM 有新候选完成验对与交错测速 | [GEMM 审计](evidence/gemm-formal-audit.json) · [Cholesky 审计](evidence/cholesky-formal-audit.json) · [`formal/P06F-gemm-LARGE-s11/summary.json`](formal/P06F-gemm-LARGE-s11/summary.json) · [`formal/P06F-gemm-LARGE-s11/http.jsonl`](formal/P06F-gemm-LARGE-s11/http.jsonl) · [`formal/P06F-gemm-LARGE-s11/confirmation/result.json`](formal/P06F-gemm-LARGE-s11/confirmation/result.json) · [`formal/P06F-cholesky-LARGE-s11/summary.json`](formal/P06F-cholesky-LARGE-s11/summary.json) · [`formal/P06F-cholesky-LARGE-s11/http.jsonl`](formal/P06F-cholesky-LARGE-s11/http.jsonl) · [`formal/P06F-cholesky-LARGE-s11/confirmation/result.json`](formal/P06F-cholesky-LARGE-s11/confirmation/result.json) · [`evidence/gate.json`](evidence/gate.json) · [`evidence/formal-watchdog.jsonl`](evidence/formal-watchdog.jsonl) · [`formal/P06F-gemm-LARGE-s11/`](formal/P06F-gemm-LARGE-s11) · [`formal/P06F-gemm-LARGE-s11/checkpoint.json`](formal/P06F-gemm-LARGE-s11/checkpoint.json) · [`formal/P06F-gemm-LARGE-s11/q001.json.zst`](formal/P06F-gemm-LARGE-s11/q001.json.zst) · [`formal/P06F-gemm-LARGE-s11/p001/candidate.json`](formal/P06F-gemm-LARGE-s11/p001/candidate.json) · [`formal/P06F-cholesky-LARGE-s11/`](formal/P06F-cholesky-LARGE-s11) · [`formal/P06F-cholesky-LARGE-s11/checkpoint.json`](formal/P06F-cholesky-LARGE-s11/checkpoint.json) · [`formal/P06F-cholesky-LARGE-s11/q001.json.zst`](formal/P06F-cholesky-LARGE-s11/q001.json.zst) · [`formal/P06F-cholesky-LARGE-s11/p001/candidate.json`](formal/P06F-cholesky-LARGE-s11/p001/candidate.json)。候选编验测速覆盖情况见各轨迹回执 |
| 14 target / execution 两份 profile | 通过，4 线程与指定核组冻结 | [冻结核对](evidence/freeze-audit.json) · [`../target_profile.yaml`](../target_profile.yaml) · [`../P0.5/execution_profile.yaml`](../P0.5/execution_profile.yaml) · [`../execution_profile.yaml`](../execution_profile.yaml) · [`evidence/freeze-audit.json`](evidence/freeze-audit.json)。执行口径沿用 P0.5 |
| 15 编译器、模型与 prompt 哈希 | 通过，编译器、模型 4 个权重分片及各臂提示哈希复核 | [栈与模型](evidence/frozen-stack.sha256) · [`evidence/frozen-stack.sha256`](evidence/frozen-stack.sha256) · [`evidence/arm-inputs.sha256`](evidence/arm-inputs.sha256) · [`interface/SHA256SUMS.inputs`](interface/SHA256SUMS.inputs) · [`evidence/freeze-audit.json`](evidence/freeze-audit.json) · [`evidence/reference-before.sha256`](evidence/reference-before.sha256) · [`evidence/P05-before.sha256`](evidence/P05-before.sha256) |
| 16 24 个正例 + 15 个负例 | 通过，以冻结 QA 与产物哈希复核 24/24、15/15 | [冻结审计](evidence/freeze-audit.json) · [`../P0.5/verify/qa.json`](../P0.5/verify/qa.json) · [`../P0.5/verify/oracle-summary.csv`](../P0.5/verify/oracle-summary.csv) · [`../P0.5/verify/negative-controls.csv`](../P0.5/verify/negative-controls.csv) · [`evidence/freeze-audit.json`](evidence/freeze-audit.json)。P0.5 QA 原始记录 valid=24、negative_rejected=15 |
| 17 三档资源计划 | 完成，真实 E/T 3/20，三档条件预算 | [三档计划](resource_plan.md) · [`resource_plan.md`](resource_plan.md) · [`resources/stage-estimates.csv`](resources/stage-estimates.csv) · [`../P0.5/resources/measured-inputs.csv`](../P0.5/resources/measured-inputs.csv) · [`resources/calibration.json`](resources/calibration.json) |
| 18 M4 StaticOnly 与 perf 不可用 | 通过，StaticOnly 冻结，perf 不可用 | [冻结配置](../P0.5/config/review.yaml) · [`../P0.5/config/review.yaml`](../P0.5/config/review.yaml) · [`../perf_capability_report.md`](../perf_capability_report.md) · [`../analyses/P0/perf-raw.txt`](../analyses/P0/perf-raw.txt) · [`../target_profile.yaml`](../target_profile.yaml) · [`evidence/freeze-audit.json`](evidence/freeze-audit.json)。分别复核冻结配置、能力结论和原始权限拒绝记录 |

[`evidence/checklist.md`](evidence/checklist.md)
