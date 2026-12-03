# R1 原生 CPU 实验：COMPLETE

执行提交 e841980；CPU 8.136.215.49，Xeon 6982P-C / 8 vCPU / 4 核 / SMT×2。HTTP/LLM=0。冻结输入前后未变。

本次保留原定历史复用槽，不补发；仅冠军和预定对照执行独立 Finalizer，其他候选的搜索倍数不冒充终验。

## gemm

冠军 initial-14：终验 **3.861040×**。来源 `INDEPENDENT_SEARCH`。

| 槽位 | 调度/参数 | 性能倍数及口径 | 原生认证/数值 | Finalizer |
|---|---|---|---|---|
| initial-01 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,2,2)` | 1.563303 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-02 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,2,10)` | 1.222102 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-03 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,2,44)` | 1.984138 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-04 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,2,220)` | 1.308947 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-05 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,10,2)` | 2.598628 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-06 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,10,10)` | 3.314716 本轮对照终验 | 历史认证/VALID；本轮复用 | PASS（同调度对照） |
| initial-07 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,10,44)` | 2.260930 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-08 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,10,220)` | 1.324012 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-09 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,48,2)` | 3.098251 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-10 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,48,10)` | 3.640532 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-11 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,48,44)` | 2.571521 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-12 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,48,220)` | 1.317827 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-13 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,240,2)` | 2.555769 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-14 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,240,10)` | 3.978281 搜索 | CERTIFIED / VALID | PASS |
| initial-15 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,240,44)` | 3.184346 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-16 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,240,220)` | UNKNOWN | ELF_DUPLICATE | 未独立终验 |
| local-01 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,240,10) + comp00.Unroll(L1,4)` | 3.786361 搜索 | CERTIFIED / VALID | 未独立终验 |
| local-02 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,240,10) + comp01.Unroll(L0,5)` | UNKNOWN | CERTIFICATION_REJECTED | 未独立终验 |
| local-03 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,240,10) + comp00.Unroll(L1,5)` | 3.768278 搜索 | CERTIFIED / VALID | 未独立终验 |
| local-04 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,240,10) + comp00.Unroll(L0,2)` | UNKNOWN | CERTIFICATION_REJECTED | 未独立终验 |
| local-05 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,240,10) + comp00.Unroll(L1,8)` | UNKNOWN | CERTIFICATION_REJECTED | 未独立终验 |
| local-06 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,240,10) + comp01.Unroll(L0,8)` | UNKNOWN | CERTIFICATION_REJECTED | 未独立终验 |
| local-07 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,240,10) + comp00.Unroll(L1,2)` | 3.718499 搜索 | CERTIFIED / VALID | 未独立终验 |
| local-08 | `comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,240,10) + comp01.Unroll(L0,4)` | UNKNOWN | CERTIFICATION_REJECTED | 未独立终验 |

### 预定对照

| 对照 | 终验倍数 |
|---|---:|
| baseline | 1.0 |
| skeleton | 1.302225643132235 |
| historical_aplus_best | 1.3023374732586508 |
| positive_29-gemm-MEDIUM-s71-A+G | 3.394198474375193 |
| positive_30-gemm-MEDIUM-s71-D+G | 3.2338741983750077 |
| historical_grid_anchor | 3.314716259358074 |

所有尝试分布：`{'MEASURED': 17, 'HISTORICAL_REUSE': 1, 'ELF_DUPLICATE': 1, 'CERTIFICATION_REJECTED': 5}`。认证成本：`{'g3_binder_calls': 24, 'native_legality_calls': 387, 'native_prefix_replay_steps': 66, 'state_cert_seconds': 12.400488362999909}`。运行墙钟 70.268 秒。

| 噪声 | 最大块中位数偏差 | IQR 比 | 结果 |
|---|---:|---:|---|
| 1T | 0.4435% | 0.8749% | PASS |
| 4T | 0.3480% | 0.9611% | PASS |

## 3mm

冠军 local-06：终验 **4.178383×**。来源 `HISTORY_ANCHORED_LOCAL_IMPROVEMENT`。

| 槽位 | 调度/参数 | 性能倍数及口径 | 原生认证/数值 | Finalizer |
|---|---|---|---|---|
| initial-01 | `comp00.Parallelize(L0)` | 1.255045–1.270238 历史搜索 | 历史认证/VALID；本轮复用 | 未独立终验 |
| initial-02 | `comp02.Parallelize(L0)` | 1.376161 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-03 | `comp04.Parallelize(L0)` | 1.269824–1.269824 历史搜索 | 历史认证/VALID；本轮复用 | 未独立终验 |
| initial-04 | `comp00.Parallelize(L0) + comp02.Parallelize(L0)` | 1.984061–1.998301 历史搜索 | 历史认证/VALID；本轮复用 | 未独立终验 |
| initial-05 | `comp00.Parallelize(L0) + comp04.Parallelize(L0)` | 1.777876–1.777876 历史搜索 | 历史认证/VALID；本轮复用 | 未独立终验 |
| initial-06 | `comp02.Parallelize(L0) + comp04.Parallelize(L0)` | 2.008524 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-07 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0)` | 3.711791 本轮对照终验 | 历史认证/VALID；本轮复用 | PASS（同调度对照） |
| initial-08 | `comp02.Parallelize(L1) + comp04.Parallelize(L1)` | 0.291374 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-09 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L1)` | 0.615002 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-10 | `comp02.Parallelize(L1) + comp04.Parallelize(L0)` | 0.527236 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-11 | `comp00.Parallelize(L1) + comp02.Parallelize(L0)` | 0.605802 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-12 | `comp00.Parallelize(L1) + comp02.Parallelize(L0) + comp04.Parallelize(L1)` | 0.362304 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-13 | `comp00.Parallelize(L1) + comp04.Parallelize(L1)` | 0.315993–0.328765 历史搜索 | 历史认证/VALID；本轮复用 | 未独立终验 |
| initial-14 | `comp00.Parallelize(L1) + comp02.Parallelize(L0) + comp04.Parallelize(L0)` | 0.690170 搜索 | CERTIFIED / VALID | 未独立终验 |
| initial-15 | `comp00.Parallelize(L1) + comp02.Parallelize(L1) + comp04.Parallelize(L1)` | 0.230724–0.230724 历史搜索 | 历史认证/VALID；本轮复用 | 未独立终验 |
| initial-16 | `comp02.Parallelize(L0) + comp04.Parallelize(L1)` | 0.538867 搜索 | CERTIFIED / VALID | 未独立终验 |
| local-01 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0) + comp00.Tile2D(L0,L1,36,10)` | 3.151325 搜索 | CERTIFIED / VALID | 未独立终验 |
| local-02 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0) + comp02.Tile2D(L0,L1,10,42)` | 3.553904 搜索 | CERTIFIED / VALID | 未独立终验 |
| local-03 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0) + comp05.Tile2D(L1,L2,42,38)` | 3.892803 搜索 | CERTIFIED / VALID | 未独立终验 |
| local-04 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0) + comp01.Unroll(L2,5)` | 3.954466 搜索 | CERTIFIED / VALID | 未独立终验 |
| local-05 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0) + comp00.Unroll(L0,3)` | 3.626317 搜索 | CERTIFIED / VALID | 未独立终验 |
| local-06 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0) + comp03.Unroll(L2,8)` | 4.205178 搜索 | CERTIFIED / VALID | PASS |
| local-07 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0) + comp03.Unroll(L0,5)` | 3.603318 搜索 | CERTIFIED / VALID | 未独立终验 |
| local-08 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0) + comp05.Unroll(L2,2)` | 3.638944 搜索 | CERTIFIED / VALID | 未独立终验 |

### 预定对照

| 对照 | 终验倍数 |
|---|---:|
| baseline | 1.0 |
| skeleton | 3.7117910115624033 |
| historical_aplus_best | 3.7117910115624033 |
| positive_03-3mm-MEDIUM-s37-D+G | 3.996166809200005 |

所有尝试分布：`{'HISTORICAL_REUSE': 7, 'MEASURED': 17}`。认证成本：`{'g3_binder_calls': 31, 'native_legality_calls': 874, 'native_prefix_replay_steps': 76, 'state_cert_seconds': 25.570929546000002}`。运行墙钟 73.828 秒。

| 噪声 | 最大块中位数偏差 | IQR 比 | 结果 |
|---|---:|---:|---|
| 1T | 0.1588% | 0.3855% | PASS |
| 4T | 0.6971% | 1.0212% | PASS |

## 结论与边界

GEMM 初始槽有 4 个新测参数达到 3×： (48,2)、(48,10)、(240,10)、(240,44)；加上历史网格阳性对照 (10,10) 的本轮终验，共 5/16 槽有本轮 >=3× 证据。仅 (240,10) 与 (10,10) 有独立终验，不能称 5 个全部终验通过。局部变异未超过参数网格冠军。

3mm 初始组合未超过完整 L0 并行骨架；局部 comp03.Unroll(L2,8) 终验 4.178383×，同机完整并行骨架 3.711791×，历史 Unroll 阳性对照 3.996167×。这是已知好骨架上的局部改进。单次确认不构成跨任务显著性或原创性证据。

建议继续保留简单的边界参数实例化、区域覆盖与少量局部变异，暂不增加复杂在线框架。

## 验收与归档

修复回归 60 passed、3 subtests passed。完整产物 705 个登记文件均本地逐项核验。原始脚本 JSON/Markdown 仍完整保留在包内；本报告重新整理原生表格，避免原始模板中的离线 UNKNOWN 段落被误解为最终状态。

证据包 SHA-256：`f9d04464d293e772fde12cb39708878acdc6091526b00a813570f1e405860f08`。CPU 保持空闲，未自动释放。
