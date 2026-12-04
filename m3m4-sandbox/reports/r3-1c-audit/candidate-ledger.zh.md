# R3.1C Task6 候选账本核对

三归档逐候选计数：36。状态：`{"CONFIRMED": 13, "CERTIFICATION_REJECTED": 12, "STALE_ROLE": 2, "CERTIFIED_DUPLICATE": 8, "BATCH_NOT_INDEPENDENT": 1}`。

候选费用总和：`{"B": 13, "V": 13, "E": 13, "g3_binder_calls": 33, "native_legality_calls": 328, "native_prefix_replay_steps": 46, "state_cert_seconds": 10.51402546999907}`。

## 去重、遗漏与账本核对

候选以 run + candidate_ordinal 唯一标识。ROUND_FINISHED 逐结果计数，CANDIDATE_FINISHED 仅交叉校验。后者不包含早期 STALE_ROLE / BATCH_NOT_INDEPENDENT，不能单独作为候选清单。每一轮累计 costs 都与逐候选费用相加比较；PHASE_RECEIPT 是渐进快照，不能重复累加。
发现的结构/哈希问题数：0。详见 JSON issues 与各 run 的 round_ledger_checks。

## 预扣与实际凭据

CANDIDATE_RESERVED、PHASE_RESERVED 代表预算预扣或阶段进入；早期 B=1、V=1、E=1 不能单独证明构建、验证、计时完成。13 个 CONFIRMED 候选分别链接 ELF、build.json、validation.json、times.jsonl 及 measurement.json；归档内路径去除 /root/ 重映射后读取并核对回执哈希。B/V/E 是候选搜索阶段账，不包括 root/noise/finalizer，不能解释为全部物理进程数。

## 原生调用可追溯性限制

回执物理计数 native_legality_calls=328；transition compiler_receipt.calls 可见记录共 79。两者口径不等同。完整回执及字段位置已保存在 JSON，但归档未提供逐候选覆盖全部物理调用的完整 trace。不得把回执计数与账本一致升级为全部原生调用独立验证。

## 逐候选表

G/N/P 分别为 callback 的 g3_binder_calls / native_legality_calls / native_prefix_replay_steps。行号为 events.jsonl 的 1-based ROUND_FINISHED 行；完整 callback 字段、PHASE_RECEIPT 行号及路径详见 JSON。

| run | ordinal | 状态 | 行:结果索引 | B/V/E | G/N/P | 可见 calls | 物理文件哈希检查 |
|---|---:|---|---|---|---|---:|---|
| r31c-sentinel-s102-20261204/covariance | 1 | CONFIRMED | 22:0 | 1/1/1 | 1/20/1 | 2 | 4/4 |
| r31c-sentinel-s102-20261204/gemm | 1 | CONFIRMED | 22:0 | 1/1/1 | 1/8/1 | 2 | 4/4 |
| r31c-sentinel-s102-20261204/gemm | 2 | CERTIFICATION_REJECTED | 31:0 | 0/0/0 | 1/9/2 | 3 | 0/0 |
| r31c-sentinel-s102-20261204/gemm | 3 | CONFIRMED | 91:0 | 1/1/1 | 1/12/2 | 3 | 4/4 |
| r31c-sentinel-s102-20261204/gemm | 4 | CONFIRMED | 91:1 | 1/1/1 | 1/12/2 | 3 | 4/4 |
| r31c-sentinel-s102-20261204/gemm | 5 | CONFIRMED | 91:2 | 1/1/1 | 1/12/2 | 3 | 4/4 |
| r31c-sentinel-s102-20261204/gemm | 6 | CONFIRMED | 91:3 | 1/1/1 | 1/12/2 | 3 | 4/4 |
| r31c-sentinel-s102-20261204/gemm | 7 | STALE_ROLE | 96:0 | 0/0/0 | 0/0/0 | 0 | 0/0 |
| r31c-sentinel-s102-20261204/gemm | 8 | CONFIRMED | 156:0 | 1/1/1 | 1/16/3 | 4 | 4/4 |
| r31c-sentinel-s102-20261204/gemm | 9 | CONFIRMED | 156:1 | 1/1/1 | 1/16/3 | 4 | 4/4 |
| r31c-sentinel-s102-20261204/gemm | 10 | CONFIRMED | 156:2 | 1/1/1 | 1/16/3 | 4 | 4/4 |
| r31c-sentinel-s102-20261204/gemm | 11 | CONFIRMED | 156:3 | 1/1/1 | 1/16/3 | 4 | 4/4 |
| r31c-sentinel-s102-20261204/gemm | 12 | STALE_ROLE | 161:0 | 0/0/0 | 0/0/0 | 0 | 0/0 |
| r31c-remaining-s102-20261205/3mm | 1 | CONFIRMED | 22:0 | 1/1/1 | 1/16/1 | 2 | 4/4 |
| r31c-remaining-s102-20261205/atax | 1 | CONFIRMED | 22:0 | 1/1/1 | 1/12/1 | 2 | 4/4 |
| r31c-remaining-s102-20261205/atax | 2 | CERTIFIED_DUPLICATE | 31:0 | 0/0/0 | 1/12/1 | 2 | 0/0 |
| r31c-remaining-s102-20261205/atax | 3 | CERTIFIED_DUPLICATE | 40:0 | 0/0/0 | 1/12/1 | 2 | 0/0 |
| r31c-remaining-s102-20261205/atax | 4 | CERTIFIED_DUPLICATE | 49:0 | 0/0/0 | 1/12/1 | 2 | 0/0 |
| r31c-remaining-s102-20261205/atax | 5 | CERTIFIED_DUPLICATE | 58:0 | 0/0/0 | 1/12/1 | 2 | 0/0 |
| r31c-remaining-s102-20261205/atax | 6 | CERTIFIED_DUPLICATE | 67:0 | 0/0/0 | 1/12/1 | 2 | 0/0 |
| r31c-remaining-s102-20261205/fdtd-2d | 1 | CERTIFICATION_REJECTED | 13:0 | 0/0/0 | 1/7/1 | 2 | 0/0 |
| r31c-remaining-s102-20261205/jacobi-2d | 1 | CERTIFICATION_REJECTED | 13:0 | 0/0/0 | 1/5/1 | 2 | 0/0 |
| r31c-remaining-s102-20261205/jacobi-2d | 2 | CONFIRMED | 31:0 | 1/1/1 | 1/8/1 | 2 | 4/4 |
| r31c-remaining-s102-20261205/jacobi-2d | 3 | CERTIFIED_DUPLICATE | 40:0 | 0/0/0 | 1/8/1 | 2 | 0/0 |
| r31c-remaining-s102-20261205/jacobi-2d | 4 | CERTIFIED_DUPLICATE | 49:0 | 0/0/0 | 1/8/1 | 2 | 0/0 |
| r31c-remaining-s102-20261205/jacobi-2d | 5 | CERTIFIED_DUPLICATE | 58:0 | 0/0/0 | 1/8/1 | 2 | 0/0 |
| r31c-remaining-s102-20261205/jacobi-2d | 6 | CERTIFICATION_REJECTED | 67:0 | 0/0/0 | 1/5/1 | 2 | 0/0 |
| r31c-last2-retry1-s102-20261205/seidel-2d | 1 | CERTIFICATION_REJECTED | 13:0 | 0/0/0 | 1/4/1 | 2 | 0/0 |
| r31c-last2-retry1-s102-20261205/seidel-2d | 2 | CERTIFICATION_REJECTED | 22:0 | 0/0/0 | 1/4/1 | 2 | 0/0 |
| r31c-last2-retry1-s102-20261205/seidel-2d | 3 | CERTIFICATION_REJECTED | 46:0 | 0/0/0 | 1/6/1 | 2 | 0/0 |
| r31c-last2-retry1-s102-20261205/seidel-2d | 4 | CERTIFICATION_REJECTED | 46:1 | 0/0/0 | 1/6/1 | 2 | 0/0 |
| r31c-last2-retry1-s102-20261205/seidel-2d | 5 | CERTIFICATION_REJECTED | 46:2 | 0/0/0 | 1/7/1 | 2 | 0/0 |
| r31c-last2-retry1-s102-20261205/seidel-2d | 6 | CERTIFICATION_REJECTED | 46:3 | 0/0/0 | 1/7/1 | 2 | 0/0 |
| r31c-last2-retry1-s102-20261205/seidel-2d | 7 | CERTIFICATION_REJECTED | 55:0 | 0/0/0 | 1/4/1 | 2 | 0/0 |
| r31c-last2-retry1-s102-20261205/seidel-2d | 8 | BATCH_NOT_INDEPENDENT | 60:0 | 0/0/0 | 0/0/0 | 0 | 0/0 |
| r31c-last2-retry1-s102-20261205/seidel-2d | 9 | CERTIFICATION_REJECTED | 69:0 | 0/0/0 | 1/4/1 | 2 | 0/0 |

## 各运行核对

- r31c-sentinel-s102-20261204/covariance: 1 候选；所有轮累计字段匹配=True；末尾 ledger={"B": 1, "V": 1, "E": 1, "g3_binder_calls": 1, "native_legality_calls": 20, "native_prefix_replay_steps": 1, "state_cert_seconds": 0.4823757540002589}。
- r31c-sentinel-s102-20261204/gemm: 12 候选；所有轮累计字段匹配=True；末尾 ledger={"B": 9, "V": 9, "E": 9, "g3_binder_calls": 10, "native_legality_calls": 129, "native_prefix_replay_steps": 23, "state_cert_seconds": 3.321848916000363}。
- r31c-remaining-s102-20261205/3mm: 1 候选；所有轮累计字段匹配=True；末尾 ledger={"B": 1, "V": 1, "E": 1, "g3_binder_calls": 1, "native_legality_calls": 16, "native_prefix_replay_steps": 1, "state_cert_seconds": 0.4092871120001291}。
- r31c-remaining-s102-20261205/atax: 6 候选；所有轮累计字段匹配=True；末尾 ledger={"B": 1, "V": 1, "E": 1, "g3_binder_calls": 6, "native_legality_calls": 72, "native_prefix_replay_steps": 6, "state_cert_seconds": 1.1232369789995573}。
- r31c-remaining-s102-20261205/fdtd-2d: 1 候选；所有轮累计字段匹配=True；末尾 ledger={"B": 0, "V": 0, "E": 0, "g3_binder_calls": 1, "native_legality_calls": 7, "native_prefix_replay_steps": 1, "state_cert_seconds": 0.2845612709998022}。
- r31c-remaining-s102-20261205/jacobi-2d: 6 候选；所有轮累计字段匹配=True；末尾 ledger={"B": 1, "V": 1, "E": 1, "g3_binder_calls": 6, "native_legality_calls": 42, "native_prefix_replay_steps": 6, "state_cert_seconds": 1.6655810089996521}。
- r31c-last2-retry1-s102-20261205/seidel-2d: 9 候选；所有轮累计字段匹配=True；末尾 ledger={"B": 0, "V": 0, "E": 0, "g3_binder_calls": 8, "native_legality_calls": 42, "native_prefix_replay_steps": 8, "state_cert_seconds": 3.2271344289993067}。

## 终态补充字段与完成核验

7 处 CANDIDATE_FINISHED 与 ROUND_FINISHED 内容差异仅为 transition.reason 和 state_decision 的事后补充；费用、callback 与状态未变，详见 JSON finished_round_enrichments。7 个运行的最终 ledger 全字段也与逐候选费用相加一致。全部 36 个候选有唯一 reservation，未发现遗漏、重复终态或费用重复累加。13 个测量候选均有 B/V/E 文件凭据，52 个引用文件的存在性及 SHA-256 全部通过。
