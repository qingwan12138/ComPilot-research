# R2 原生 Smoke 验证报告（3663bcd）

日期：2026-12-03。**最终裁决：UNKNOWN，未放行正式 24-run Pilot。**
8 组均完成，8/8 Finalizer PASS；环境和噪声 PASS。覆盖闸门不满足，入口按设计退出 1。没有补跑、扩大预算或修改冻结实现。

## 实验规格与预算

- 代码：`3663bcd92400a893566cbe38c33d6c5ffaae8941`；两端工作区干净。
- GEMM / 3mm MEDIUM × A/B/C/D，Seed=5；每 run HTTP≤3（D=0）、候选≤4。
- 实际 HTTP **16/18**，候选 **24/32**，Token **38162**；无超支。
- CPU：8.136.215.49，6982P-C，8 vCPU / 4 物理核 / SMT×2，L3 504 MiB；控制/编译核 1,3,5,7，计时核 [4,2,6,0]、主核4。
- GPU：RTX4090；vLLM0.11.2 / torch2.9.0+cu128 / transformers4.57.6；Qwen2.5-Coder-7B-Instruct 冻结 revision，8192上下文。新 nonce 回执与所有权重/Tokenizer摘要校验通过。
- CPU 环境恢复自检、冻结库指纹、真实 Target、独立进程 flock 均通过。模型服务依赖的 setuptools 使用80.9.0满足vLLM约束，旧冻结源码/清单未改。

## 8 组结果

| 算子 | 臂 | HTTP | 候选 | 认证成功候选 | 搜索 B/V/E | Finalizer | 终验加速比 | 原生覆盖 |
|---|---|---:|---:|---:|---|---|---:|---|
| gemm | A | 3 | 3 | 0 | 0/0/0 | PASS | 1.000000× | UNKNOWN |
| gemm | B | 3 | 3 | 1 | 1/1/1 | PASS | 1.312849× | PASS |
| gemm | C | 3 | 3 | 0 | 0/0/0 | PASS | 1.000000× | UNKNOWN |
| gemm | D | 0 | 4 | 4 | 4/4/4 | PASS | 2.609404× | PASS |
| 3mm | A | 3 | 2 | 1 | 1/1/1 | PASS | 1.000000× | PASS |
| 3mm | B | 3 | 2 | 2 | 2/2/2 | PASS | 1.000000× | PASS |
| 3mm | C | 1 | 4 | 4 | 4/4/4 | PASS | 1.000000× | PASS |
| 3mm | D | 0 | 3 | 3 | 3/3/3 | PASS | 3.596114× | PASS |

搜索 B/V/E 不含 baseline 初始化和 Finalizer 额外成本；完整原始账本另行保留。单次 Seed5 Smoke 不报告 @30、Best-of-3 或显著性结论。Finalizer 对基线返回1×也是有效终验，不能代替搜索候选覆盖。

## 噪声门控

| 组别 | block 中位数最大偏离 | 50点 IQR/中位数 | 结果 |
|---|---:|---:|---|
| 3mm/1T | 0.2152% | 0.5105% | PASS |
| 3mm/4T | 0.6431% | 0.8785% | PASS |
| gemm/1T | 1.0606% | 1.4304% | PASS |
| gemm/4T | 0.2146% | 1.2672% | PASS |

冻结阈值：最大偏离严格<2%，IQR比严格<1.5%；每组5 blocks × (5 warmup +10 samples)，共300次计时，区间重叠0。

## 未放行的直接原因

1. GEMM A：候选1 `comp00.Tile2D(L0,L1,16,10)` 的 C_out 不共享请求的 L1；候选2 `comp00.Interchange(L0,L1)` 的计算作用域与原生迭代器归属不一致；候选3词法拒收。三次搜索均未进入完整B/V/E。
2. GEMM C：前两次请求包含 `comp01.Parallelize` 的 L2 角色，冻结规则只支持 L0/L1，均为 STRUCTURE_CONFLICT；第三次回复 deltas 为 `["<one action string>"]`，INVALID_SUBMISSION。没有 Tile 参数扩展执行见证，P覆盖UNKNOWN。
3. 因此 `native_coverage=false`、`p_expansion_coverage=false`，`token_accounting=true`；总 gate=UNKNOWN，experiment-end=FAIL（coverage UNKNOWN），不是噪声或数值验对失败。

## P 非原始参数执行见证

3mm C 第一轮原始动作是 `comp01.Tile2D(@S0.comp01.i,@S0.comp01.l,8,16)`。同一cohort c1、同一父状态独立执行四个候选；下列三个非原始参数候选均CERTIFIED、编译成功、VALID且有真实配对计时。无需性能提升。GEMM C没有见证。

- 候选2（index=1）：`comp01.Tile2D(@S0.comp01.i,@S0.comp01.l,180,190)`；计时状态CONFIRMED；搜索加速比0.9847076976786584。
  ELF SHA-256：`c6c9b8c4c17d2dea2ab203725f2c507783608fcd4fdaf08aac449522e92dad31`。
  计时索引：`runs/smoke-3mm-MEDIUM-s5-C/native/run/paired-2ttj9yed/times.jsonl`；SHA-256：`e1a8dc2960006d7da4bb2de95b2dd31f1168f198648f52710916f6a14f808045`。
- 候选3（index=2）：`comp01.Tile2D(@S0.comp01.i,@S0.comp01.l,180,2)`；计时状态UNCONFIRMED；搜索加速比1.0109438361893186。
  ELF SHA-256：`f7652a5d6cf7ebc3483970ceba4cf1fb75bf45d1fc349d89d93e6c39cdffe2ed`。
  计时索引：`runs/smoke-3mm-MEDIUM-s5-C/native/run/paired-ev9ev4uy/times.jsonl`；SHA-256：`093faab5369ecf82c33e285190b846f0afb6f8408ee9e6f0d5d74cc4c9371720`。
- 候选4（index=3）：`comp01.Tile2D(@S0.comp01.i,@S0.comp01.l,2,190)`；计时状态UNCONFIRMED；搜索加速比0.9939324737290468。
  ELF SHA-256：`e256d83df8ee4cc91f8225fdaad4b31dad8282d9c4d2c82cb71fd1e76caa284c`。
  计时索引：`runs/smoke-3mm-MEDIUM-s5-C/native/run/paired-shh8699x/times.jsonl`；SHA-256：`64a426ae53fb6c75b9c68c17682de74d9924e43afa6dd0a4ffbf33cb0667a598`。

完整父状态ID、cohort、ELF路径与回执见 `r2-smoke-audit.json` 和原始 gate；本地已重新校验三个ELF及三个计时文件摘要。

## G v1.1 与拒绝专项审计

- 共13份规范化映射记录（包含D的确定性动作）；实际机械替换1次。3mm B候选2将 `comp01.Parallelize(L0)` 映射为 `comp01.Parallelize(@S1.comp01.i)`，随后CERTIFIED、VALID、CONFIRMED，完成真实B/V/E。证据：`runs/smoke-3mm-MEDIUM-s5-B/events.jsonl` 第13行映射及后续候选回执。其余记录无替换；不泛化为所有解析边界均已实机覆盖。
- 对归档全部JSON/JSONL/LOG/TXT检索 `TRANSITION_REJECTED`：0个文件命中，候选账本中同名状态0次。因此该专项无正例样本，不等于证明此类异常不会被隐藏。
- 对逐候选回执递归检查非空exception/fatal_status及HOOK_ERROR、ARTIFACT_UNAVAILABLE、INVALID等基础设施/验对失败标记；发现数量：0。
- GEMM A的两条rebind_required已有明确作用域解释；未发现其中隐藏基础设施故障。所有拒收的候选步号、日志行号及原因均记录于审计JSON。

## 复算、证据与下一步

- 原始日志→normalized-evidence.json：本地 `export_r2.py --check` PASS。
- normalized→summary/r2-evaluation.json/md：CPU和本地 `summarize_r2.py --check` 均逐字节PASS。
- 原始证据包：`compilot-r2-smoke-3663bcd-20261203.tar.gz`，SHA-256 `38c62142af05f9c7442a4bcf7744a10104b44befbf6e7dcc0070198c38f46554`；本地重算与CPU一致。
- 原始包包含请求/回复、状态/认证/成本账本、ELF、数值与配对计时、Finalizer、噪声/Target/flock、模型新鲜回执及服务日志；没有把UNKNOWN改成PASS。
- 运行分支与两端保持3663bcd；报告分支仅用于Review，不是新的实机验收代码。正式24-run未启动，任何后续实验需重新明确放行。
