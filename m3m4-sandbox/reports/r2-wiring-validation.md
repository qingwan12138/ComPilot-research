# R2 预算、计费与原生入口接线验收

基于 `15abffb0f7873c7fb769eca5f8904f7b75f6f60c`，2026-12-03。本次仅本地实现/Mock 验证，没有连接云主机、发起模型请求、运行原生编译/测速或8组实际Smoke。

## 三项修复

1. Coordinator / FrozenAAdapter 显式接收 `max_http_requests`、`max_candidate_attempts` 并构造内部 Budget。Smoke=3/4、Pilot=30/30、D HTTP=0。每次发送/候选执行前扣费，P 使用同一账本 remaining 截断，达到上限后不再调用后端。CLI 显式值必须与冻结模式一致，不能偷偷改变正式试验预算。
2. `r2/billing.py` 只判断是否形成具体提案。A 使用冻结 lexical 块提取（包括它接受的裸DSL/标签/围栏形式）；B/C 使用已解析非空 delta 对象。None、纯说明文字、外层解析失败只计实际HTTP；形成提案后的DSL错误、G2/G3拒绝、重复、编译失败仍计候选。没有修补任何DSL或改动冻结A解析器。实际Token在收到回执时即入账，后续物理异常不丢失已消费Token。
3. 新增 `scripts/run_r2.py`、`r2/execution.py` 和 `scripts/export_r2.py` / `r2/export.py`。统一原始事件日志自动生成规范化证据，直接调用现有统计入口；Smoke走8组独立汇总，Pilot仍使用原24组及评价公式。

## 实际入口（本轮未执行原生模式）

默认仅离线打印计划，不创建实验目录、不导入原生执行上下文：

```text
python -B m3m4-sandbox/scripts/run_r2.py --mode smoke --max-http-requests 3 --max-candidate-attempts 4 --out <全新输出目录>
python -B m3m4-sandbox/scripts/run_r2.py --mode pilot --out <另一全新输出目录>
```

两条默认计划命令已经本地实跑，分别输出8组/24组。只有后续人工放行后才可在已配置Linux CPU上运行以下模板（占位路径必须替换；本轮没有运行）：

```bash
taskset -c 1,3,5,7 python -B m3m4-sandbox/scripts/run_r2.py \
  --mode smoke --execute --max-http-requests 3 --max-candidate-attempts 4 \
  --out /var/tmp/<全新R2-smoke目录> \
  --snapshot <冻结feasibility目录> --pilot <冻结pilot目录> \
  --tokenizer <本地冻结tokenizer目录> \
  --gpu-receipt <新鲜模型权重回执.json> --receipt-nonce <该回执nonce> \
  --reference-environment <已验收environment-fingerprint.json>
```

预检强制Linux、干净checkout/源码指纹、冻结库参考、硬件/SMT/缓存、Target、模型/分词器指纹与nonce、实际绑核、独立flock、两个算子的1T/4T噪声门控。输出必须在仓库/冻结输入/参考环境证据目录之外；不支持自动恢复或选择性重跑。

Pilot通过同一命令的 `--mode pilot` 使用原24组顺序、30/30；还必须显式传 `--smoke-gate <已人工核验的r2-smoke-gate.json>`，且代码、manifest、同开机硬件必须一致。不会从Smoke自动调用Pilot。Smoke若缺原生认证/BVE、P多候选实际触发、Token记录或Finalizer成功，gate为FAIL/UNKNOWN并非零退出，不能把“不触发”当成覆盖通过。

## 日志 → 导出 → 汇总

- `experiment.json`：全部预注册身份、模式、代码/manifest；失败前尚未启动的run也保留名册。
- `runs/<id>/events.jsonl`：POST预留和原始回执、候选预留/完成、规范化映射、cohort状态、SEARCH_END、RUN_END。A采用A_POST_RECEIPT/A_ROW/A_ATTEMPT；同ordinal只对应一次付费，物理完成记录覆盖预留，不重复累计。
- `run-end.json`：实际内部账本与独立Finalizer原始结果；异常仍保存。初始化认证和搜索成本分列；搜索墙钟来自搜索入口到退出，独立终验不混入。
- `normalized-evidence.json`：严格对账HTTP预留次数、连续候选ordinal与结束账本。完整canonical形成去重身份；不能恢复的身份为null，不猜测。保留未测量、UNCONFIRMED、未启动、中断、缺Token/物理成本的UNKNOWN。原始G3、ELF与逐block计时文件通过相对路径及SHA-256登记。
- `summary/r2-evaluation.json/md`：入口自动调用汇总并byte-check。Smoke没有Best-of-3或@30声明；正式Pilot的中位数/Best-of-3、相对提升和几何均值公式不变。实验级失败/UNKNOWN会传递为INCOMPLETE。

原始证据已存在时，可离线独立重算：

```text
python -B m3m4-sandbox/scripts/export_r2.py --experiment <实验目录> --check
python -B m3m4-sandbox/scripts/summarize_r2.py --input <实验目录>/normalized-evidence.json --out <实验目录>/summary --check
```

首次外部导出时不带 `--check`，但已有导出文件不会被覆盖。入口与独立导出采用相同canonical JSON序列化，避免仅格式差异导致byte-check失败。撕裂JSONL、名册不符、缺号、结束账本冲突都拒绝静默修复。

## 本地验证结果

- 全量：**697 passed、4 skipped、190 subtests passed**（114.14秒）。原670项继续通过，新增27项。
- 最新接线专项：**27 passed**，包含最终原生入口Mock的原始导出与汇总双层byte-check。所有原生/模型入口在该测试中被替换，不是实机证据。
- 119条历史回归：关闭G1.1仍119/119 INVALID_SUBMISSION；开启后单动作98/119、完整G2/批次90/119；native=LLM=0，原Stage2A归档前后全量指纹相同。
- 4项跳过仍需要真实Linux编译环境、历史二进制或flock；没有宣称已通过原生Smoke。

测试包括Smoke P剩余预算硬截断、A/B/C解析失败仅HTTP、形成坏DSL仍扣候选、异常前扣费和Token保留、原始8组/24组模拟日志闭环、账本篡改拒绝、预留后中断UNKNOWN、Finalizer失败原回执保留、默认入口零副作用，以及Smoke gate缺P触发时非零退出并传播INCOMPLETE。

## 冻结边界

冻结A+、G v1.0、M3/M4、Prompt、R1与历史归档未改。`core.py`确实修改了预算注入/提案形成判别/日志边界，不能声称整个文件字节不变；测试通过AST逐函数核对G1.1、边界域、P实例化和D骨架算法与15abffb一致。评价层只扩展模式预算校验与Smoke分流，best_of_k、几何均值、中位数、曲线公式等AST保持一致。

manifest按授权更新接线源码/文档指纹，24-run顺序、种子、四臂、参数域、模型/硬件配置及Smoke/Pilot预算值未改变。提交前重新执行 `check_r2_freeze.py`。下一步仍需Review与单独原生Smoke放行。
