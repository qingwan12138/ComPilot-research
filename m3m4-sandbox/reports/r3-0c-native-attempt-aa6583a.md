# R3.0B / R3.0C aa6583a 原生首轮现场报告

结论：环境与噪声 PASS；两入口接线阻断，不能形成机制或性能结论。用户随后授权“修”，本报告只记录原 aa6583a 首轮，后续新提交/新输出单独记录。

## 环境与同开机对照

- boot_id：`adfdaf3d-05bb-4797-80b2-9168afeda1e4`，B 实机预检与 C 入口失败后的人工观察完全一致。
- CPU：Xeon 6982P-C，8 vCPU / 4 物理核 / SMT×2；L1D 48 KiB、L1I 64 KiB、L2 2 MiB、L3 504 MiB、Cache Line 64 B。
- 两次启动命令均 taskset 1,3,5,7；冻结实际计时亲和性 4,2,6,0（primary_cpu=4）。C 未进入运行时，不能把人工观察当作 C 内部测量契约验收。
- B 共享库与 C 后人工观察逐路径 SHA-256 一致，整个映射规范化摘要 `26af917d29eed2dc25d82bd8118aa5572ed0dc4e15ac3e6a29de34d7edcdab81`；完整映射在 JSON。
- B GEMM/3mm 实际 Target：x86-64-linux-avx-large_buffers-sse41；flock 独立进程互斥通过。C 入口退出，未产生内部 environment.json/Target 回执。

| 噪声项 | 最大块中位数相对偏差 | 原始 IQR 比例 | 结果 |
|---|---:|---:|---|
| gemm/1T | 0.246% | 0.621% | PASS |
| gemm/4T | 0.690% | 1.351% | PASS |
| 3mm/1T | 0.254% | 0.411% | PASS |
| 3mm/4T | 0.132% | 0.784% | PASS |

4/4 PASS，共 300 次原生 timer 调用；计时间隔无重叠。来源：B 包 `r3-0b/preflight.json` 与 `noise/*/noise-*T.json`。

## R3.0B 五组同父对照

| cohort | 计划槽 | 候选原生执行 | Finalizer |
|---|---:|---|---|
| 01-gemm-MEDIUM-s17-C/c10 | 8 | 初始化失败，0 候选 | 未运行 |
| 08-gemm-MEDIUM-s89-C/c1 | 8 | 未开始 | 未运行 |
| 08-gemm-MEDIUM-s89-C/c7 | 8 | 未开始 | 未运行 |
| 08-gemm-MEDIUM-s89-C/c13 | 8 | 未开始 | 未运行 |
| 24-3mm-MEDIUM-s17-C/c6 | 8 | 未开始 | 未运行 |

根因：`run_r3_0b_replay.py:native_args` 传 budget_limit=0；冻结 `m3_search/controller.py:49-53` 要求正数。第一组 open_native 已建立未调度基线 B/V/E，随后 NativeRuntime 构造 Config 失败；不能把基线计时当作计划候选结果。
原始证据：B 包 `r3-0b/result.json`、`01-gemm-MEDIUM-s17-C-c10/result.json`、该组 `native/run/unscheduled/candidate.json`。噪声 GEMM/3mm 各自基线另存，三份基线均 B=V=E=1。
Unroll(110)/(90)、Tile2D 内点、Tile3D c7 的合法率/性能均 UNKNOWN。非原参数超过原参数/父状态或刷新 incumbent：未观察到（计划候选未执行，不是负性能证据）。

## R3.0C 十二算子

| 分组 | 算子 | MEDIUM ROOT B/V/E | LARGE ROOT | 8 原语 | P 四类 |
|---|---|---|---|---|
| 开发 | gemm | UNKNOWN/未运行 | 未运行 | 未探测 | 无观测 |
| 开发 | 3mm | UNKNOWN/未运行 | 未运行 | 未探测 | 无观测 |
| 开发 | atax | UNKNOWN/未运行 | 未运行 | 未探测 | 无观测 |
| 开发 | covariance | UNKNOWN/未运行 | 未运行 | 未探测 | 无观测 |
| 开发 | jacobi-2d | UNKNOWN/未运行 | 未运行 | 未探测 | 无观测 |
| 开发 | fdtd-2d | UNKNOWN/未运行 | 未运行 | 未探测 | 无观测 |
| 开发 | seidel-2d | UNKNOWN/未运行 | 未运行 | 未探测 | 无观测 |
| 开发 | cholesky | UNKNOWN/未运行 | 未运行 | 未探测 | 无观测 |
| 留出 | 2mm | UNKNOWN/未运行 | 未运行 | 未探测 | 无观测 |
| 留出 | mvt | UNKNOWN/未运行 | 未运行 | 未探测 | 无观测 |
| 留出 | durbin | UNKNOWN/未运行 | 未运行 | 未探测 | 无观测 |
| 留出 | ludcmp | UNKNOWN/未运行 | 未运行 | 未探测 | 无观测 |

根因：冻结 verify/bin 是指向 `/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/verify/bin` 的目录软链接；`run_r3_0c_census.py:60` 仅允许 root 内路径，因此在 inventory 阶段退出。原始命令包含 `--execute --large-root`；来源：C 包 `execution-context/r3-0c.log`、`launch.sh`、exit=1。没有运行任何算子 worker。
24 组 generator、initializer、C reference 与规范 SHA 一致；init/ref.so、time_kernel 均存在，路径/指纹见 `postrun-integrity.json`。此次是路径接口拒绝，不是资源缺失。Cholesky/FDTD-2D/Seidel-2D 没有原生动作回执，专题误拒原因仍 UNKNOWN，不能推断其兼容性。

## P v2 回执解释纪律

本轮无 P 回执，不以 0 次失败伪装 100% 兼容率。后续需按原始回执分别计数：① G2 PASS 但边界未知的安全回退；② 原提案 G2 拒收；③ 提案有效但无额外参数；④ 正常生成额外候选。没有 binder 认证时不得将 G2 PASS 称为原生合法。

## 封存与纪律

- 两端代码保持干净 aa6583a；P v2/R2/R3.0B/R3.0C 未改。原归档 SHA b160edae… 未变，1,928/1,928 文件核验通过。
- 0 LLM，未启动 GPU。首先后台运行 B，失败后停止自动链；因噪声已4/4通过，再按原授权原命令单独启动 C 一次。未重跑 B 或 C。`r3-0c.not-started` 是自动链停止时记录，后续 C 的独立命令/日志清楚保留其时序。
- 用户之后授权修复，后续尝试必须使用新提交、新输出目录，首轮不能覆盖。

| 包 | 文件逐项核验 | SHA-256 |
|---|---:|---|
| r3-0b-native-aa6583a-20261204.tar.gz | 130/130 PASS | `c037f8acae9d17ef018a10446d70912453f0b5df4a6b5c199c50fea03895d1c7` |
| r3-0c-native-aa6583a-20261204.tar.gz | 18/18 PASS | `6bb5b65f066583eeceed3a13b15b836dc10f776359b4cb6b9167dd6f3eb1c2da` |

证据包与清单位于同目录 `r3-0c-native-evidence-aa6583a/`。本地完整封存位于 Downloads/ComPilot-R3-Native-aa6583a-20261204。
