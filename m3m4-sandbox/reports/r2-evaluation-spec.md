# R2 统一评价统计规范 v1

基线 `7f594c468b59617a68732f4c0558592a6a74e49c`；本次只补充离线统计，不改变搜索。实现顺序：先添加统计边界测试并观察失败，再实现纯函数汇总、只读证据检查与 CLI，最后全量测试、核对核心文件零变更、冻结统计哈希并提交。所有测试样例标记 synthetic，不生成虚构的 R2 性能结论。

## 与 ComPilot 原文的对齐及边界

依据 [ComPilot 原文 §III 的 Metrics and Notation](https://arxiv.org/html/2511.00592v2#S3)：单次典型性能先取每实例运行池中位数，跨实例取几何均值；Best-of-K 为 K 次取优的典型值；运行次数 K 与每次预算 T 分开。原文使用较大的运行池，本 pilot 仅两个 MEDIUM 算子、三个 seed，不作同等稳定性或显著性宣称。原文探索调度预算与本轮 HTTP/候选双上限不能视为完全相同的计费协议。

设独立 Finalizer 确认的加速比为 s[a,w,j]，w 为算子、j∈{17,41,89}。

- 单次典型 `median@30[a,w] = median_j s[a,w,j]`；跨算子 `exp(mean_w(log(median@30[a,w])))`。不是对所有 seed 混池求中位数，也不是算术平均。
- `Best-of-3@30[a,w] = max_j s[a,w,j]`，再跨算子几何平均。它是该三次实验观察到的取优结果，不是从充分大总体估计的典型取优收益。D 的三个 seed 仅为确定性策略的测量重复。
- 通用 `best_of_k(pool,K)`：预注册为全部不放回 K 子集的最大值分布之中位数，等权、无随机数、用组合数精确计算；K=1 等于中位数，K=n 等于最大值。K>n 必须拒绝；不通过有放回抽样伪造更多独立搜索。这里明确冻结抽样约定，不声称复刻原文未明示的每个抽样实现细节。pilot 汇总固定只输出 K=3 和中位数。
- C/B、C/A、C/D：逐算子为上述相同统计量之比；总体为两臂相同几何均值之比（也等于逐算子比值的几何均值）。不是把各 seed 比值的中位数混作此定义。
- 历史最大值仅在带 `kernel/speedup/source` 的历史参照中逐算子取 max，保留全部来源，默认 `comparable=false`。不混入当前 seed 池或用作免费 baseline，不跨机器直接宣称提升。

`@30` 是“冻结 30 HTTP / 30 候选尝试上限及原 STOP 规则下的 run 终点”；实际耗用可少于 30，去重调度数也可能小于尝试数。D HTTP=0。报告必须同时给实际消耗，禁止将此简写解释成每条轨迹恰好探索 30 个不同调度。

只接受完整 24 条预注册 run 身份（包括失败 run），禁止缺 seed 后按剩余两条换算 Best-of-3。终验非 PASS、中断或无法获得正有限加速比的 run 保留状态；其组中位数/Best-of-3 和依赖它的总体指标为 null/UNKNOWN，不填 1×或删除。真实确认的减速（<1×）保留。只有确实终验 baseline=1×才记 1×。

## 三个独立预算轴

所有曲线只使用当时的搜索 `VALID + CONFIRMED` 回执，初始未调度搜索 incumbent=1。不把未来 Finalizer 的加速比回灌给历史点；Finalizer 指标单列。

1. `distinct_schedules`：当前 run 内不同**完整具体调度**身份首次出现时加一。身份必须由可追溯的完整 prefix/canonical 确定，不能只用 delta/短状态号，也不能把不同父状态下同 delta 当作同调度。重复仍扣候选预算但不加此轴；同坐标取截至下一个新调度前可用的最后 incumbent。存在无法可靠给出身份的提案时整条去重曲线 UNKNOWN，禁止猜身份或静默漏计，收费轴仍可报告。
2. `http_requests`：每一次真实 HTTP（包括失败/重试/STOP 请求）计数。一次 P 扩展的候选共享触发它的 HTTP 累计坐标；同 HTTP 坐标统计该请求所触发且已经完成的整组候选结果。无候选请求只保持 incumbent。D 此轴为 null，不画成 0 次请求免费达到高性能的曲线。
3. `candidate_attempts`：原预算的收费轴；每条具体候选含语法错误、G2/G3 拒绝、重复和编译失败均计一次，顺序必须连续。额外保留它用于审计，但不能把它重命名为“不同调度数”。

每轴输出 0…30 点，分别输出每 seed、每算子中位数/Best-of-3 与跨算子几何均值。正常 STOP 或真实预算耗尽后的水平延伸标为 `observed=false, carried_after_stop=true`（字段名涵盖正常预算终止），不是新增探索。中断、基础设施异常和未知终止原因的未观测尾部为 null。`BUDGET_EXHAUSTED` 必须至少有一条原预算实际达到 30；两个预算不能互换横坐标。

## 成本与诊断

每 run/每臂实际总量：input_tokens、output_tokens、total_tokens、http_requests、candidate_attempts、distinct_schedules、g3_binder_calls、native_legality_calls、native_prefix_replay_steps、B/V/E、state_cert_seconds、search_wall_seconds。

物理计数必须是**互斥逐候选增量**，不能将累计账本在每个 cohort 再求和。所有失败、重复的已发生开销也计算。搜索墙钟是 run 搜索入口至终止的真实单调时钟差（含 HTTP、失败、编译和计时等待），不能用各候选时间之和冒充；不包含初始化/独立 Finalizer，二者仍由原证据保留，不能混成搜索收益。缺失的任意成本字段为 UNKNOWN，不默认 0；`cost_completeness` 单独报告。

- 原生合法率：明确 LEGAL 的候选数 / 有明确 LEGAL 或 ILLEGAL 原生结果的候选数；另列所有未检查/UNKNOWN 数量。G2 未通过不冒称原生 ILLEGAL。
- 认证率：CERTIFIED 候选数 / 全部收费候选尝试数，包含 G2 拒收和重复。`g3_status` 为 CERTIFIED/REJECTED/NOT_REACHED；缺失则该率 UNKNOWN，报告未知个数。
- 数值 VALID 率作为附加辅助项，分母全部收费候选。数值验对与原生合法、状态认证不是同一个事件。

分母为 0 返回 null；不以合法率、认证率或成功测量数代替性能指标。

## 标准输入和证据接口

`scripts/summarize_r2.py` 消费**离线规范化证据导出 JSON**，不修改/调用正式框架，不直接把不完整 raw JSONL 猜成完整轨迹。输入必须由冻结回执整理并审计字段映射；当前还没有 R2 在线产物，本次只验证 synthetic 输入。CLI 会核对源文件哈希，但哈希一致不是“字段提取语义已验证”，该限制也写入输出 provenance。

接线修订（15abffb之后）：`scripts/export_r2.py --experiment <目录>` 已提供自动转换，读取统一入口的原始 `events.jsonl` 与 `run-end.json`。按候选 ordinal 合并预留/结果（A 的 A_ATTEMPT 为物理完成回执），按 POST_STARTED 计算实际 HTTP，并与结束账本逐项核对；不允许缺号、重复结束、名册不符或计数冲突。源码异常中断留下的候选预留仍计费，未知物理费用不填零。真正从未启动的预注册run保留NOT_STARTED；实验级失败/未知也传播至汇总INCOMPLETE。规范化导出和汇总各自支持只读 byte-check。

调度身份仅由有原生证据的完整 canonical 指纹得到；无法恢复身份仍为null。搜索/终验回执分离；setup认证成本和Finalizer原始回执独立保留。该转换不会根据终验结果倒推历史曲线。Smoke以显式3/4边界复用同一曲线公式并截至实际模式上限，8组汇总仅作接线验收；Pilot仍强制原24组、30/30与原三seed评价公式。

顶层字段：`mode: real|synthetic`、`runs`（精确 24 条）、`evidence: [{path,sha256}]`、可选 `historical_reference: [{kernel,speedup,source,...}]`。真实模式下每 run 的 `evidence_paths` 必须引用登记的原始 ledger/状态/Finalizer 文件；路径相对输入 JSON 所在目录，禁止绝对路径和上级逃逸。汇总器不覆盖输入或原证据，输出目录必须全新。

每 run 字段：

```json
{
  "id":"唯一run ID", "arm":"C", "kernel":"gemm", "size":"MEDIUM", "seed":17,
  "termination":"STOP", "finalizer_status":"PASS", "final_confirmed_speedup":2.0,
  "http_requests":2, "input_tokens":100, "output_tokens":20, "search_wall_seconds":12.5,
  "evidence_paths":["runs/example/events.jsonl","runs/example/finalizer.json"],
  "attempts":[{
    "ordinal":1, "http":1, "schedule_id":"由完整调度规范表示生成的稳定身份",
    "g3_status":"CERTIFIED", "native_legality":"LEGAL", "validation_status":"VALID",
    "measurement_status":"CONFIRMED", "speedup":1.5,
    "g3_binder_calls":1,"native_legality_calls":3,"native_prefix_replay_steps":2,
    "B":1,"V":1,"E":1,"state_cert_seconds":0.2
  }]
}
```

上例仅字段示意，不是实验结果。`schedule_id=null` 表示身份不可判定；未测量 speedup 可为 null。终止原因可为 STOP/BUDGET_EXHAUSTED/INTERRUPTED/失败标识；后两类不会延伸未观测尾部。R2 sink 的 candidate_ordinal→ordinal，触发该候选前 POST_STARTED 的累计 HTTP→http；physical_cost 内字段只取本次增量；Finalizer 使用自己的独立结果。A 臂来自冻结 controller history 的 ledger_delta，transport 回执中的重试也计 HTTP；未知字段必须留 null，不从邻接 run 或最终冠军倒推。

未来将原始日志转换为此导出格式时，必须保留失败提案、同 HTTP 多候选与末尾无候选请求。若冻结日志没有完整终止墙钟/调度身份，必须声明缺失，不能为使图表齐全而修改搜索机制或伪造数值。

```powershell
python -B m3m4-sandbox/scripts/summarize_r2.py --input <本地规范化证据.json> --out <全新汇总目录>
python -B m3m4-sandbox/scripts/summarize_r2.py --input <本地规范化证据.json> --out <同一汇总目录> --check
```

输出 `r2-evaluation.md` 与 `r2-evaluation.json`；JSON 包含全部三轴 0…30 点和分子/分母。`--check` 不写文件并做逐字节复算比较，搬迁输入目录不改变相对证据指纹或计算结果。无 LLM、网络、编译、测速或隐式实验入口。3 seed pilot 不输出没有充分依据的显著性结论或假装可靠的置信区间。
