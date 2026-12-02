# Phase 2 Stage 1D 开机前本地验收报告

后续状态（2026-12-02 23:44）：`eed7d67` 已在新 8-vCPU 主机完整通过真实 Stage 1D 十项硬闸门，Stage 2A 未启动，等待人工核验；详见 [原生验收报告](phase2-stage1d-native-eed7d67.md)。最新本地启动器提交 `e263c7f` 全量测试为 539 passed、4 skipped、190 subtests passed。以下保留最初开机前报告，不改写历史结论。

日期：2026-12-02。分支：`phase2/stage1b-g-v1`。实施基线：`252f1bc257887d830b6af35b02341bd1a5156df9`。本报告随工程保障提交一起冻结，提交号以 Git 历史为准。

**本地工程验收通过：474 passed、4 skipped、190 subtests passed；退出码 0。原生 Stage 1D 尚未执行，Stage 2A 禁止启动。** 本次保留已批准的路线 2 架构，没有新增研究模块。所有 pytest 均在 Windows 本地执行；澄清测试位置期间仅对既有 GPU 主机做过只读主机名/目录/Python 环境检查，没有上传、服务器 pytest、云端开机或模型 POST。

## 六项工程保障

| 项目 | 本地结论 | 实现与证据 |
|---|---|---|
| 状态角色命名空间 | PASS | `@S<number>` 绑定 run 内唯一已提交状态，不再由树深度决定。同深度兄弟互不接受对方角色；成功批次的内部临时状态、失败批次均不占公开编号。`~2/~3` 消歧解析及重放有覆盖。Checkpoint v2 保存完整 SHA-256 → 短编号、短编号 → 完整 SHA-256、下一编号；恢复校验双向一致性，并支持旧格式迁移。 |
| A+ 公平性 | PASS | 使用冻结 `P0.6.1/scope/scope_summary.py` 生成初始 `scope_prompt`，固定来源哈希；A+ 每次消息完整保留一次静态 scope，并在恢复封印中记录其哈希。未验对候选不更新 active，只有独立数值验证 `VALID` 才推进。三臂协议与 manifest 均登记 `initial_analysis_requests=0`。 |
| 物理认证账本 | PASS | 独立记录 `g3_binder_calls`、`native_legality_calls`、`native_prefix_replay_steps`、`state_cert_seconds`、`process_wall_seconds`；与 `atomic_action_attempt` 分开。根状态认证单独保存到 `setup-costs.json`，恢复不重复计入；汇总给出 setup、round 与总认证成本。 |
| 统一 Finalizer | PASS（Mock） | 三臂共用终验入口，锁定最终调度、完整 ELF SHA-256、路径与测量键；检查存在性、ELF 标识和前后哈希。独立输入验证、交错配对确认、未调度基线自身确认均保留证据。JSON 和 `run-summary.md` 严格分列搜索与终验 speedup。 |
| Stage 1D 三段验收与十闸门 | PASS（Mock） | 原生适配器和一键/分段 CLI 已实现；每项 FAIL、UNKNOWN、缺失、证据哈希错误均 fail closed。分段合并要求代码/环境一致及证据文件完整；Mock 结果不可获得 Stage 2A 资格。 |
| Stage 2A 预注册清单 | PASS | 固定 gemm-MEDIUM、3mm-MEDIUM × 5 seeds × 3 arms，共 30 runs；配对区组随机次序已固化。单条 30 次 HTTP、总上限 900，失败/硬件异常停机条件已登记；不会自动启动。 |

### 公平性与账本口径

冻结 A 的候选评估路径先评估候选、再更新调度上下文，没有要求在 B/V/E 之前发布候选为 active。本实现统一为独立数值验证 `VALID` 后更新；编译失败、无效/未知验证、缺失制品均保留原 active。测试同时断言 B/V/E 回调看到的仍是原 active。

Phase 2 三臂统一取消独立初始化分析请求。每条 T=30 的 HTTP 预算全部用于优化回合，重试也占预算；这一口径与 Phase 1 区分登记于 `REQUEST_PROTOCOL`、运行封印、结果报告和 manifest。恢复后的请求口径与静态 scope 必须一致。此前 `252f1bc` 的最大 3886 token 结果不能替代新增静态 scope 后的真实上下文检查；运行时保留 tokenizer/context window 预检，真机复核待 Stage 1D。

`g3_binder_calls` 是 G3 发起绑定的次数；`native_legality_calls` 在真实 TiraLib server / coordinate witness 执行边界统计，包括失败调用及 witness，排除编译器和计时器；原生实现提供计数时优先使用实际边界增量，旧 Mock 才使用调用记录回退。`native_prefix_replay_steps` 累计实际认证所重放的完整前缀长度。缓存命中不得增加这些物理计数。状态认证时间及 run 进程墙钟使用单调时钟；恢复累计执行时间、不计停机间隔，正常 CLI 退出包含 native runtime 清理。

### Finalizer 合同

Finalizer 不重新搜索候选。独立验证 seed 为搜索 seed + 47000；按冻结 Phase 1 `P0.5/evaluator/measure.py` 档位确认：基线延迟 <100 ms 时为 11/24/40 blocks，100–1000 ms 为 7/11，>1000 ms 为 5/7；使用冻结的交错配对及早停规则，并核验原始记录与重新计算的统计值。基线自身独立确认；同一 ELF 的基线身份结果固定为 1.0。

终验结果持久化后恢复只审计、不重新抽样；已锁定 selection 而缺少完整结果的中断 fail closed。缺失/篡改 ELF、无效验证、噪声、缺失原始配对数据均不发布确认加速比。搜索阶段的 `search_incumbent_speedup` 与独立终验 `final_confirmed_speedup` 不可互换，终验未完成时后者为 null，Markdown 为 UNCONFIRMED。测试用 2.0 与 1.5 两个不同值确认两种输出不会混列。分段暂停不提前 Finalize，正常预算终止才调用。

## 原生验收入口（已实现，尚未执行）

`scripts/accept_phase2_stage1d.py --stage {0,1,2,all,merge}` 支持分段和连跑；必需参数为 `--out`、`--snapshot`、`--pilot`、`--tokenizer`，当前 GPU 权重回执通过 `--gpu-receipt`、`--receipt-nonce` 提供。实际执行必须等后续明确安排。

- Stage 1D-0：真实 CPU/缓存/SMT 与绑核、Halide/Tiramisu 实际 target、库/编译器/源文件指纹、Tokenizer/模型权重、磁盘空间、独立 Linux 进程 flock 和噪声门控。预期 CPU 为 Xeon 6982P-C；与历史冻结硬件的差异如实记录，异常阻断。target 观察器同时比较生成对象哈希；flock 检验实际锁竞争与释放。模型回执收集脚本 `scripts/collect_phase2_model_fingerprint.py` 读取权重与 `/models`，使用 nonce 与时效校验；它不会自动 SSH 或启动模型服务。
- Stage 1D-1：固定动作驱动真实 runtime，覆盖 gemm 的 Tile2D 后 Interchange、3mm 三阶段独立 Parallelize 批提交、共享 L0 冲突保态、批内第二步失败回滚、三层缓存成本与 checkpoint 恢复。第二步失败用显式故障注入制造，第一步仍真实认证，故障注入单独标记，不能伪装为原生调用开销。
- Stage 1D-2：A+ / A+G / D+G × gemm / 3mm 共六条真实模型 smoke，每条最多六次 HTTP；要求真实 POST、各臂认证、真实 B/V/E 和 Finalizer 均成立，失败立即停止后续段落。

十项硬闸门为：环境指纹、真实模型 POST、三臂原生认证、三臂真实 B/V/E、作用域冲突拒收保态、独立批次、缓存账本、Checkpoint 恢复、Linux flock、Finalizer。任一 FAIL 或 UNKNOWN 均返回非零；仅执行部分段落时，未执行的闸门仍是 UNKNOWN。所有项的失败、未知、缺失和证据篡改均有 Mock 测试。

当前 `reports/stage1d-gate.json` 明确记录 `mode=offline-not-executed`，十项均为 UNKNOWN，整体 FAIL，`eligible_for_stage2a=false`、`stage2a_started=false`。这份文件真实表达尚未取得物理证据，不代表本地单元测试失败。其退出码判定为 1。脚本没有 Stage 2A 自动启动路径。

## 冻结 manifest 与历史保全

`stage2a_manifest.frozen.json` 固定 seeds 为 11、23、37、53、71，采用 `sha256-sorted-paired-blocks-v1` 固化十个 workload/seed 配对区组及区组内三臂次序。完整 30 条顺序以文件为准；发布后拒绝静默覆盖或更改。规范化 payload SHA-256：

`badbf7991787cb07bf57a27771e41a06298081b7d4804255e584f7b7c3d2bb01`

停止条件包括任一闸门非 PASS、硬件异常；恢复必须保留次序、POST 日志与剩余预算。清单是预注册工件，本次未执行任何 run。

冻结文件与历史归档 diff 为空；`reports/phase2-stage1d-freeze-check.json` 保存复核结果：

- Phase 1 45 runs 外层归档 SHA-256：`63dcebde0f034ca0591b6a331e247724c0904f93221a6dc3b62c61701d0b6516`。
- `B-double-prime.txt` SHA-256：`5af4c63d1ea61f9be9e3616a3ff82be3f80affb21b3eee54a5dfba59275f9ca1`。

## 本地回归证据

Windows 本地、Python 3.14、pytest 9.2；使用仓库外的临时虚拟环境。最终命令在 `m3m4-sandbox` 中执行：

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
& 'C:/Users/2025111355/AppData/Local/Temp/compilot-stage1d-venv/Scripts/python.exe' -m pytest tests -q -ra --tb=short --basetemp 'C:/Users/2025111355/AppData/Local/Temp/compilot-preflight-final-20261202-b'
```

最终结果：**474 passed, 4 skipped, 190 subtests passed in 81.22s，exit 0**。原始输出（仅规范化文本换行）：`reports/phase2-stage1d-preflight-pytest.txt`。专项包含兄弟隔离、临时映射、消歧、checkpoint 双向一致性、A+ scope/active、公平预算、实际调用边界、Finalizer 闭环、六 smoke 调度、十闸门逐项 fail closed 和 manifest 冻结等；并完成独立代码复核及修正。

四项跳过均公开保留：

1. `test_real_vg_controller_integration.py`：需要明确设置 `COMPILOT_NATIVE_TESTS=1` 的已配置 Linux 原生编译环境。
2. `test_real_vg_macro_edge.py`：历史 `/tmp` 原生二进制未随归档分发，需要原证据主机。
3. `test_stage1d_acceptance.py`：真实独立进程 flock 必须在 Linux 实测。
4. `test_stage1d_native.py`：Linux flock。

本地历史测试的绝对 Linux 路径/缺失夹具/CRLF 问题已修复：改用已有真实归档 receipt，源码夹具固定 LF，从现有 Phase 1 归档抽取带 SHA-256 的压缩 ELF 夹具，相关性 join 改为明确标记的自包含单元夹具。历史 ELF 仅解析、未执行；不修改冻结生产代码或历史证据。局部问题复现输出保留于 `reports/phase2-stage1d-legacy-diagnose.txt`，它不是最终全量结果，也不冒充隔离的原始基线全量运行。默认 pytest 临时目录 ACL 问题通过指定独立 basetemp 解决。

本地结果证明工程逻辑与 Mock 合同通过；真实模型行为、Linux 原生编译/验对/测速、硬件噪声与性能结论仍等待后续授权的 Stage 1D。提交后由用户自行推送 GitHub，本次不执行 push。
