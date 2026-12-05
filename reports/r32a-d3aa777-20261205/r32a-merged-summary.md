# R3.2A 前段与续跑合并报告

分析覆盖 **24/24 轮、12/12 对**。原始独立终验确认 **23/24 轮、11/12 对**。经复核后按授权规则计入 **1** 轮 UNCONFIRMED。

UNCONFIRMED 的 1.0000× 是分析取值。原始 Finalizer 仍为 FAIL，最终确认加速比仍为空。任何找不到完整原始证明或无法核对身份的轮次均显示缺项。

## 四算子 B/C 汇总

| 算子 | 组 | 分析轮次 | 终验确认 | UNCONFIRMED | 分析几何均值 | 认证/计费 | 认证/尝试 | 重复/可定位 | 提前 STOP |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gemm | B | 3/3 | 3 | 0 | 1.0000 | 11/16 | 11/11 | 6/16 | 3/3 |
| gemm | C | 3/3 | 3 | 0 | 1.3097 | 25/37 | 25/26 | 10/37 | 2/3 |
| covariance | B | 3/3 | 3 | 0 | 2.2628 | 6/23 | 6/8 | 6/23 | 2/3 |
| covariance | C | 3/3 | 3 | 0 | 2.2656 | 4/21 | 4/4 | 4/21 | 3/3 |
| jacobi-2d | B | 3/3 | 3 | 0 | 1.0288 | 19/36 | 19/19 | 9/36 | 2/3 |
| jacobi-2d | C | 3/3 | 2 | 1 | 1.0000 | 8/22 | 8/10 | 8/22 | 3/3 |
| seidel-2d | B | 3/3 | 3 | 0 | 1.0000 | 16/32 | 16/31 | 14/32 | 3/3 |
| seidel-2d | C | 3/3 | 3 | 0 | 1.2086 | 8/26 | 8/17 | 0/26 | 3/3 |

认证率分别使用所有计费候选和已进入认证阶段的候选为分母。重复动作按完整父状态与保序、去空白后的动作分组。提前 STOP 要求两种预算在 STOP 时仍有余量。

## 上下文与物理开销

| 算子 | 组 | 超软阈请求 | 超硬阈结束 | 本地压缩前/后峰值 | 发送峰值 | 服务峰值 | 搜索 B/V/E | ROOT 认证四项 | 搜索认证四项 | 终验计时行 | Session 秒 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gemm | B | 0 | 0 | 6316/4648 | 4648 | 4699 | 5/5/5 | 0/12/0/7.2815 | 11/92/11/2.1327 | 144 | 43.490 |
| gemm | C | 20 | 0 | 13762/7393 | 7393 | 7450 | 16/15/15 | 0/12/0/7.3489 | 26/241/31/5.7270 | 144 | 91.728 |
| covariance | B | 4 | 0 | 7994/5304 | 5304 | 5355 | 4/4/4 | 0/30/0/7.8282 | 9/282/21/7.8668 | 144 | 61.767 |
| covariance | C | 21 | 0 | 9532/6761 | 6761 | 6771 | 4/4/4 | 0/30/0/7.8414 | 5/120/7/3.2626 | 144 | 60.359 |
| jacobi-2d | B | 4 | 0 | 8703/6571 | 6571 | 6679 | 13/12/12 | 0/12/0/7.5548 | 19/221/35/32.1422 | 144 | 138.082 |
| jacobi-2d | C | 11 | 0 | 12811/6906 | 6906 | 6920 | 7/7/7 | 0/12/0/7.5575 | 10/74/10/3.6900 | 202 | 71.416 |
| seidel-2d | B | 9 | 0 | 10596/7089 | 7089 | 7118 | 6/6/6 | 0/9/0/7.6985 | 31/188/31/14.1522 | 144 | 67.476 |
| seidel-2d | C | 14 | 0 | 12864/6092 | 6092 | 6141 | 8/8/8 | 0/9/0/7.6983 | 17/100/17/7.4998 | 144 | 72.114 |

预检噪声门控的计时调用数，前段 300，续跑 300。认证四项依次为 G3 binder、原生 legality/witness、prefix 回放步数和认证秒数。本地软/硬阈值为 7168/7680 token，模型上下文为 8192，保留输出 512。

## 十二对逐种子结果

| 算子 | seed | B 状态 | B 分析值 | C 状态 | C 分析值 | 配对状态 | 分析 C/B | 确认 C/B |
|---|---:|---|---:|---|---:|---|---:|---:|
| gemm | 301 | CONFIRMED | 1.0000 | CONFIRMED | 1.5017 | BOTH_CONFIRMED | 1.5017 | 1.5017 |
| covariance | 301 | CONFIRMED | 3.4017 | CONFIRMED | 3.4126 | BOTH_CONFIRMED | 1.0032 | 1.0032 |
| jacobi-2d | 301 | CONFIRMED | 1.0000 | CONFIRMED | 1.0000 | BOTH_CONFIRMED | 1.0000 | 1.0000 |
| seidel-2d | 301 | CONFIRMED | 1.0000 | CONFIRMED | 1.3292 | BOTH_CONFIRMED | 1.3292 | 1.3292 |
| gemm | 401 | CONFIRMED | 1.0000 | CONFIRMED | 1.4960 | BOTH_CONFIRMED | 1.4960 | 1.4960 |
| covariance | 401 | CONFIRMED | 3.4062 | CONFIRMED | 3.4078 | BOTH_CONFIRMED | 1.0005 | 1.0005 |
| jacobi-2d | 401 | CONFIRMED | 1.0000 | UNCONFIRMED | 1.0000 | INCLUDES_UNCONFIRMED | 1.0000 | UNKNOWN |
| seidel-2d | 401 | CONFIRMED | 1.0000 | CONFIRMED | 1.0000 | BOTH_CONFIRMED | 1.0000 | 1.0000 |
| gemm | 501 | CONFIRMED | 1.0000 | CONFIRMED | 1.0000 | BOTH_CONFIRMED | 1.0000 | 1.0000 |
| covariance | 501 | CONFIRMED | 1.0000 | CONFIRMED | 1.0000 | BOTH_CONFIRMED | 1.0000 | 1.0000 |
| jacobi-2d | 501 | CONFIRMED | 1.0890 | CONFIRMED | 1.0000 | BOTH_CONFIRMED | 0.9182 | 0.9182 |
| seidel-2d | 501 | CONFIRMED | 1.0000 | CONFIRMED | 1.3282 | BOTH_CONFIRMED | 1.3282 | 1.3282 |

| 算子 | 分析配对 | 分析 C/B 几何均值 | 两侧确认配对 | 两侧确认 C/B 几何均值 |
|---|---:|---:|---:|---:|
| gemm | 3/3 | 1.3097 | 3/3 | 1.3097 |
| covariance | 3/3 | 1.0012 | 3/3 | 1.0012 |
| jacobi-2d | 3/3 | 0.9720 | 2/3 | 0.9582 |
| seidel-2d | 3/3 | 1.2086 | 3/3 | 1.2086 |

## 逐轮终止与证据

| run | 结束原因 | 可复核确认速度 | 分析值 | HTTP | 候选 | 已认证 | 提前 STOP |
|---|---|---:|---:|---:|---:|---:|---|
| 01-gemm-MEDIUM-s301-B | MODEL_STOP | 1.0000 | 1.0000 | 11 | 2 | 0 | True |
| 02-gemm-MEDIUM-s301-C | HTTP_BUDGET_EXHAUSTED | 1.5017 | 1.5017 | 15 | 23 | 16 | False |
| 03-covariance-MEDIUM-s301-C | MODEL_STOP | 3.4126 | 3.4126 | 12 | 10 | 1 | True |
| 04-covariance-MEDIUM-s301-B | HTTP_BUDGET_EXHAUSTED | 3.4017 | 3.4017 | 15 | 14 | 4 | False |
| 05-jacobi-2d-MEDIUM-s301-B | MODEL_STOP | 1.0000 | 1.0000 | 12 | 10 | 1 | True |
| 06-jacobi-2d-MEDIUM-s301-C | MODEL_STOP | 1.0000 | 1.0000 | 12 | 10 | 1 | True |
| 07-seidel-2d-MEDIUM-s301-C | MODEL_STOP | 1.3292 | 1.3292 | 12 | 16 | 4 | True |
| 08-seidel-2d-MEDIUM-s301-B | MODEL_STOP | 1.0000 | 1.0000 | 11 | 26 | 16 | True |
| 09-gemm-MEDIUM-s401-B | MODEL_STOP | 1.0000 | 1.0000 | 11 | 12 | 11 | True |
| 10-gemm-MEDIUM-s401-C | MODEL_STOP | 1.4960 | 1.4960 | 11 | 8 | 4 | True |
| 11-covariance-MEDIUM-s401-C | MODEL_STOP | 3.4078 | 3.4078 | 11 | 8 | 2 | True |
| 12-covariance-MEDIUM-s401-B | MODEL_STOP | 3.4062 | 3.4062 | 12 | 7 | 2 | True |
| 13-jacobi-2d-MEDIUM-s401-B | MODEL_STOP | 1.0000 | 1.0000 | 11 | 7 | 4 | True |
| 14-jacobi-2d-MEDIUM-s401-C | MODEL_STOP | UNKNOWN | 1.0000 | 11 | 9 | 5 | True |
| 15-seidel-2d-MEDIUM-s401-C | MODEL_STOP | 1.0000 | 1.0000 | 3 | 4 | 0 | True |
| 16-seidel-2d-MEDIUM-s401-B | MODEL_STOP | 1.0000 | 1.0000 | 3 | 4 | 0 | True |
| 17-gemm-MEDIUM-s501-B | MODEL_STOP | 1.0000 | 1.0000 | 4 | 2 | 0 | True |
| 18-gemm-MEDIUM-s501-C | MODEL_STOP | 1.0000 | 1.0000 | 4 | 6 | 5 | True |
| 19-covariance-MEDIUM-s501-C | MODEL_STOP | 1.0000 | 1.0000 | 4 | 3 | 1 | True |
| 20-covariance-MEDIUM-s501-B | MODEL_STOP | 1.0000 | 1.0000 | 4 | 2 | 0 | True |
| 21-jacobi-2d-MEDIUM-s501-B | HTTP_BUDGET_EXHAUSTED | 1.0890 | 1.0890 | 15 | 19 | 14 | False |
| 22-jacobi-2d-MEDIUM-s501-C | MODEL_STOP | 1.0000 | 1.0000 | 4 | 3 | 2 | True |
| 23-seidel-2d-MEDIUM-s501-C | MODEL_STOP | 1.3282 | 1.3282 | 4 | 6 | 4 | True |
| 24-seidel-2d-MEDIUM-s501-B | MODEL_STOP | 1.0000 | 1.0000 | 4 | 2 | 0 | True |

## UNCONFIRMED 原始计时

| run | 计时档 | 配对数 | 原始配对中位值 | 距 1.0 幅度 | 冻结噪声阈 |
|---|---|---:|---:|---:|---:|
| 14-jacobi-2d-MEDIUM-s401-C | short | 40 | 1.034411 | 3.44% | 7.11% |
