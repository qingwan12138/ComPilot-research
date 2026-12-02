# Stage 1D 原生验收通过：eed7d67

2026-12-02 23:41:11–23:44:11（北京时间），新 CPU `8.136.215.49` 完整执行
`accept_phase2_stage1d.py --stage all`，退出码 0，十项硬闸门全部 PASS。
`provenance.mode=real`、`eligible_for_stage2a=true`、`stage2a_started=false`。
验收后暂停，Stage 2A 必须等待用户人工核验与明确启动指令。

## 代码与冻结边界

- 本次实机代码：`eed7d676a7389a9d9dce68df4ed4f1096a864c33`，CPU/GPU 均核对该 HEAD，工作区干净。
- 新 CPU 硬件配置提交：`8779362078af42287096674ac37cb807313fe05c`，8 vCPU/4 物理核/16 GiB；替代此前 16 vCPU/8 物理核/32 GiB 主机。
- 此次不是原始 `e01ea955` 的原样复跑。工程修复包含原生节点 ID JSON 规范化、G 协议示例与明确层级说明、拒绝动作反馈补齐，分别有修复文档和提交。G 接受条件、状态隔离、搜索/STOP 控制、采样参数、预算、噪声与终验阈值保持。
- 当前请求协议 version=5、Prompt `short-role-syntax-v3-scope`、反馈 `rejected-delta-v1`；A+ 冻结文本和静态 scope 保留。
- Manifest `stage2a-v6-g-feedback`，文件 SHA-256 `8fe1b7c7d28e60fbf7114f85fd3b4e11c78a71c56dc35a5168da7e5f01c93572`。30 runs/每条 30 HTTP/总上限 900，三臂取消独立初始化分析请求。
- 一键启动器及 README 是后续独立提交 `e263c7fd771bbb33f521145164d869c6284b754f`。它未用于本次实机编排，未做远端端到端验证；不得把本次通过改称该启动器实机验证通过。

## 克隆 4090 复核

通过 `connect.bjb1.seetacloud.com:13275` 登录。冻结 Qwen2.5-Coder-7B-Instruct revision
`c03e6d358207e414f1eca0bb1891e29f1db0e242` 的全部 12 个文件与冻结指纹一致，含 4 个
safetensors 分片、config、索引和 tokenizer 文件，总计 15,242,799,486 字节。
没有缺失/损坏权重，没有下载替换模型。Phase 2 脚本已按提交同步。

vLLM 0.11.2、Python 3.11.18、RTX 4090；服务 `p0-qwen`、max_model_len=8192、输出保留
512 token。CPU 通过 `http://127.0.0.1:17604/v1` 反向隧道访问。
23:09:28 采集的新 nonce 回执包含权重及 `/v1/models` 元数据，payload SHA-256 为
`b0ffd3f422a9df22a8fd4f1018fc489c7d34340beb49cd725ba7cab202c0889a`。
后续仅代码修复，模型与服务未变；本次使用该仍有效的回执，不声称每次重跑都重新采集 nonce。
六条 Smoke 各 6 次成功模型 POST，共 36 次。

## CPU、环境与噪声

实例 `i-bp1bcmvhtl3o3o39rrao`，ecs.c9i.2xlarge，Ubuntu 22.04.5，Xeon 6982P-C，
8 vCPU/4 物理核/SMT×2/名义 16 GiB。L1D 48 KiB、L1I 64 KiB、L2 2 MiB、
客体可见共享 L3 504 MiB、Cache Line 64 B。实际 Target 为
`x86-64-linux-avx-large_buffers-sse41`，有效 SIMD 32 B；未把硬件 AVX-512 能力冒充编译 Target。
测速绑核 `[4,2,6,0]`，主核 4；编排/编译绑核 `[1,3,5,7]`。启动时磁盘剩余约 32.04 GiB。

一键恢复封存包成功恢复 21,927 项，8 项部署自检通过，准确依赖和库指纹通过。
两处 Linux timing lock 均用独立竞争进程实测：持锁时返回 73，释放后返回 0。

噪声按未变更的 Repeat-of-Medians-v1.1：每组 5 个 block，每 block 5 次预热和 10 次有效读数。
最大分块中位数相对偏差须小于 2%，原始样本 IQR/中位数须小于 1.5%。

| 组 | 最大中位数偏差 | IQR 比例 | 结论 |
|---|---:|---:|---|
| gemm / 1T | 0.5565% | 0.9499% | PASS |
| gemm / 4T | 0.3138% | 0.7762% | PASS |
| 3mm / 1T | 0.1279% | 0.2787% | PASS |
| 3mm / 4T | 0.7152% | 1.0270% | PASS |

## 十项硬闸门

| 闸门 | 状态 |
|---|---|
| 环境指纹 environment_fingerprint | PASS |
| 真实模型 POST real_model_post | PASS |
| 三臂原生认证 native_certification_all_arms | PASS |
| 三臂真实 B/V/E real_bve_all_arms | PASS |
| 作用域冲突拒收保态 scope_conflict_preserves_state | PASS |
| 独立批次 independent_batch | PASS |
| 缓存账本 cache_ledger | PASS |
| Checkpoint 恢复 checkpoint_resume | PASS |
| Linux 独立进程 flock | PASS |
| Finalizer | PASS |

确定性段覆盖 gemm Tile2D→Interchange、3mm 三阶段 Parallelize 独立批次、共享 L0 冲突拒收
保态、第二步故障的原子回滚、三层缓存物理成本及 checkpoint 中断恢复。本轮全部在新目录完整重跑。

## 六条真实 Smoke

全部外层响应解析 6/6（100%），无截断。此口径不等于动作 DSL 或原生合法率；A+ 两条各有
一次 LEXICALLY_REJECTED。短角色服从率仅以 APPLY_DELTA 回复为分母，要求全部动作引用
当前状态、正确接收者的完整已颁发 ID；RESET/REVERT/STOP 不计入。角色正确也可能因作用域
或原生合法性被拒绝。认证列为 certified_transition，可能包含缓存；物理调用另列。

| 工作负载/臂 | 短角色服从率 | 认证 | B/V/E | 单轮最大输入+输出 token | search_incumbent_speedup | final_confirmed_speedup | Finalizer |
|---|---:|---:|---|---:|---:|---:|---|
| gemm A+ | 不适用 | 3 | 2/1/2 | 2025 | 1.3320 | 1.3192 | PASS |
| gemm A+G | 2/4，50.0% | 1 | 1/1/1 | 2272 | 1.3087 | 1.3053 | PASS |
| gemm D+G | 2/6，33.3% | 1 | 1/1/1 | 2234 | 1.2903 | 1.3199 | PASS |
| 3mm A+ | 不适用 | 3 | 2/2/2 | 2589 | 3.6633 | 3.6215 | PASS |
| 3mm A+G | 3/5，60.0% | 3 | 3/2/2 | 3021 | 1.0000 | 1.0000 | PASS |
| 3mm D+G | 5/6，83.3% | 4 | 4/4/4 | 3022 | 3.6075 | 3.6147 | PASS |

最大单轮输入 2975、输出 115、合计 3022，均来自真实服务 usage。短轨迹仍存在协议错误，
十项 PASS 代表集成覆盖达到预定条件，不代表模型动作全正确或三臂性能结论。
3mm A+G 最终赢家为未调度基线，1.0000 是如实保留的无提升结果。

| 工作负载/臂 | G3 binder | native legality（回合/含 setup 总计） | 前缀重放步 | 认证秒（回合/总计） | run 墙钟秒 |
|---|---:|---:|---:|---:|---:|
| gemm A+ | 0 | 28/32 | 5 | 0.544/2.682 | 11.009 |
| gemm A+G | 1 | 8/12 | 1 | 0.155/2.290 | 7.698 |
| gemm D+G | 1 | 8/12 | 1 | 0.157/2.299 | 9.578 |
| 3mm A+ | 0 | 80/88 | 7 | 2.003/4.263 | 16.052 |
| 3mm A+G | 3 | 56/64 | 4 | 1.391/3.687 | 13.046 |
| 3mm D+G | 7 | 184/192 | 16 | 4.596/6.870 | 20.049 |

六条 Finalizer 均锁定完整 ELF SHA-256，独立验证 seed=47011（搜索 seed=11），赢家和未调度
基线各保留 11 个交错配对确认 block。完整 SHA、赢家调度、原始读数及基线确认在 JSON 中。
搜索中近 1× 的 UNCONFIRMED/noise_flagged 记录保留；它们与环境噪声硬闸门是不同判据。

## 证据、测试与暂停

- CPU 原始目录：`/root/compilot-stage1d-eed7d67`。
- 4090 归档：`/root/autodl-tmp/compilot-cpu-environments/newcpu-8.136.215.49/native-evidence-eed7d67.tar.gz`。
- 本地归档与汇总：`C:/Users/2025111355/Downloads/ComPilot-Stage1D-c9i8-20261202/`；已解包原始证据：`C:/Users/2025111355/Downloads/CP1D-eed7d67/cpu-return-eed7d67/`。
- 归档 SHA-256：`f629f98dab8083fbab1c779a2171fdf998412226dcb95fcccda701d7019e3eba`。本地传输哈希一致，458 个登记文件哈希全部复核通过，六条 selected/baseline ELF 均复核一致。
- 旧版本 `8779362`、`fae3059`、`0d6c0d6` 的失败现场与归档均保留。每次发现硬闸门失败即停止；明确修复并另立版本后才完整重跑，没有拼接通过项或选择性重发请求。
- 修复专项：166 passed、1 skipped；启动器最终专项：23 passed，三个审查问题已关闭。
- 最新本地提交 `e263c7f` 全量：**539 passed、4 skipped、190 subtests passed，83.38 秒，退出码 0**。日志 `e263c7f-full-pytest.txt` 保存在本地证据目录。Windows 跳过项不冒充 Linux 实测，Linux flock 另有本轮原生证据。

当前只交付验收结果，Stage 2A 尚未启动。实机冻结点为 eed7d67；后续启动器和报告提交不冒充
已在云端执行的代码。是否进入 30-run 正式实验，由用户人工核验后决定。
