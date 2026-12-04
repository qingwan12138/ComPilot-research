# R3.1C.1 本地动态接线与回执闭环

本轮仅本地离线。所有模拟轨迹是 Mock/file-backed doubles，不是原生性能证据；未连接云机、调用模型或执行原生编译/测速。

## 本地门控

| 门控 | 实现与验证范围 |
|---|---|
| C1 | 每次请求基于当前认证 State 重建 CSE；所有在线状态 native NOT_PROBED / tested=0；静态 G2 条件独立复算。 |
| C2 | wire state_version 使用 serial；完整 program/state/certificate 身份绑定历史证据；同树 Parallelize 不继承 ROOT 探测。 |
| C3 | B/C 共用 Session 与 Foundations；最终 wire 再净化；关闭 CSE 保留原请求格式。 |
| C4 | baseline 实际 1T/primary 与 candidate 实际 1T或4T 分离；configured_threads 与允许亲和集合另按冻结契约核验。 |
| C5 | verifier seed/input_mode 锁定；完整 cohort_outcomes 保留中间 UNCONFIRMED；正常噪声不终止或推进。 |
| C6 | POST/candidate/编译预登记，V/E 在原生调用前登记；JSONL flush+fsync；异常保留既有成本。 |
| C7 | PASS；真实 tokenizer 计数，逐项核验输入 + 512 ≤ 8192。 |
| C10 | 默认只打印计划；执行须 Linux、干净提交、新目录/模型回执与预检；Sentinel 后人工验收，禁止自动续跑。 |

## 真实模型 tokenizer 统计

模型 `Qwen/Qwen2.5-Coder-7B-Instruct`；revision `c03e6d358207e414f1eca0bb1891e29f1db0e242`。本地模式严格 local_files_only，四文件指纹见 JSON。完整请求采用冻结 make_messages 与真实 program.json；仅经授权预先下载四个 tokenizer 文件，计数阶段完全离线，不加载权重或执行推理。

| 算子 | 基础请求 | CSE 增量 | 完整首轮 | Compact | 模拟1/3/5轮增长 | 预留512后最小余量 | 状态 |
|---|---:|---:|---:|---:|---|---:|---|
| gemm | 2088 | 1081 | 3169 | 1072 | 3228/3368/3508 | 4172 | PASS |
| 3mm | 2849 | 1576 | 4425 | 1567 | 4484/4624/4764 | 2916 | PASS |
| atax | 2196 | 1096 | 3292 | 1087 | 3351/3491/3631 | 4049 | PASS |
| covariance | 2842 | 1596 | 4438 | 1587 | 4497/4637/4777 | 2903 | PASS |
| jacobi-2d | 2274 | 1150 | 3424 | 1141 | 3483/3623/3763 | 3917 | PASS |
| fdtd-2d | 2651 | 1430 | 4081 | 1421 | 4140/4280/4420 | 3260 | PASS |
| seidel-2d | 2076 | 966 | 3042 | 957 | 3101/3241/3381 | 4299 | PASS |
| cholesky | 2318 | 1226 | 3544 | 1217 | 3603/3743/3883 | 3797 | PASS |

800–1500 仍为 Compact 软目标，不截断。表中 CSE 增量是开启/关闭完整请求之差，Compact 列是独立规范 JSON 的 tokenizer 编码长度，两者口径不同。余量按首轮及模拟1/3/5轮最大输入再预留512计算；只保证表列场景，不保证任意真实后续轨迹。模拟仍使用 ROOT 树，只增长反馈与保留状态，未伪称真实变换后请求。线上每次实际发送前继续执行8192窗口硬检查。
真实 tokenizer 实现与包版本：`Qwen2TokenizerFast`，`{"jinja2": "3.1.6", "tokenizers": "0.22.2", "transformers": "4.57.6"}`。本次只下载 tokenizer.json、tokenizer_config.json、vocab.json、merges.txt，均位于仓库外；逐文件下载源、大小与实算 SHA-256 见 JSON files_verified。无权重下载、无模型运行时。

## 动态多步接线示例（Mock）

`S0(depth0) → 同父 Tile2D 四候选 S1/S2/S3/S4 → S2(depth1)胜出 → Interchange S5(depth2) → Parallelize S6 后探索深度耗尽回退 S2 → 显式选择 S5 + Reverse → S7(depth3)`。
每轮协议编号分别为 0、2、5、2、7；不把深度 1/2/3 写入 wire。测试核验同父隔离、退款为零、incumbent 门限与保留状态重选。所有模拟时间仅服务状态机测试，不是实验结果。
动态 CSE 使用当前 State 的树/owner/alias/bound。静态结构通过不等于原生合法；未匹配完整证书的访问元数据保持 UNKNOWN。Compact 展示参数状态数量、访问表达式（只有存在绑定证据时）与 L0/L1 条件；完整目标保留 Detailed。

## 在线访问元数据接线核查

核查结论：当前在线 ROOT 及变换后状态的 Compact 访问表达式均为 UNKNOWN（expressions 为空）。Session.request() 调用 build_cse 时未传 record，program.json 也未被转入 CSE。只有显式传入且匹配完整 program/state/certificate 的 record.semantics.dependence_information.data 才会生成访问表达式。
报告 archive_access_example 是封存证据示例，不代表在线 Compact 已接入访问语义。原始带注释程序文本仍经 runtime.program_description 进入基础请求，但不是当前变换后访问元数据。本轮仅记录接线事实，未为避免 UNKNOWN 而绕过身份校验或修改核心逻辑。

## 分批执行方案（本轮未执行）

冻结新 seed=101，MEDIUM，单模型 p0-qwen；继承 R2 8192 上下文、512 输出预算、temperature=1、top_p=1。每算子 6 HTTP / 12 candidate，任一耗尽停止。
Sentinel：gemm + covariance，24 candidates / 12 HTTP；人工确认后 remaining：其余6开发算子，72 / 36；总上限96 / 48。无留出集。
默认离线：`python -B m3m4-sandbox/scripts/run_r3_1c.py --stage sentinel`。
未来上机命令（须另行批准）：
```sh
taskset -c 1,3,5,7 python -B m3m4-sandbox/scripts/run_r3_1c.py --stage sentinel --execute --out <fresh-external-dir> --snapshot <frozen-snapshot> --pilot <frozen-pilot> --tokenizer <verified-local-tokenizer> --gpu-receipt <fresh-receipt> --receipt-nonce <fresh-nonce> --reference-environment <accepted-environment>
# 人工审核 Sentinel PASS 后，使用全新目录并添加：
# --stage remaining --sentinel-reviewed --sentinel-gate <sentinel-dir>/r3-1c-gate.json
```
预检复用冻结 GEMM/3mm 1T/4T 噪声控制，计划300次计时，包括 Sentinel 前的 3mm 环境控制。它不是第二批在线 run，不发 LLM、不耗在线候选预算。PREFLIGHT_STARTED 先落盘，物理成本独立保留于原始噪声回执，缺失成本标 UNKNOWN。
任何预检、证据或 Finalizer 失败立即停止并保留产物；无选择性重跑，覆盖不足 UNKNOWN 也不自动推进。原生入口尚未实机验收，须 Review 后进行 Sentinel。

## R3.2 公平性登记

当前在线一律 NOT_PROBED，不注入历史原生预探测；正式 B/C 消融前仍须冻结历史预探测成本归属，或保持零额外预探测口径。

## 冻结与回归

此前 R3.1C.1 全量本地 pytest：1031 passed / 5 skipped / 190 subtests；本次 tokenizer 收尾仅复跑受影响测试，67 passed（含新增6项窗口边界测试），未声称重跑全量。隔离检查、R3.0A 1928/1928文件回归、R3.1A 8开发算子回归及历史 e217780 的 R3.1B --check 均 PASS。
冻结 R2、P v2、状态阈值与基础 Prompt 对 e217780 零差异。原 R3.1B 报告保持不动，其逐字节回归在 e217780 独立 checkout 执行；本阶段使用本脚本 --check。
归档 SHA-256 `a347cd08063575cc4ef1d665617ab693b68ff591c3608856626e55977a761aaf` 读前/读后匹配。仅解析开发集24个指定成员；路径与逐成员摘要见 JSON。全量历史 pytest 仍按既有授权运行。
