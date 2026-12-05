# R3.2 最终收尾：第一步本地验收

基于 `0e222f6`；本轮仅本地实现/回放与 Git 提交推送。0 云连接、0 LLM/HTTP、0 原生编译/测速；未执行 0-LLM 原生功能验收，未启动正式 R3.2A。

## 1. 模型视图与真实请求路径

`Session.request → NeutralPost.prepare → enforce_window` 使用 hash-pinned Qwen2.5-Coder-7B-Instruct tokenizer（revision `c03e6d358207e414f1eca0bb1891e29f1db0e242`，四文件 SHA-256 见 JSON，local_files_only）。从 3 份已核验封存包恢复真实状态、注册编号、ROOT access 绑定、测量、cohort、原始拒绝提案及探索状态，重建 30 条历史决策点；B/C 使用相同基础历史与 15/30 预算。并未假定新坐标补丁会复现历史性能。

默认进行精确 JSON-pointer `same_as` 引用共享，固定编译器结构与角色不截断。基础 history 优先、CSE 单向引用；最近两个完整 cohort、全局父状态/动作账本均保留，内部日志不变。重复证书按原始候选/测量引用分组，保留重复次数、候选编号与每个新状态身份。单测递归解引用后与原对象相等，B/C 基础部分完全一致。

下表的“旧表”是之前基于 recorded wire 的投影值，不能与新重建请求视为同一未压缩输入。新的前/后两列在同一次真实最终路径上测得；补回早期拒绝的 proposal/idempotence 和真实 branch，未用旧 wire 直接代替 Session。

| 已知案例 | 旧投影过窗值 | 本次最终路径压缩前 | 压缩后 | 8192 内预留 512 后余量 | 门控 |
|---|---:|---:|---:|---:|---|
| gemm r6 / S9 | 7782 | 12977 | 6894 | 786 | READY |
| seidel-2d r4 / S0 | 7929 | 19686 | 6307 | 1373 | READY |

原始定位：GEMM `gemm/events.jsonl:158`（POST_STARTED，旧投影 POST_FINISHED:159）；Seidel `seidel-2d/events.jsonl:48`（旧投影:49）。包名、每轮状态/事件行号、最终 payload SHA-256 见 `r3-1c-r32-final-path.json`。

| 历史算子 | 请求数 | Arm B 压缩后最大 | Arm C 压缩后最大 | C 最小余量 |
|---|---:|---:|---:|---:|
| covariance | 2 | 3732 | 5586 | 2094 |
| gemm | 6 | 5599 | 6894 | 786 |
| 3mm | 2 | 3842 | 5520 | 2160 |
| atax | 6 | 3443 | 4639 | 3041 |
| fdtd-2d | 2 | 3685 | 5321 | 2359 |
| jacobi-2d | 6 | 3618 | 4893 | 2787 |
| seidel-2d | 6 | 5271 | 6340 | 1340 |

30/30 决策点、B/C 共 60 份请求全部 READY。历史 Cholesky 无已发送请求，未伪造第八算子在线轨迹；本次正式冻结仍仅四算子。阈值维持 7168/7680，固定核心无法容纳仍 CONTEXT_BUDGET_EXHAUSTED，Finalizer 保留。

## 2. 真实认证工厂与执行入口

新增 `r3/runtime_v2.py`：先核验旧 binding/coordinates/split_proof 源码与独立补丁 manifest，克隆版本化模块；在原 NativeRuntime 构造之前注入。真实 `BoundSchedules.module → FrozenBinder.native → Engine.certify` 对象链核验，ROOT 必须由新 binding 的空调度原生见证签发，记录 ROOT 身份/证书 SHA-256、工厂文件指纹与构造调用。历史源文件不修改，异常退出也恢复临时构造器。版本字符串单独存在不能通过。

新增 `scripts/run_r3_2a.py`：默认仅打印冻结 24-run 计划，`--execute` 才导入/创建原生运行时。先要求显式正式放行及同开机原生功能验收 PASS；校验干净提交、配置、隔离输出、tokenizer、GPU 新鲜回执、实际模型指纹、库、Target、flock 与冻结噪声预检。两臂均执行 ROOT access/表达式/UNKNOWN依赖/0 tested 四断言。每 run 独立目录和运行时生命周期；普通 STOP/预算/无收益/上下文终止继续 Finalizer/下一 run，数值、证据、环境及 Finalizer 异常熔断并保留事件。

该链目前仅经离线 Mock/静态与真实 tokenizer 验证，不宣称云端原生验收通过。预检、baseline/ROOT、在线搜索、Finalizer 回执分开保存；执行器不自动启动后续实验。

## 3. 重新冻结

新有效配置 canonical SHA-256：`c796bc64574771dedd93df5c1a260dcf6839f770842a0022b42944311b1c5455`。
旧 `77f9b18d22fe0a0bd66ec8692b01e4b285fae6feb04cb6903ca6fd68aca4fb82` 完整原文件保存在 `r3/r32a.reviewed-0e222f6.json`。

源码清单加入 census、真实 24-run 入口、bootstrap 以及新 R3 模块。配置逐字段比较确认仅 source_fingerprints 变化；四算子、301/401/501、B/C、15 HTTP/30 candidates、360/720 总上限、中立 Prompt、P v2、状态阈值、Finalizer 与 0 在线额外原生探测均不变。具体 24-run 顺序见 frozen JSON，仍按 seed-major、算子顺序 gemm/covariance/jacobi-2d/seidel-2d，相邻配对 BC/CB 交错。

## 4. 本地验证与后续边界

- 全量本地 pytest：1151 passed、5 skipped、190 subtests passed。新增 8 项专项测试（工厂链/伪版本拒绝/恢复、默认去重与可逆性、重复身份保留、真实历史最终路径等）。
- 最终专项复核：52 passed；真实 dry-run `--check` PASS，默认不执行。
- `check_r3_isolation.py` PASS，冻结 d77c013 R2 检查 PASS；P v2、state/prompt、旧 phase2_g 与旧 vg 差异为空。
- 6 个封存完整包 SHA-256 复算全部不变，见 `r3-1c-r32-final-integrity.json`。
- 独立只读代码审查发现的历史拒绝 proposal 和 branch 回放遗漏已修复并复核。

0-LLM 原生功能验收仍遵照已冻结 `r3-1c-r32-unroll-native-plan.md`（Seidel f=2/199/16/64、零下界对照、原生非法负例，保持无 LLM）。必须通过本次 open_native_v2 工厂构建，完整保存认证、ELF、数值与计时证据；本轮不执行。正式入口需 `--native-acceptance` 记录 status=PASS、当前 config_sha256、certification_version=r3.2-unroll-origin-v2、当前 boot_id，并显式 `--pilot-reviewed`；这些是将来验收/人工放行输入，不由本轮生成 PASS。

离线复核：`python -B m3m4-sandbox/scripts/run_r3_2a.py --check`。完成本地提交推送后停止等待简短复核及第二步具体执行安排；不连接云机。
