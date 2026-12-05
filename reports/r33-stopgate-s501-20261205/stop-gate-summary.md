# R3.3 StopGate 三组实验报告

Seed 501。当前状态 **ABORTED**。已复核 **10/12** 轮、**3/4** 组三方对照。独立终验确认 10 轮，授权 UNCONFIRMED 0 轮。

| 算子 | 同机共享 ELF | 未优化 | ComPilot-R2 | R3.2-ArmC | R3.3-StopGate | 拦截/探测 | R2 HTTP/候选 | C HTTP/候选 | StopGate HTTP/候选 | 挽救 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| gemm | PASS | 1.0000 | 1.0000 (CONFIRMED) | 1.0000 (CONFIRMED) | 1.0000 (CONFIRMED) | 1/2 | 15/12 | 4/6 | 15/30 | 否 |
| covariance | PASS | 1.0000 | 1.0000 (CONFIRMED) | 1.0000 (CONFIRMED) | 1.0000 (CONFIRMED) | 1/1 | 15/15 | 4/2 | 11/16 | 否 |
| jacobi-2d | PASS | 1.0000 | 1.2418 (CONFIRMED) | 1.0000 (CONFIRMED) | 1.0000 (CONFIRMED) | 1/2 | 15/14 | 4/3 | 8/21 | 否 |
| seidel-2d | UNKNOWN | UNKNOWN | 1.0000 (CONFIRMED) | UNKNOWN | UNKNOWN (FAILED) | UNKNOWN/UNKNOWN | 15/15 | UNKNOWN/UNKNOWN | 4/9 | 不可判定 |

严格挽救计数 **0/3**。成功挽救中，有原始 STOP 拦截事件的为 **0** 组。
挽救要求同机共享基线校验通过，R3.2 以 MODEL_STOP 结束且独立确认恰为 1.0000×，R3.3 独立确认大于 1.0000×。UNCONFIRMED 的 1.0000× 仅用于分析。探测计入候选预算，拦截额外列示。

## 重测门控与熔断

- 原版分支基点为 d3aa777，实验提交为 cdedb60。重测使用独立输出目录。GEMM/4T 的相对 IQR 为 1.457574%，通过严格小于 1.5% 的冻结门控。
- 第 11 轮 Seidel-2D StopGate 在第 4 次 HTTP 的 STOP 后探测 ROOT 上的 comp00.Skew(L0,L1)。收费候选编号为 9。原生调用返回斜切因子 2,1，但冻结认证器以 incomplete or rejected native prefix witness 拒绝该回执。第 12 轮原版 Arm C 未启动。
- GEMM 的 StopGate 用尽候选预算。Covariance 与 Jacobi-2D 的 StopGate 走到上下文上限。三个完整对照中，StopGate 都发生一次已记录的拦截，独立终验值均为 1.0000×。

## 缺失或冲突的证据

- RuntimeError('R2_STOP: INVALID_COMPILER_RECEIPT')
- seidel-2d · three individually verified baseline receipts are missing
- 11-seidel-2d-MEDIUM-s501-R33G · STOP gate probe result lacks exact status or certification class
