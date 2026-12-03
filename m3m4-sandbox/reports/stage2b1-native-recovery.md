# Stage 2B.1 原生恢复验证

状态：**DRY_RUN_PASS**；模式：`dry-run`。
本报告只覆盖两个预先指定的 3mm-MEDIUM 提案。dry-run 不代表 G3、编译、数值验对或测速已通过。

| seed | 提案 | 历史父状态 | 精确映射增量 |
|---:|---|---|---|
| 11 | 12-3mm-MEDIUM-s11-A+G:r17 | S6 / r16 | `comp04.Parallelize(@S6.comp04.i_1)` |
| 23 | 18-3mm-MEDIUM-s23-D+G:r5 | S2 / r3 | `comp04.Parallelize(@S2.comp04.i_1)` |

| seed | 对照 | 完整调度 | 历史重复席位 | 本次终验加速比 |
|---:|---|---|---|---|
| 11 | baseline | `(unscheduled)` | — | UNKNOWN |
| 11 | parent | `comp01.Parallelize(L0) + comp03.Parallelize(L0)` | — | UNKNOWN |
| 11 | original_winner | `comp01.Parallelize(L0) + comp03.Parallelize(L0)` | parent | UNKNOWN |
| 11 | matched_aplus_winner | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0)` | — | UNKNOWN |
| 11 | recovered | `comp01.Parallelize(L0) + comp03.Parallelize(L0) + comp04.Parallelize(L0)` | — | UNKNOWN |
| 23 | baseline | `(unscheduled)` | — | UNKNOWN |
| 23 | parent | `comp00.Parallelize(L0) + comp02.Parallelize(L0)` | — | UNKNOWN |
| 23 | original_winner | `comp00.Parallelize(L0) + comp02.Parallelize(L0)` | parent | UNKNOWN |
| 23 | matched_aplus_winner | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0)` | — | UNKNOWN |
| 23 | recovered | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0)` | matched_aplus_winner | UNKNOWN |

历史父状态与原 run 冠军均为同一调度，保留两个独立确认席位；相同 ELF 不伪装成独立调度创新。A+ 对照来自相同 seed 的封存 Finalizer selection/result 与完整 ELF SHA-256。

历史完整状态 ID、循环树、前缀和 wire 短 ID 原样恢复。目标机器执行合同包含机器身份，因此先用冻结绑定器重新认证父前缀，强制要求树、前缀、canonical 和当轮 wire 角色表完全一致，再调用冻结 native_submission + Engine.apply 执行同一增量。历史 ID 与当前机器新认证 ID 分列，不伪造身份延续。

所有对照在同一 Linux 进程、同一 boot 和固定顺序内串行运行，逐项使用冻结 Finalizer 的baseline/candidate 交错配对块；不是另写五路混合计时器。固定绑核为 [4,2,6,0]、主核 4，编排核 [1,3,5,7]。Finalizer 独立验对 seed 为原 seed+47000，确认档位保持 11/24/40、7/11、5/7。Finalizer 的 search_incumbent_speedup 输入来自当前固定对照的三块预确认测速，不是新搜索，不参与调度选择。

原生执行前检查冻结文件、8 vCPU/4 物理核/SMT×2、CPU/缓存、动态库指纹、实际 3mm Target、flock 和磁盘。仅对已恢复的 3mm 候选执行冻结 Repeat-of-Medians 1T/4T 噪声门控。任何失败停止，保留部分证据，不自动重试或放宽阈值。

历史归档没有单独保存编译器可执行文件的 SHA-256，故该项历史对比标为 UNKNOWN；当前编译器指纹如实保存，并严格核验归档中已有的原生源码、动态库、生成器、验对入口及绑核库指纹。

JSON 含历史精确状态、全部 G3 回执、数值验证、ELF SHA-256、Finalizer 原始逐 block（含 warmup）计时，以及每个对照相对同批 baseline 的终验比值。工作目录还保留二进制、编译日志、完整物理证据清单与失败现场。新工作目录必须与仓库、原始归档、快照及 pilot 分离且不存在；仅允许写两个新报告及该工作目录。

## 本地 dry-run

```powershell
python -B m3m4-sandbox/scripts/stage2b1_native_recovery.py --dry-run --out ../stage2b1-dry-run --replace-reports
```

## Linux CPU 执行（仅提供命令，本轮没有连接或执行）

```bash
cd /root/ComPilot-research
source feasibility-v1.1/observed/p0env.sh
taskset -c 1,3,5,7 m3m4-sandbox/pilot-c9i-multiseed/env312/bin/python -B \
  m3m4-sandbox/scripts/stage2b1_native_recovery.py --execute-native \
  --root /root/CP2A-eed7d67 \
  --archive /root/compilot-stage2a-eed7d67-20261202.tar.gz \
  --snapshot /root/ComPilot-research/feasibility-v1.1 \
  --pilot /root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed \
  --out /root/stage2b1-native-recovery-new --replace-reports
```

归档路径可按部署位置显式调整，指纹必须一致。先通过一键恢复工具准备冻结 CPU 环境；本脚本不安装依赖、不联网、不连接 4090、不调用 LLM、不运行 LARGE。同名工作目录拒绝复用；--replace-reports 仅允许替换本任务的两个报告，不允许重试原生目录。
