# STOP 与在线 CSE 投递审计

源：五个已验哈希包中的真实 events.jsonl；所有行号1-based。本项只检查保存的 prepared payload、实际 raw_request、紧前 CSE_REBUILT 及预算回执，不连接模型，也不重新生成Prompt。

## 4个STOP现场

| seed/算子/轮次 | POST/响应行 | 发送前剩余HTTP/候选 | 实际上下文 |
|---|---|---|---|
| 102/3mm/r2 | 24/25 | 5/11 | S1；active/incumbent=1.265444；recent_cohort含VALID/CONFIRMED；history.reason=IMPROVED。 |
| 102/fdtd-2d/r2 | 15/16 | 5/11 | S0；recent_cohort CERTIFICATION_REJECTED；history.reason完整包含native legality rejected this prefix及原scope表。 |
| 101/gemm/r1 | 6/7 | 6/12 | ROOT；无既往候选或失败；active/incumbent=1.0；recent_cohort=[]。不能归因于前序拒绝。 |
| 102/covariance/r2 | 24/25 | 5/11 | S0；retained S1=0.578126,severe_degradation；recent_cohort含VALID/CONFIRMED；history.reason=SEVERE_RETAINED。 |

这些预算是构造请求时的剩余额度，包含当前即将预扣的HTTP；STOP本次请求之后还剩5或4次HTTP。与前一轮候选账本一致，不存在已耗尽预算的证据。四条原始STOP均没有理由文本，不能推断模型内部动机。

所有上下文顶层feedback.confirmation/noise仍为UNKNOWN；Covariance/3mm的最近候选嵌套字段则明确CONFIRMED/VALID/noise_flagged=false。FDTD recent_cohort.reason=null，但history.recent_rejections[0].reason携带具体拒绝文字，不能只查前者就判漏传。完整四条wire请求/响应和user对象保留于wire-audit.json::stop_cases。

## 全部实际请求完整性

共31条实际POST：seed101的1条 + seed102的30条。31/31保存的raw_request与prepared.payload结构逐字段相同；31/31 user状态JSON可完整解析、包含11个物理section（对应9组语义）、state_id/serial一致、发送前双预算与事件账本一致。

逐条核对投影：identity/history/feedback/ranking/ordering直接相等；receiver/axis/alias/bounds表与紧前CSE_REBUILT字段逐项对应；access表达式对应原始关系metadata；8原语计数/静态前提相等；参数目标按primitive/status/fallback_reason汇总数量相等。全部检查31/31通过。该结论是记录中的Compact投递一致性，不声称Compact包含Detailed全部字段，也不声称已证明底层编译器事实完整。

输入Token最大6721，预留512后距离8192窗口尚余959；没有观察到传输截断或丢失当前CSE section。这里复核的是保存的真实usage/prepare记录，未另加载tokenizer重新计数。

| 算子/轮次 | 当前状态 | 重建/POST/响应行 | 输入Token | access表达式 |
|---|---|---|---:|---|
| 3mm/r2 | S1 | 23/24/25 | 5238 | UNKNOWN; 0条 |
| gemm/r2 | S1 | 23/24/25 | 3977 | UNKNOWN; 0条 |
| gemm/r3 | S1 | 32/33/34 | 4311 | UNKNOWN; 0条 |
| gemm/r4 | S3 | 92/93/94 | 5745 | UNKNOWN; 0条 |
| gemm/r5 | S3 | 97/98/99 | 4958 | UNKNOWN; 0条 |
| gemm/r6 | S9 | 157/158/159 | 6721 | UNKNOWN; 0条 |

六条非ROOT请求的access=UNKNOWN/expressions=[]在CSE_REBUILT与实际wire中一致；是上游重建时已有的访问事实缺失/保守占位，不是传输漏字段。它符合此前ROOT-only访问接线边界，但后续研究不能假定非ROOT仍收到ROOT访问表达式。

另外，全31条feedback.confirmation/noise为UNKNOWN；非ROOT history.parent_state=UNKNOWN，但feedback.parent提供真实短ID与速度。history.recent_rejections实际包含成功CONFIRMED记录，不宜按字段名当作纯拒绝列表。属于可观测语义标注/摘要粒度问题，不足以证明它导致STOP或重复提案。

## 每请求索引

| seed/算子/轮 | CSE行 | POST行 | 响应行 | state | input tokens | 所有投影/预算检查 |
|---|---:|---:|---:|---|---:|---|
| 102/seidel-2d/1 | 5 | 6 | 7 | S0 | 3186 | PASS |
| 102/seidel-2d/2 | 14 | 15 | 16 | S0 | 3794 | PASS |
| 102/seidel-2d/3 | 23 | 24 | 25 | S0 | 4044 | PASS |
| 102/seidel-2d/4 | 47 | 48 | 49 | S0 | 5258 | PASS |
| 102/seidel-2d/5 | 56 | 57 | 58 | S0 | 4865 | PASS |
| 102/seidel-2d/6 | 61 | 62 | 63 | S0 | 4687 | PASS |
| 102/3mm/1 | 5 | 6 | 7 | S0 | 4683 | PASS |
| 102/3mm/2 | 23 | 24 | 25 | S1 | 5238 | PASS |
| 102/atax/1 | 5 | 6 | 7 | S0 | 3434 | PASS |
| 102/atax/2 | 23 | 24 | 25 | S0 | 3991 | PASS |
| 102/atax/3 | 32 | 33 | 34 | S0 | 4049 | PASS |
| 102/atax/4 | 41 | 42 | 43 | S0 | 4202 | PASS |
| 102/atax/5 | 50 | 51 | 52 | S0 | 4357 | PASS |
| 102/atax/6 | 59 | 60 | 61 | S0 | 4512 | PASS |
| 102/fdtd-2d/1 | 5 | 6 | 7 | S0 | 4328 | PASS |
| 102/fdtd-2d/2 | 14 | 15 | 16 | S0 | 5035 | PASS |
| 102/jacobi-2d/1 | 5 | 6 | 7 | S0 | 3583 | PASS |
| 102/jacobi-2d/2 | 14 | 15 | 16 | S0 | 4229 | PASS |
| 102/jacobi-2d/3 | 32 | 33 | 34 | S0 | 4415 | PASS |
| 102/jacobi-2d/4 | 41 | 42 | 43 | S0 | 4478 | PASS |
| 102/jacobi-2d/5 | 50 | 51 | 52 | S0 | 4641 | PASS |
| 102/jacobi-2d/6 | 59 | 60 | 61 | S0 | 4804 | PASS |
| 101/gemm/1 | 5 | 6 | 7 | S0 | 3258 | PASS |
| 102/covariance/1 | 5 | 6 | 7 | S0 | 4738 | PASS |
| 102/covariance/2 | 23 | 24 | 25 | S0 | 5296 | PASS |
| 102/gemm/1 | 5 | 6 | 7 | S0 | 3258 | PASS |
| 102/gemm/2 | 23 | 24 | 25 | S1 | 3977 | PASS |
| 102/gemm/3 | 32 | 33 | 34 | S1 | 4311 | PASS |
| 102/gemm/4 | 92 | 93 | 94 | S3 | 5745 | PASS |
| 102/gemm/5 | 97 | 98 | 99 | S3 | 4958 | PASS |
| 102/gemm/6 | 157 | 158 | 159 | S9 | 6721 | PASS |
