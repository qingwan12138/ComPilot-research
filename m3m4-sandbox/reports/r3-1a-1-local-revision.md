# R3.1A.1 定向修订与本地验证

基于 `70c2e2c`，分支 `research/r3-1-cse`。结论：本地 PASS，等待 Review；未启动 R3.1B/C。纯离线，云机连接、LLM 请求、原生编译/测速均为 0。

| 修订 | 实际行为与验证 |
|---|---|
| P0-1 原始统计复算 | 从已校验 ELF、绑核、线程和 baseline 身份的 `times.jsonl` 重建配对。至少 3 blocks；speedup 为 `median(baseline/candidate)`，scaled MAD 为 `1.4826 × median(abs(ratio-speedup))`，噪声为 `abs(speedup-1) <= max(0.01, 2*scaled_MAD)`。与冻结 `measure.summarize` / `native_runner._timed` 一致；不把 selector 的 log reward 当 speedup。哈希同步重写但统计篡改、1/2 blocks 均拒收。 |
| P0-2 正常未确认与异常分流 | 完整证据复算一致的 UNCONFIRMED 保留原回执、B/V/E 成本及模型反馈，继续搜索；不推进 active、不更新 incumbent、不缓存，也不因该噪声结果触发探索分支回退。非法/缺失/篡改/不一致证据仍停止，异常前成本保留。候选预算照常扣减，未改状态推进阈值。 |
| P0-3 完整缓存身份 | 缓存键包含 ELF SHA、十维运行时身份及完整 typed `MeasurementCacheKey.digest`。命中时旧与当前候选 identity 均重新校验回执。同 ELF、不同 kernel identity 不命中；不同编译器状态身份不合并。 |
| P1 verifier 完整契约 | 校验冻结 specs 的 buffer 顺序、迭代步数、reference SHA、LIVE/TOL、两次 trial、所有原有 checks、缓冲区角色、输出确定性、不可变输入哈希、残差及边界/最终时间步覆盖。数值计算仍由冻结 verifier 执行，本模块仅校验回执；不重新执行验对、不另建验证器。 |

## 本地证据

- 新增 23 个用例。初始 11 个漏洞用例在修复前全部失败，修复后全部通过。
- 全量 pytest：**970 passed、5 skipped、190 subtests passed**，167.39 秒。最终定向回归（证据、适配器异常成本等）：**103 passed、1 skipped**。跳过项沿用本地环境限制，未改冻结测试。
- 八个开发算子的既存真实 verifier 回执全部通过新契约校验，各自删减 checks 的负例均拒收。未使用四个留出算子的回执或做规则调参。
- `regress_r3_1a.py --check`：PASS；Covariance 指定 **8/8**，FDTD 原 **18** 条、Jacobi 原 **12** 条拒绝边界全部保留。
- `regress_r3_offline.py --check`：PASS；仍为 **29** 条完全重复、**2** 条部分重复，5 cohorts、6/6 首轮配对请求一致。封存 **1,928/1,928** 文件逐一复算通过。
- `check_r3_isolation.py`：PASS，原 R2 freeze checker 在干净 `d77c013` checkout 中 PASS；P v2 blob 保持 `75bb78d53bbd2ba4dce83e8a23d3a5e711e91628`。
- R2.2 包 SHA-256：`b160edae71c77948aa0985cb95fa07d025eca31d02781f776016ec7edbaef18f`；R3.0B/C 包：`a347cd08063575cc4ef1d665617ab693b68ff591c3608856626e55977a761aaf`。离线回归读前读后均一致。

本次仅改 `r3/evidence.py`、`r3/filters.py` 的 ELF 缓存段、`r3/pipeline.py` 的回执处理及对应测试/本报告。原解析归一化与逐动作过滤未改；R2、P v2、阈值、Prompt、manifest 与历史归档零修改。

信任边界不变：运行时所有者必须在提案前带外锁定 manifest 与文件摘要；离线哈希/回执校验不是对恶意运行时伪造全部原始证据的远程证明。本轮未提供在线运行时采集器。
