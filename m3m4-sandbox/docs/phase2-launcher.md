# Phase 2 多节点启动器

`scripts/launch_phase2.py` 使用标准库、Git 和 OpenSSH，协调本地工作站 → 选定 GPU → 选定 CPU。GPU 充当环境包存储与 SSH 中转，因此无需本地直连 CPU。此工具复用 `cpu_environment_bundle.py`、`serve_phase2.sh`、`collect_phase2_model_fingerprint.py` 和 `accept_phase2_stage1d.py`，不修改控制器、Prompt、预算、噪声阈值或冻结环境；不包含 Stage 2A 启动代码。

## 首次准备

1. 本地安装 Python 3.10+、Git、OpenSSH；从已批准的干净 Git 提交运行，传入完整 `--commit`。启动器导出该提交的 Git bundle，支持浅克隆仓库；远端按完整 commit 建立独立 detached checkout。不会 reset 或覆盖已有工作区。
2. GPU 已安装 profile 指定的 Python 与 vLLM 0.11.2，具有冻结 Qwen2.5-Coder-7B-Instruct 权重、Tokenizer 和 CPU 环境包。工具不会下载/替换权重或安装别的 vLLM。缺失或 SHA 不符立即失败。
3. 本地到 GPU、GPU 到 CPU 的免密 SSH 与 known_hosts 均已核验。首次连接请人工核对服务商提供的主机公钥；工具使用 `StrictHostKeyChecking=yes`，不自动接受或刷新密钥。本地 SSH 的隐式转发禁用，专用隧道使用 `ssh -F /dev/null`。
4. CPU 为 Ubuntu 22.04 x86_64、root 账户，具备 Python 3 与 SSH/SFTP。环境恢复会安装清单锁定的 apt 包版本；源仓库若已不提供准确版本则停止。CPU 的真实硬件、缓存、绑核、flock 和噪声由冻结 Stage 1D 检查，profile 不能改验收阈值。
5. 运行前确认没有实验在目标 CPU 上执行。指定 CPU 后，第一步即检查活动的 `accept_phase2_stage1d.py`、`run_phase2_stage1d.py`、`orchestrate_stage2a.py` 或 `phase2_g.runner`；发现任何一项便停止后续恢复、服务准备和隧道操作。切卡的 `stop-tunnel` 使用同样检查。不要与手工测速、环境打包或其他不受此工具管理的程序并行；未指定 CPU 的 GPU 独立启动无法检查其他节点的活动。

内置 `clone4090` 指向 `root@connect.bjb1.seetacloud.com:13275`。CPU 通过 `--cpu-host` 指定。环境包锁定为 `compilot-env-20261202.tar.gz`，archive SHA-256 为 `03502a2bb1cd02a1307ca93144f9c5866868c30049a81ad61c9f8acaa34c5871`，清单文件 SHA-256 为 `d39a752778a40a8e3c32fc605eb9be8e8982fb6c74dad433c61dee8063f27a08`。

## 三种模式

在仓库根目录运行（Linux 可直接将 `$commit` 替换为已批准完整哈希）：

```powershell
$commit = (git rev-parse HEAD).Trim()
$launcher = 'm3m4-sandbox/scripts/launch_phase2.py'
python $launcher plan --profile clone4090 --cpu-host 8.136.215.49 --commit $commit --run-id inspect-01 --mode stage1d --stage all
```

`plan` 只读本地配置、不联网、不创建远端目录。检查输出后，用新的 run-id 执行以下模式之一：

| 模式 | 命令末尾 | 执行范围 |
|---|---|---|
| CPU 恢复 | `--mode cpu` | 校验环境包、传输、精确依赖恢复、8 项部署自检、同步冻结代码 |
| GPU 服务 | `--mode gpu` | 全部权重与分词器 SHA 核验、vLLM 版本/参数/绑核检查、启动或复用服务、GET `/v1/models`、新 nonce 回执；提供 CPU 时建立隧道 |
| 完整原生验收 | `--mode stage1d --stage all` | CPU 恢复 + GPU 服务 + 隧道 + Stage 1D-0/1/2 连跑；至多 6×6 次 Smoke HTTP，独立 Finalizer |
| 环境及噪声 | `--mode stage1d --stage 0` | 同上准备工作，仅 Stage 1D-0；不发模型 POST |

```powershell
python $launcher start --profile clone4090 --cpu-host 8.136.215.49 --commit $commit --run-id cpu-01 --mode cpu
python $launcher start --profile clone4090 --cpu-host 8.136.215.49 --commit $commit --run-id gpu-01 --mode gpu
python $launcher start --profile clone4090 --cpu-host 8.136.215.49 --commit $commit --run-id smoke-01 --mode stage1d --stage all
```

这些命令是可选入口，不要求依次全执行；完整验收模式自行准备两端。重复恢复时校验并复用相同文件，但每次留下新的自检报告，不覆盖原文件。完整权重校验会读取约 15 GB 文件，应在实验开始前进行。

Stage 0 的两个指定闸门通过时，启动器可返回 0；完整 `stage1d-gate.json` 仍保留其余八项 `UNKNOWN` 与 `eligible_for_stage2a=false`，不得将部分验收当成十项通过。`--stage all` 必须十项全 `PASS`、`provenance.mode=real` 且验收进程退出 0，启动器才成功。无论何种结果均不会启动 Stage 2A。

正式 Stage 2A 需单独的人工授权，由运行窗口的外层编排按冻结 `stage2a_manifest.frozen.json` 调用已验收核心提交 `eed7d676a7389a9d9dce68df4ed4f1096a864c33` 的 `scripts/run_phase2_stage1d.py`。该脚本名称沿用 Stage 1D，实际单条正式 run 显式设置 `--budget-axis T --budget-limit 30`；三臂、两个 MEDIUM 程序、五种子共 30 runs 的顺序与停止条件由冻结 manifest 约束。新增启动器和文档提交不会替换正在执行的冻结核心提交。

## 切换两到三台 GPU

将 `configs/phase2-launch-profiles.json` 复制到仓库外，例如 `C:/Users/2025111355/compilot-profiles.json`。复制 `clone4090` 的完整对象覆盖 `gpu2`/`gpu3` 模板，填写：

- `gpu.ssh.host/user/port`、`bootstrap_python`、`venv`、`weights`、`launch_root`、`inference_cpuset`；模型目录末级必须是冻结 revision。
- `cpu.user/port/launch_root`；每次 CPU IP 由命令行给出。
- `environment.archive` 与可信 archive/manifest SHA；迁移同一个封存包时哈希保持不变。
- 核验节点后设置 `enabled=true`。模板默认禁用且不会发起连接。

当前模型版本、GPU index 0、RTX 4090、8192 上下文和 17604 端口固定；profile 是不同节点之间的选择，不是允许任意改变实验规格的开关。新的 GPU 类型或模型须另行批准冻结规格。

切换前等 CPU 验收结束。对**旧节点**显式停止本工具管理的隧道，再用新节点启动。此操作保留 GPU 模型服务，便于以后切回：

```powershell
python $launcher stop-tunnel --profiles C:/Users/2025111355/compilot-profiles.json --profile clone4090 --cpu-host 8.136.215.49 --commit $commit --run-id switch-01 --mode gpu
python $launcher start --profiles C:/Users/2025111355/compilot-profiles.json --profile gpu2 --cpu-host 8.136.215.49 --commit $commit --run-id gpu2-01 --mode gpu
```

只会向登记的 SSH 隧道进程发送 SIGTERM，发送前核对 PID、Linux 启动时间和完整命令行，并检查 CPU 没有活动验收。进程身份不同或手工建立的旧隧道一律不杀。CPU 17604 已被未管理隧道占用时启动失败，需要操作者先明确识别并关闭该隧道；当前正在使用的手工服务和隧道不会被本工具自动迁移。没有“kill 全部 Python/SSH”或强制覆盖选项。

## 证据、状态与失败

GPU 默认路径为 `/root/autodl-tmp/compilot-launch/runs/<run-id>/`，CPU 默认路径为 `/root/compilot-launch/runs/<run-id>/`。

| 所在节点 | 文件 | 含义 |
|---|---|---|
| GPU | `job.json`、`code.bundle` | 完整 profile/commit/环境包身份、实际传输代码 |
| GPU | `state.json` | 每步 PASS、当前步骤、终态及错误；始终 `stage2a_started=false` |
| GPU | `gpu-model-receipt.json`、`receipt-nonce.txt` | 新鲜权重和模型元数据回执 |
| GPU | `service.log`、`service-process.json` | 本工具新启动的服务输出与进程身份（复用服务身份存于 state） |
| GPU | `tunnel.log`、`<launch_root>/tunnels/*.json` | 新建隧道输出与身份登记 |
| GPU | `cpu-status.json` | 最近观察到的 CPU 进程状态及完整门控 JSON |
| CPU | `restore-check.json` | 部署自检结果；非 Stage 1D 结果 |
| CPU | `acceptance-process.json`、`acceptance.log`、`acceptance.exit` | 原生验收 PID/输出/退出码 |
| CPU | `acceptance/stage1d-gate.json` | 十项硬闸门及全部原生验收证据目录 |

```powershell
python $launcher status --profile clone4090 --cpu-host 8.136.215.49 --commit $commit --run-id smoke-01 --mode stage1d --stage all
```

启动过程在前台输出步骤，并等待 CPU 原生验收结束；请保留该终端。CPU 验收有独立进程和日志，网络中断可能留下继续运行的进程或 RUNNING 状态。此时先读 PID、日志和退出记录；启动器不会自动重放、重新发 POST 或恢复预算。已用 run-id 拒绝重启，失败证据永久保留；只有原因已查明且获准重新完整验收时才使用新 run-id。

## 验证范围

封存环境包已在新 CPU 恢复 21,927 项并通过 8 项部署自检；包里保留的源机历史 `source_native_acceptance=FAIL` 不被改写。该事实不代表当前或下一台机器噪声通过。

本启动器完成本地 Mock 测试、参数/身份/失败停止检查及真实本地浅克隆 Git bundle 往返测试。开发期间未访问运行实验的远端，新增启动编排与 `gpu2/gpu3` 没有实机端到端验收记录；第一次使用必须保留结果并由人工核验，不能据本地测试宣称 Stage 1D 通过。

2026-12-02 23:41:11–23:44:11，核心提交 `eed7d676a7389a9d9dce68df4ed4f1096a864c33` 经原有手工编排完成真实 Stage 1D，十项门控 PASS、六条 Smoke 与 Finalizer 通过，`provenance.mode=real`、`eligible_for_stage2a=true`、退出码 0；Stage 2A 未启动。这是核心实验验收记录，并非新增启动器的远端端到端验证记录。
