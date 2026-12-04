# R3.1C-Audit：八算子结果只读根因审计

日期：2026-12-05。范围为五个本地封存证据包、八算子报告分支及历史 R3.0C 夹具。本轮没有连接云机、调用 LLM、编译或测速，没有修改实验代码、Prompt、阈值或原始归档。此报告不构成 R3.2 放行。

## 核心发现

| 审计项 | 原始证据支持的结论 | 限制 |
|---|---|---|
| FDTD / Seidel 拒收 | Seidel 四次 Unroll 的 native legality 为 true，随后坐标见证返回 rebind_required；应与真正 native legality=false 分开 | 未运行修复验证；其他 legality=false 的具体数学依赖原因不能由布尔值独立证明 |
| ATAX / Jacobi 重复退化 | 首次退化速度、保留状态及先前结果确实进入后续实际 wire；不能归为完全漏传反馈 | 重复回执缺少原始测量直接关联，顶层 confirmation/noise 为 UNKNOWN，摘要粒度存在不足 |
| GEMM 两次 STALE_ROLE | 当前角色表与认证树一致；模型使用当前 S3/S9 前缀加已经不存在的旧轴名 | 原始程序前文仍保留旧轴名；不能证明这就是模型犯错原因 |
| 四次 STOP | 均仍有 HTTP/候选预算；前序成功、退化或拒绝信息可在请求找到 | STOP 无理由文本，无法据此确定采样或 CSE 的因果贡献 |
| CSE 投递 | 31/31 实际请求与准备 payload、当前 CSE 投影一致，未观察到截断 | 六条非 ROOT 请求访问表达式已在重建阶段为 UNKNOWN，不能当作持续获得 ROOT 访问语义 |
| 候选与物理账本 | 36 个候选、逐轮和最终账本一致；13 次 B/V/E 的 52 个引用文件哈希一致 | 328 次原生调用是回执计数，可见 calls 仅 79 条，无法独立枚举全部物理调用 |

## 来源与事件定位约定

所有行号为归档内对应算子 `events.jsonl` 的 **1-based 原始行号**，不是汇总文件行号。详细 JSON 同时保存归档名、完整 member 路径、字段路径与原始摘录。

| 简称 | 归档 | 实验根目录 |
|---|---|---|
| S101 | r31c-sentinel-7ff979f-results.tar.gz | r31c-sentinel-7ff979f-envfix2-20261204 |
| S102 | r31c-sentinel-s102-evidence.tar.gz | r31c-sentinel-s102-20261204 |
| REM | r31c-remaining-s102-evidence.tar.gz | r31c-remaining-s102-20261205 |
| LAST2 | r31c-last2-s102-evidence.tar.gz | 噪声失败批次，无在线候选 |
| RETRY | r31c-last2-retry1-s102-evidence.tar.gz | r31c-last2-retry1-s102-20261205 |

五包及历史 `r3-retry1-complete-77528c8.tar.gz` 复算 SHA-256 均匹配；摘要见 [integrity.json](integrity.json)。未执行的 Cholesky 没有候选，不填零性能或虚构闭环。失败批次仍独立封存。

## 1. FDTD / Seidel 拒收层级

| 算子/候选 | 原始事件行 | 拦截层与关键字段 |
|---|---:|---|
| REM/FDTD c1 Parallelize(L0) | 12 | native legality=false |
| RETRY/Seidel c1 Parallelize(L0) | 12 | native legality=false |
| Seidel c2 Interchange(L1,L2) | 21 | native legality=false |
| Seidel c3/c4/c5/c6 Unroll(i,2/199/16/64) | 30/35/40/45 | calls[1].legality=true；随后 status=rebind_required |
| Seidel c7 Reverse(L2) | 54 | native legality=false |
| Seidel c8 Unroll + Tile2D | 60 | BATCH_NOT_INDEPENDENT，进入 certify 前拒绝 |
| Seidel c9 Parallelize(L0) | 68 | native legality=false |

字段入口为 `result.callback_receipts.certify.transition.steps[0].compiler_receipt`。四次 Unroll 的原生 map 支持 `floor((i−1)/f)` 与 `(i−1) mod f`，而预期变换使用 `floor(i/f)` 与 `i mod f`；原循环下界为 1。f=16/64 的 full/tail 分区覆盖与互斥证明通过，但坐标证明失败。这支持“坐标约定偏移”的解释，不能写成四个动作真实依赖非法。

历史 R3.0C 中匹配的 Parallelize、Interchange、Reverse 和 Unroll(L1,2) 呈现相同类别结果；199/16/64 无精确参数历史对照。同参数对照不等于完整认证状态身份相同。完整十条逐字段和历史回执对照见 [native-rejection-audit.zh.md](native-rejection-audit.zh.md) / [JSON](native-rejection-audit.json)。

## 2. ATAX / Jacobi 实际反馈

ATAX r2–r6 的实际请求保存在 REM/atax 响应事件行 **25/34/43/52/61** 的 `receipt.raw_request`。各轮保留 S1=**0.3806800241×**、`severe_degradation`；r2 显示首轮 CONFIRMED，后续显示 CERTIFIED_DUPLICATE，历史也保存此前动作结果。

Jacobi r2–r6 对应行 **16/34/43/52/61**。r1 是拒绝动作，首次退化 **0.616066×** 发生在 r2，故应从 r3 起检查其回传，不能要求 r2 预先包含尚未产生的测量。r3–r5 重复 Interchange，r6 再提 r1 被拒的 Parallelize，先前拒绝仍在 history。

可排除“首次退化和历史结果完全漏传”。但不能宣称反馈每个字段都充分：重复回执未直接关联原始测量；ROOT 的 `duplicate_facts=[]` 是当前状态局部事实，不能直接视为历史遗漏；顶层 `feedback.confirmation/noise=UNKNOWN` 与嵌套 CONFIRMED 存在摘要差异。完整原文见 [feedback-role-audit.zh.md](feedback-role-audit.zh.md) / [JSON](feedback-role-audit.json)。

## 3. GEMM 角色核查

| 候选 | CSE / 实际响应 / 结果行 | 模型引用 | 当前合法角色 |
|---|---|---|---|
| r4 c7 | 92 / 94 / 96 | @S3.comp01.j_0 | j_0.outer、j_0.inner；无 j_0 |
| r6 c12 | 157 / 159 / 161 | @S9.comp00.j | j.outer、j.inner；无 j |

SCOPE_GROUPS、CSE 和已认证循环树的对应关系一致。两条是当前状态前缀下的错误轴引用；没有观察到这两例的动态角色表映射偏差。原始 annotated-loop / renamed-loop 前文仍含旧轴名称，属于可观察的上下文并存现象，而非已证实的因果解释。

## 4. STOP 前一跳

| 来源/算子/轮次 | POST / 响应行 | 发送前剩余 HTTP/候选 | 前序上下文 |
|---|---|---|---|
| S101 GEMM r1 | 6 / 7 | 6 / 12 | ROOT，无先前失败或候选 |
| S102 Covariance r2 | 24 / 25 | 5 / 11 | S1=0.578126× 保留为严重退化；VALID/CONFIRMED 可见 |
| REM 3mm r2 | 24 / 25 | 5 / 11 | 活跃 S1=1.265444×；IMPROVED 与成功回执可见 |
| REM FDTD r2 | 15 / 16 | 5 / 11 | native legality 拒绝位于 history.reason；recent_cohort.reason 为 null |

额度为本次 POST 预扣前，STOP 后仍余 5 或 4 HTTP。四条 STOP 均无原始理由文字。不能归为预算耗尽，也不能从这四条记录判定模型内部早停原因。

## 5. CSE 完整性与非 ROOT 语义边界

31 条 POST（seed101 一条、seed102 三十条）逐项核对准备 payload 与真实 raw_request、11 个物理 section（9 组语义）、serial/短 ID、预算、树/角色/边界、原语计数与参数汇总，全部匹配当前重建投影。最大记录输入 **6721 tokens**，在 8192 窗口预留 512 后尚余 **959**；使用原始 token 记录，没有新推理或重新计数。

| 非 ROOT 请求 | 状态 | CSE / POST / 响应行 | 输入 tokens |
|---|---|---|---:|
| 3mm r2 | S1 | 23/24/25 | 5238 |
| GEMM r2 | S1 | 23/24/25 | 3977 |
| GEMM r3 | S1 | 32/33/34 | 4311 |
| GEMM r4 | S3 | 92/93/94 | 5745 |
| GEMM r5 | S3 | 97/98/99 | 4958 |
| GEMM r6 | S9 | 157/158/159 | 6721 |

六条访问表达式均为 UNKNOWN/空数组，且重建记录与 wire 一致。这是 ROOT-only 绑定边界下的上游保守缺失，不是传输漏字段。非 ROOT `history.parent_state=UNKNOWN`，但 `feedback.parent` 有真实短 ID 与速度；`history.recent_rejections` 也包含成功项。记录这些语义标注问题，不推断其导致重复提案或 STOP。详见 [wire-audit.zh.md](wire-audit.zh.md) / [JSON](wire-audit.json)，含四条 STOP 完整 wire。

## 6. 36 候选与物理账本

| 结果 | 数量 |
|---|---:|
| CONFIRMED（实测） | 13 |
| CERTIFICATION_REJECTED | 12 |
| CERTIFIED_DUPLICATE | 8 |
| STALE_ROLE | 2 |
| BATCH_NOT_INDEPENDENT | 1 |
| 合计 | **36** |

以 run + candidate_ordinal 唯一计数，ROUND_FINISHED 结果作主表；早期 STALE_ROLE/批次拒绝无 CANDIDATE_FINISHED，不能因此漏计。PHASE_RECEIPT 为渐进快照，不能重复求和。逐轮与 7 个有候选 run 的最终账本一致：**B/V/E=13/13/13，G3 binder=33，native_legality_calls=328，prefix replay steps=46，state_cert_seconds=10.51402547**。

13 个实测候选的 ELF、validation、times、measurement 共 **52/52** 引用文件哈希匹配，并核对 build 与调度前缀。预扣不是实际执行证明；这些为候选搜索阶段成本，不含 baseline/noise/Finalizer。7 条事件终态差别仅是后补 state_decision/transition.reason，不改变成本或回调结果。

**证据限制：**归档 `compiler_receipt.calls` 可见记录 **79** 条，而物理计数声明 **328** 次。计数器与累计账本一致，但没有足够逐调用 trace 独立证明全部 328 次执行。结论是“候选无漏记、内部账本一致、实测产物可核对”，不是“所有底层调用均已独立验证”。36 行表、完整回执及核验路径见 [candidate-ledger.zh.md](candidate-ledger.zh.md) / [JSON](candidate-ledger.json)。

## 验证与交付边界

- 六个封存包（五个在线证据包 + 一个历史包）复算哈希均未变。
- `research/r3-1-cse` 保持 `f29cca0173705559be4aa45954ee2e5095a4c8be`；本提交仅新增报告目录。
- 本轮不运行 pytest/原生检查，不重新执行任何实验；只做 JSON、事件字段、账本和文件哈希离线核验。
- 机器可读总表：[summary.json](summary.json)。原始摘录与证据路径保留于四份详细 JSON；所有结论的因果边界如上，等待 Review，不启动 R3.2。
