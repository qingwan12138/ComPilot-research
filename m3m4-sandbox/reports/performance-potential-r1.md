# 独立低成本性能潜力探索 R1

状态：DRY_RUN_PASS；新原生执行：False；HTTP/LLM：0。

本轮以真实性能为目标，不宣称创新；冻结正式框架和原始归档作为只读输入。

| 算子 | 初始槽 | 历史复用槽 | 本轮独立终验 |
|---|---:|---:|---|
| gemm | 16 | 1 | UNKNOWN |
| 3mm | 16 | 7 | UNKNOWN |

原生性能、G3、编译、数值验对与新 Finalizer 均为 UNKNOWN。离线候选生成成功不代表真实性能验证成功。

## 现有证据能回答什么

本地 M2 检查仅找到方案、预算与暂停记录，未找到已完成的原始参数搜索池；这是对所检查目录的结论，不代表其他归档不存在。

| 历史回合 | 调度前缀 | 历史搜索加速比 |
|---|---|---:|
| 29-gemm-MEDIUM-s71-A+G:r1 | `comp00.Parallelize(L0)` | 1.304497× |
| 29-gemm-MEDIUM-s71-A+G:r2 | `comp00.Parallelize(L0) + comp00.Unroll(L1,4)` | 1.341504× |
| 29-gemm-MEDIUM-s71-A+G:r3 | `comp00.Parallelize(L0) + comp00.Unroll(L1,4) + comp01.Tile2D(L1,L2,30,7)` | 1.467522× |
| 29-gemm-MEDIUM-s71-A+G:r5 | `comp00.Parallelize(L0) + comp00.Unroll(L1,4) + comp01.Tile2D(L1,L2,30,7) + comp01.Tile2D(L1,L2,30,7)` | 3.434915× |
| 30-gemm-MEDIUM-s71-D+G:r1 | `comp00.Parallelize(L0)` | 1.312860× |
| 30-gemm-MEDIUM-s71-D+G:r20 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,10,10)` | 3.320906× |
| 30-gemm-MEDIUM-s71-D+G:r24 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,10,10) + comp00.Unroll(L1,10)` | 3.324549× |
| 30-gemm-MEDIUM-s71-D+G:r29 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,10,10) + comp00.Unroll(L1,4)` | 3.244146× |
| 03-3mm-MEDIUM-s37-D+G:r1 | `comp00.Parallelize(L0) + comp02.Parallelize(L0)` | 1.984061× |
| 03-3mm-MEDIUM-s37-D+G:r3 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0)` | 3.641866× |
| 03-3mm-MEDIUM-s37-D+G:r4 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0) + comp01.Unroll(L2,10)` | 4.018150× |
| 03-3mm-MEDIUM-s37-D+G:r9 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0) + comp01.Tile2D(L0,L1,4,8)` | 3.617382× |
| 03-3mm-MEDIUM-s37-D+G:r10 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0) + comp01.Tile2D(L0,L1,4,8) + comp00.Reverse(L1)` | 3.598358× |
| 03-3mm-MEDIUM-s37-D+G:r18 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0) + comp01.Tile2D(L0,L1,4,8) + comp00.Tile2D(L0,L1,4,8)` | 3.537368× |

上述均为旧的搜索期配对回执，不能冒充本轮测量或独立终验。原始 checkpoint 路径、SHA-256、状态 ID 与完整回执在 JSON 的 historical_audit 中。

GEMM：D+G/seed71 r20 在外层并行上仅加一次 Tile2D 即达 3.320906×；随后初始化 Unroll 的 r24 为 3.324549×，当前记录不支持把主要收益归于 Unroll。另一路单次 Tile 为 1.467522×、连续两次 Tile 为 3.434915×，说明结构与参数交互不能从一次好点外推。

3mm：D+G/seed37 的两区域并行为 1.984061×，补齐三个区域为 3.641866×，再加局部 Unroll 为 4.018150×（终验 4.002512×）。全区域并行的重要性已有充分证据，局部变异有正向案例，但同轨迹另外的 Tile/Reverse 并未提高性能。

历史 A+ 最好独立终验：GEMM 1.324392×，3mm 3.640683×。Stage 2B.1 已确认 3mm 全区域 L0 并行约 3.6×，恢复候选与 A+ 的 ELF 相同；不重复证明恢复，不称为新性能发现。

## 本轮有限候选与缺失证据

GEMM 的静态边界为 240×220；由统一因子规则得到 [2,10,48,240] × [2,10,44,220]，共 16 点。第 6 点自然覆盖旧 r20 的 (10,10)，没有将冠军参数传入生成器。其余 15 点原生合法性与性能仍 UNKNOWN，不能把覆盖一个旧好点称为成功率 1/16，也不能称为盲测复现。

3mm 自动发现 3 个原生区域，选出 7 个非空 L0 子集和 9 个包含 L1 的组合。16 个槽中 7 个有精确前缀的历史有效测量，直接引用而不补跑；其中两种 L1 组合已有明显慢化证据。其余 9 个组合仍待原生验证。32 个初始候选均通过离线冻结 G2/前置条件/批次检查，G3 不由此推断。

各算子最多 8 个局部变异，须在取得本轮初始阶段实测后生成，不提前用历史冠军代替实测赢家。为区分参数收益，GEMM 的已知网格好点单列同机终验对照；其复验成本明确登记，不占用额外新候选、不获新发现记分。

值得下一步验证的是：边界驱动参数实例化能否在多个网格点稳定超过 A+；区域覆盖之后的小范围变异是否有重复可得的增益。是否接入在线框架应等这些实测，当前只支持继续小预算探索。

历史结果仅用于证据复用和预定阳性对照，不输入参数生成。历史复用不进入本轮计时排名；初始/局部候选、认证失败、重复及编译失败均占预算槽。
本轮原始配对样本、完整状态/原生回执、ELF、逐项成本及冻结输入前后指纹见同目录 JSON 与 evidence-inventory.json。
单轮小预算只给出指定范围内的命中情况；不能据此声称跨任务鲁棒性。相对 A+ 的微小点估计差异不等于显著提升。

借鉴范围：[Reasoning Compiler](https://arxiv.org/html/2506.01374v1) 的提议/应用分工、[Ansor](https://arxiv.org/abs/2006.06762) 的分层空间、[LOOPer](https://arxiv.org/abs/2403.11522) 对多循环巢的覆盖。本轮没有复现它们的 LLM、Cost Model 或树搜索，也不声称新的原创模块。

## 本地验收与执行边界

用户确认云端已关机后，本轮只使用本地资产。本机为 Windows / Intel Core i7-8700，WSL 不可用；没有将本机结果替代 c9i 结果，没有新原生测速。独立脚本的原生分支尚未实机验收。

本地相关测试：133 passed、1 skipped、5 subtests passed。32 个初始候选通过冻结 G2/结构/批次检查。原始 Stage 2A 的 2786 个文件与压缩包、Stage 2B.1 的 340 个证据条目与压缩包均核验；正式框架与已有报告无改动。仅新增本轮脚本、测试、执行规格及两份报告，未提交或推送。

机器可读报告保留独立脚本的原始输出；本 Markdown 增补此验收说明。完整本地证据保存于 `ComPilot-Performance-Potential-R1-20261203`，包内保留脚本、测试、预定规则、逐候选信息、历史原始回执引用/指纹、测试日志、平台核验和完整性清单。
