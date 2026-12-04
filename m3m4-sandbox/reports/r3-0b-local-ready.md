# R3.0B 第一步：本地原生重放入口准备

状态：LOCAL_PREPARATION_ONLY，尚未执行任何原生实验。基于 Review 提交 `02456f4`，分支 `research/r3-0b-pv2-replay`。未连接 CPU/GPU、未构造模型客户端、未调用 LLM、未启动 R3.1/R3.0A.2。所有新合法性、性能和 Finalizer 结论仍为 UNKNOWN。

## 固定计划

| cohort | P v1 槽 | P v2 槽 | 组内唯一候选 | 共享导致减少的物理候选尝试 |
|---|---:|---:|---:|---:|
| 01-gemm-MEDIUM-s17-C/c10 | 4 | 4 | 7 | 1 |
| 08-gemm-MEDIUM-s89-C/c1 | 4 | 4 | 7 | 1 |
| 08-gemm-MEDIUM-s89-C/c7 | 4 | 4 | 6 | 2 |
| 08-gemm-MEDIUM-s89-C/c13 | 4 | 4 | 5 | 3 |
| 24-3mm-MEDIUM-s17-C/c6 | 4 | 4 | 7 | 1 |
| 合计 | **20** | **20** | **32** | **8** |

完整计划在 `r3-0b-replay-plan.json`：包含准确原始父 State、原始模型文本/提案、原生完整调度、两臂候选槽、来源 events.jsonl 行号及 SHA-256。P v1 的生成结果逐条比对封存的 planned_proposals；P v2 直接调用未修改的 `r3/parameters.py`。没有修改任何采样域或增加槽位。

两臂在每组内共用一次新重建父状态。只有**同组内完整调度相同**才共享一次本轮认证/B/V/E，并保留两个计划槽的归属；不同组不共享计时。不同参数调度即使生成同 SHA 的 ELF，也分别执行认证、编译、验对、测速，并列出 ELF 等价组，不合并状态或假定其性能相等。

父状态和该 cohort 当时的历史 incumbent 另列固定对照，均从封存前缀重新认证、同机重新测量和 Finalizer 复验。相同前缀的两个对照共用一份当前回执。它们不是新增参数候选，不计入 40 个生成槽，但其实际物理开销单列。这让“刷新历史 incumbent”有当前机器的对照依据，而不是拿旧计时直接比较。

## 真实执行入口的约束

- 默认仅离线核验并打印计划；只有 `--execute` 且 Linux、干净提交、冻结源检查通过才进入原生环境。没有可替换后端、Mock、skip-noise、resume 或重试 CLI 开关。
- 执行时直接使用冻结 `open_native`、`NativeExecutor`、完整调度认证与 `Finalizer`。原生状态须与封存父状态的 tree/prefix/canonical/issued roles 一致。每个唯一候选独立从同一个父状态执行，不推进父状态。
- 使用冻结硬件/SMT/cache/库指纹/Target/flock 检查与冻结 `noise_check` 的 GEMM、3mm × 1T、4T 四项门控。门控不全通过即停止，未进入候选阶段。全程校验当前 boot_id。
- 保留冻结独立 Finalizer：父状态、历史 incumbent、原始提案、每臂最佳 VALID 且有有限搜索计时的候选，以及所有搜索时严格优于原参数或父状态的非原参数候选。搜索 UNCONFIRMED 不会冒充终验通过，仍可进入预先指定的独立复验。Finalizer FAIL 立即停止，不换赢家或补跑。
- 实际 build/verify/paired/read 方法的观察器逐次委托原冻结实现；STARTED/RETURNED/ERROR、计数和原始验证/计时样本落盘。冻结方法的结果及参数不改写。每个候选在调用认证前登记 attempt.json，异常保留部分回执和全局认证成本。
- 原始 `vg/state` 认证、build.json、真实 ELF、validation.json、times.jsonl、Finalizer selection/result 等都在独立输出目录，最终 `evidence-inventory.json` 对全部产物封存 SHA-256。禁止引用输出目录外的旧 ELF/计时作本轮证据。
- Python 写入围栏沿用只读恢复执行围栏；网络审计拒绝模型/远程连接。原输入与冻结源在执行后再次核对。该围栏不是对任意不可信子进程的 OS 沙箱，调用对象仅为固定的冻结原生工具链。

## 账本与未来报告

`result.json` 保留 40 个逻辑槽、候选实测回执和 `v1_only/v2_only/shared` 三类候选物理账本，避免跨臂共享重复记账。父状态/历史 incumbent 的控制开销、噪声检查与 Finalizer 观察账本另列；每次 open_native 的基线建立开销保留在原生 unscheduled/candidate.json。`physical-ledger.json` 是调用数，build.json 中原生 B 标记以及逐条原始 timer 文件提供进一步物理核查依据。

`report.md` 输出逐候选与独立 Finalizer 表。JSON 的 comparisons 分别给出各臂非原参数是否严格超过原参数/父状态（搜索与终验分列）。历史 incumbent 同机复验值用于对照；刷新证据额外要求不同 ELF 且超过其 2% 门槛，与 R3 已冻结噪声门槛一致。严格大小比较是点估计，不宣称差异的统计显著性。

Unroll(110)/Unroll(90)、Tile2D 内部因子、Tile3D 原生通过率均须等第二步实测。ELF 总字节数只作为产物大小指标，不能单凭它断言热点机器码膨胀。没有提前填写任何性能优势。

## 本地验收与用法

新增 Mock 测试覆盖 40 槽规则所用生成接口、原参数共享/父状态隔离、默认不执行、Linux 门槛、只读目录边界、旧回执引用拒绝、网络拒绝、物理方法委托/异常账本、完整 cohort 执行和编译/Finalizer 故障停止。Mock 只存在测试中，不是执行入口的可选路径。测试及冻结核验结果见 `r3-0b-local-ready.json`。

```text
# 本地默认：只打印计划，不加载原生运行环境
python -B m3m4-sandbox/scripts/run_r3_0b_replay.py --archive <R22归档父目录>

# 仅保存到一个不存在的新计划文件
python -B m3m4-sandbox/scripts/run_r3_0b_replay.py --archive <R22归档父目录> --plan-out <new-plan.json>
```

未来收到 CPU 信息并核对环境后，才考虑如下命令；本轮未执行：

```text
taskset -c 1,3,5,7 python -B m3m4-sandbox/scripts/run_r3_0b_replay.py \
  --execute --archive <R22归档父目录> --snapshot <冻结feasibility目录> \
  --pilot <冻结pilot目录> --out <仓库和归档之外的全新输出目录>
```

归档父目录需包含原 tar.gz、已解包目录及 `r22-pilot-d77c013-inputs/postrun-verification.json`。CPU 必须满足既有 Xeon 6982P-C、8 vCPU/4 核 SMT×2 契约，不能通过本入口放宽硬件条件。第一步完成后停下，等待用户提供新 CPU 信息。
