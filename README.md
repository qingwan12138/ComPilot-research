# ComPilot 研究

## Phase 2 正式 30-run 结果

2026-12-03，冻结实机提交 `eed7d676a7389a9d9dce68df4ed4f1096a864c33` 按 `stage2a-v6-g-feedback` 完成 30 runs，Finalizer 30/30 PASS，715/900 次 HTTP。完整五种子结果、认证/冲突/物理成本与 Token 统计见 [正式实验报告](m3m4-sandbox/reports/stage2a-eed7d67/stage2a-results.md)；[逐 run JSON](m3m4-sandbox/reports/stage2a-eed7d67/stage2a-summary.json) 和 [归档核验](m3m4-sandbox/reports/stage2a-eed7d67/local-archive-verification.json) 已保存。实验包为 78,593,854 字节，2,786 个登记文件 SHA-256 全部匹配。本次使用冻结 runner 和独立 Manifest 顺序编排，未使用下述新启动器，未启动 LARGE/SFT。

## Phase 2：CPU 与 RTX 4090 一键启动

入口为 [`launch_phase2.py`](m3m4-sandbox/scripts/launch_phase2.py)，节点配置为 [`phase2-launch-profiles.json`](m3m4-sandbox/configs/phase2-launch-profiles.json)。从**已批准、干净的本地提交**运行，`--commit` 必须是该提交的完整 40 位哈希。以下为仓库根目录的 PowerShell 命令；`$commit` 固定本次代码，不跟随远端分支更新。

```powershell
$commit = (git rev-parse HEAD).Trim()
$launcher = 'm3m4-sandbox/scripts/launch_phase2.py'
```

**CPU 一键恢复及代码同步**（将 IP 改为新 CPU，run-id 每次使用新名称）：

```powershell
python $launcher start --profile clone4090 --cpu-host 8.136.215.49 --commit $commit --run-id cpu-20261202-01 --mode cpu
```

此命令从所选 4090 传输封存环境包，校验包及清单 SHA-256、恢复固定依赖与原路径、运行部署自检并同步代码；不会启动模型请求或原生验收。

**4090 一键模型服务与隧道**（核验冻结权重及参数，复用匹配服务或启动服务，采集新鲜 nonce 回执，建立至 CPU 的反向隧道）：

```powershell
python $launcher start --profile clone4090 --cpu-host 8.136.215.49 --commit $commit --run-id gpu-20261202-01 --mode gpu
```

需要**环境恢复 → 模型服务/隧道 → 完整 Stage 1D**一次连跑时使用下列入口；仅运行环境与噪声门控时把 `--stage all` 改为 `--stage 0`。Stage 1D 完成即停，**没有自动 Stage 2A 入口**。

```powershell
python $launcher start --profile clone4090 --cpu-host 8.136.215.49 --commit $commit --run-id stage1d-20261202-01 --mode stage1d --stage all
```

先将 `start` 改为 `plan` 可离线查看步骤；改为 `status` 可查看该 run 的进度和失败证据。只有显式 `start --mode stage1d --stage all` 才会进入真实模型 Smoke。任一步失败停止后续步骤，不覆盖旧证据、不自动重跑模型预算。

`clone4090` 已登记当前 `connect.bjb1.seetacloud.com:13275`；`gpu2`、`gpu3` 是禁用模板。换卡前在**仓库外**复制配置，填写 SSH、Python/venv、冻结模型及环境包路径，核验后启用，以 `--profiles <文件> --profile gpu2` 选择。先对旧 profile 显式运行 `stop-tunnel --mode gpu`，再选择新 profile；工具仅停止自己登记且进程身份一致的隧道，CPU 有活动验收时拒绝停止。既存手工隧道不会被接管或杀死。

要求本地 Python 3.10+ / Git / OpenSSH，所选 GPU 已有冻结权重、vLLM 环境、环境包以及到 CPU 的免密 SSH；两段 SSH 主机密钥都需事先核验登记。当前配置适用 Ubuntu 22.04、Xeon 6982P-C 的冻结 CPU 规格，以及每节点 GPU index 0 的 RTX 4090。**部署自检通过不代表噪声或 Stage 1D 通过。**新编排工具已做本地 Mock 与浅克隆同步测试，未在正在运行实验的远端执行；新 profile 仍需实机验收。

完整说明、切卡命令、PID/日志位置及失败恢复纪律见 [多节点启动说明](m3m4-sandbox/docs/phase2-launcher.md)；单独打包/恢复环境见 [CPU 环境包说明](m3m4-sandbox/docs/phase2-cpu-environment.md)。

2026-12-02，核心提交 `eed7d676a7389a9d9dce68df4ed4f1096a864c33` 经原有手工编排完成真实 Stage 1D：十项 PASS、六条 Smoke/Finalizer 通过，Stage 2A 尚未启动。该记录属于核心实验验收，**不等同于新增一键启动器已经完成远端端到端验证**。

正式 Stage 2A 经人工批准后，由外层编排按冻结 manifest 调用已验收提交的原生 runner，保持 30 runs、每条 T=30；不通过本启动器自动启动。启动器的 CPU 忙碌检查同时识别验收、原生 runner 和 `orchestrate_stage2a.py`，实验活动时拒绝恢复环境或关闭其模型隧道。

## P0 历史冻结记录

feasibility-v1.1 已停在 **Gate A**，等待人工审阅。4 个 MEDIUM 程序各完成 2 个独立 T30 run，合计 240 个不同调度，41 个通过独立数值验证并完成测速。

| 审阅内容 | 文件 |
|---|---|
| Gate A 结论、限制与成本 | [审阅摘要](Gate_A_审阅摘要.md)、[资源计划](resource_plan.md)、[失败记录](missing_evidence.md) |
| 编译与硬件体检 | [编译链](compiler_flags_report.md)、[工作集](working_set_report.csv)、[perf](perf_capability_report.md) |
| 实验方法与实现 | [协议与设计](docs/)、[基线映射](BASELINE_MAPPING.md)、[配置](configs/)、[P0 脚本](observed/) |
| 原始证据 | [逐 run 记录](runs/)、[物理体检与复测](analyses/P0/)、[完整证据包](evidence/ComPilot-P0-evidence.tar.gz) |

完整证据包的 SHA-256 为 `0bf66e3ac1762a12bdf6116dabda6e1cbdc87073641b62a9312f3378e024f600`。在 Linux 仓库根目录运行 `sha256sum -c manifest.sha256` 可逐项校验 Gate A 证据文件。
