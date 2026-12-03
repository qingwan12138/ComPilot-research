# R2 Pilot：Online Skeleton–Parameter Decoupling（R2.0 冻结规格）

日期：2026-12-03。基线提交：`4b9995b4f760338f9620665ac841bdb898480104`（含已评审 R1 `e841980`）。本交付仅本地实现和离线验证；不代表原生 smoke 已通过，也不授权执行正式实验。

## 范围与四臂

| 臂 | 协议/提议源 | G v1.1 | P | HTTP/具体候选上限 |
|---|---|---|---|---|
| A | 冻结 CompleteController / A+ 完整调度 | 关 | 关 | 30 / 30 |
| B | 冻结 A+G 消息协议，线性状态推进 | 开 | 关 | 30 / 30 |
| C | 同 B | 开 | 开 | 30 / 30 |
| D | 编译器当前状态导出的确定性骨架 | 开 | 开 | 0 / 30 |

配置见 `configs/r2-pilot.frozen.json`，注册表为 `r2.core.ARMS`；底层 `normalize(enabled=...)` 和 `instantiate(enabled=...)` 是相互独立的显式开关。未导入 R2 的现有入口行为不变。不引入 L、树搜索、MCTS/UCB、Cost Model 或训练。

所有历史已跟踪文件保持原字节；A+/G v1.0、G2/G3、M3/M4、Controller、消息与 Prompt、R1 和封存归档均不修改。R2 只新增包、测试、离线验证器、规格和报告。新协调器只负责有界同父候选组、双预算及线性提交，不修改冻结控制器主体。

## G v1.1

仅接受可信注册表选出的完整 SHA-256 状态身份、对应 run 内短 ID 和已认证 State。外部响应的 `base_state_id=S<n>` 与整数 `state_version=n` 必须同时匹配；父状态不是模型输入可替换的对象。

只在原语轴位置机械映射裸 `L<n>` 或精确同名裸角色；要求当前角色表内、同 receiver 恰有一项匹配。保留原语、数值、Fuse 对象和批次成员及次序。旧状态显式 @role、跨 receiver、缺失层级、歧义、未知原语、错误个数和非法数值拒收。显式 @role 绝不重新绑定。仍调用冻结 `native_submission` / `_resolve_external`，没有跳过 G2 作用域、结构前置条件或独立批次校验。

日志保存原始请求/模型回复、解码响应、完整父状态身份、原始与规范化 delta、逐 token 映射及拒收原因。G2 拒收也保留已完成的映射。映射不是原生合法性证明。

119 条历史回归的层级口径：关闭开关 119/119 原 `INVALID_SUBMISSION`；开启后单动作 G2 98/119，叠加批次/结构检查后 90/119。29 条仍拒收，不运行 G3 或重做 Stage 2B.1。

## P 参数域与确定性次序

仅实例化单动作 Tile2D、Tile3D、Unroll。无参数变换、不支持变换或多成员批次不扩展，原具体提案只执行一次。

先要求原提案本身通过冻结 G2；P 不修复非法原参数。对于变换影响到的每个计算条目和每个相关循环层级，静态 lower/upper 必须是整数、extent ≥ 2，所有相关条目的完整 `(lower, upper)` 一致；任何缺失、未知、pieces/uncertainty 或混合边界均 `FALLBACK_ORIGINAL`。重复计算条目不能覆盖另一个未知条目。回退仍受正常 G2/G3 和候选预算约束。

对每个实际 extent N，域为 `[2,N]` 中的整除因子与 2 的幂的并集。沿 log(2)…log(N) 四个等距位置吸附到最近域点，距离相同取小值，去重。该边界规则复用 R1 的有效部分，不包含算子名称、冠军骨架或优胜参数。

原始模型参数向量始终第一候选，允许其不在上述离散域中。其余候选在各轴域的笛卡尔积上贪心最大化与已选参数的最小距离：`sum(((log(x_i)-log(y_i))/log(N_i))²)`，并列取参数向量字典序最小值。最多四个不同参数向量。不是固定 16 点的前四点，也没有按历史性能排序。

剩余候选预算为 R 时只取前 `min(R,4)` 项；R=0 不再发请求。每个候选使用同一个不可变父状态独立认证、编译和测试；组内临时候选不签发公开状态编号，不串行叠加。只有选中提交状态获得公开短 ID。

组结束：优先选择数值 VALID 且搜索 CONFIRMED 的最高加速比候选；并列保留先出现者。若没有 CONFIRMED 而有 VALID，沿用“验对后可更新 active”的规则，提交第一个 VALID，但不更新 incumbent。incumbent 只在 CONFIRMED 且改善时更新。UNCONFIRMED 如实保留。

## D 的根状态骨架

必须传入 prefix 为空的已认证未调度根状态。提议接口只有 `(state, serial)`，没有档案、冠军或搜索种子参数。

每轮从编译器 action menu 找出 L0 Parallelize 且与既有 Parallelize 所有权不相交的区域，按 `(receiver, levels)` 字典序取一个。原生拒绝或没有状态推进则停止，不免费换候选；区域数没有三块上限。区域覆盖后，从当前合法 Tile2D 菜单选内层（min level > 0）且最深的相邻轴，并列按 receiver/levels 排序。初始具体参数取各轴边界网格中间索引，再交给 P 的同一四候选规则。完成一次 Tile 骨架或无法获得完整静态边界后 STOP，不执行局部变异。

D 的 3 个 seed 是同一确定性策略的独立测量重复，不宣称三个不同的搜索空间。全部生成/拒绝/重复/编译开销入账，没有免费的历史 Parallelize/Tile 前缀。

## 请求、账本和失败纪律

三条在线臂均无独立初始化分析请求。A 由 FrozenAAdapter 原样委托 CompleteController；保留其静态 scope_prompt、完整调度协议与 STOP。B/C 复用 GroundedController.request 的格式和冻结 make_messages / ModelClient 的 A+G Prompt，不新增提示；G1.1 是接收侧兼容层，Prompt 仍要求 @role。模型种子按冻结 prepare 的 `search_seed + post_index` 递增。

每次 HTTP 实际发送之前扣费并落盘 POST_STARTED，返回后保存完整回执。每个具体提案在后端调用前扣费，非法/重复/G2/G3 拒收/编译失败均不能免费补发；组内失败不改变其余已确定候选的优先级。STOP/REVERT_INCUMBENT/RESET_ROOT 不生成候选，但其 HTTP 已计费。A 在提交响应后、执行前预留候选额度，冻结解析确认 STOP 才释放该额度；执行异常不得退款。

接线修订（基于 15abffb）：上段“非法”仅指已经形成具体调度提案后的 DSL/G2/G3 等错误。传输失败、`response=None`、未提取到唯一调度块/有效外层提案对象只扣已发送的 HTTP，不扣候选。A 的计费边界复用冻结 lexical 的块提取，提取成功的非 STOP 调度块即使 DSL 错仍扣候选；B/C 要求非空字符串 delta 列表的 APPLY_DELTA 对象。此层不修 DSL、不改变冻结解析器；候选扣费发生在原生执行前。

同时记录实际 prompt/completion Token、缺失 usage 标记、B/V/E 回调次数、g3_binder_calls、native_legality_calls、native_prefix_replay_steps、state_cert_seconds、逐候选墙钟与搜索墙钟。B/V/E 是物理回调尝试，不是成功数；G3 内部调用与前缀重放单独记账。完整 native receipt 和逐 block 计时由冻结 runtime 保留。canonical 重复在 G3 之后识别，仍收费且保留已发生 G3 成本，但不重复 B/V/E；编译失败后同 canonical 也不免费重试。

先保留所有成本再停止：无法核验 ELF、数值验对非 VALID、计时不可用、硬件/噪声失败、连接异常或 HTTP 错误。UNCONFIRMED 不是基础设施异常，保留不补跑。异常中断不自动恢复；需人工核对 POST_RESERVED/回执和预算后单独放行，不能重新开一个 run 掩盖失败。

结束时从 incumbent 锁定完整调度与 ELF SHA-256，调用冻结 Finalizer（独立输入、交错配对和 baseline 自确认）。未 PASS 则 `FINALIZER_FAILED`，绝不标 COMPLETE；严格分列 search_incumbent_speedup 与 final_confirmed_speedup。无提升时确认 baseline。环境预检和终验成本独立记录，不能当作免费搜索候选。

## 冻结 24-run 与评价

GEMM/3mm MEDIUM × seeds 17,41,89 × A/B/C/D = 24 runs，18 在线 + 6 无 LLM。按 manifest 的 SHA-256 排序配对区组顺序：先排六个 kernel/seed 区组，再排同区组四臂。不按结果改顺序。每 run 独立输出与缓存，无跨 run 候选/冠军输入。HTTP 总上限 540，具体尝试总上限 720；上限不是必须耗尽额度。

沿用 Stage 2A 的目标、冻结库、绑核、3-block 搜索与 Finalizer 确认档位。预期 6982P-C、8 vCPU/4 物理核/SMT2、L1D48KiB/L1I64KiB/L2 2MiB/L3 504MiB、cache line64B；计时核 [4,2,6,0]，编译/控制核 [1,3,5,7]。实际 Target 必须是冻结的 x86-64-linux-avx-large_buffers-sse41。未来实例身份需单独记录与人工确认，不沿用旧 IP 视为同一环境。

报告逐 seed/臂终验加速比、搜索与终验分列、协议/G2/G3/VALID/CONFIRMED 转化率、候选失败与重复、实际请求/Token/物理费用/墙钟。另给到相同候选数和相同 HTTP 数的截断曲线；D 不能解释为仅“换了 LLM”。B−A 含协议变化，C−B 更接近 P 的边际效应。24 runs 是 pilot，不预先声称统计显著或创新。

## 独立 smoke 方案（未执行）

单独 seed 5，A/B/C/D × 两个 MEDIUM 算子 = 8 条 smoke；每条最多 3 HTTP（D=0）、4 具体候选，总最多 18 HTTP/32 候选。目录、manifest 和报告与正式 24 runs 分离。smoke 不填入正式统计。

放行顺序：本地评审通过 → 人工批准连接与 smoke → 核验代码/模型/环境指纹和 1T/4T 噪声、独立 flock → 8 条 smoke → 人工核验 → 单独批准正式 24 runs。任何阶段均不能自动跳转下一阶段。

硬闸门：冻结文件与 R2 manifest/hash 一致；硬件/Target/库/绑核一致；噪声与 flock PASS；A 静态 scope 与原始协议保留；B/C 原始/映射文本可追溯；P ≤4、同父隔离和双预算无超支；D 零 POST/零历史输入；真实 G3 与 B/V/E 回执完整；逐 block 与 Token 账本完整；Finalizer PASS。任一 FAIL/UNKNOWN 停止并保留现场，不放宽阈值或选择性补跑。模型未自然提出参数化动作时，P 原生覆盖标记 UNKNOWN 并提交人工判断，不把“没触发”算通过。

## 本地接口与复现

`r2.core.Coordinator('B'|'C'|'D', certified_root, sink)`，`round(frozen_model_client, NativeExecutor(runtime))`；D 忽略模型 client。A 用 `FrozenAAdapter(existing_complete_controller)`。现有正式 runner 不被替换。调用这些原生接口需要后续独立授权，本轮只使用 Mock。

```powershell
python -B m3m4-sandbox/scripts/validate_r2_offline.py --root <CP2A解包目录> --archive <原tar.gz> --out <全新证据目录>
python -B m3m4-sandbox/scripts/check_r2_freeze.py
# 在 m3m4-sandbox 下：
python -B -m pytest tests -q -p no:cacheprovider
```

119 回归输出包含档案内相对路径、checkpoint/请求/回复/状态指纹，归档全量核验前后相同。单元测试中的 root fixture 是原始未调度树副本，只用于测试；D 运行时不读取该 fixture。

## 统一评价补充（基于 7f594c4，仅统计层）

评价定义、输入字段、缺失数据政策和复现命令冻结于 `reports/r2-evaluation-spec.md`；离线入口为 `scripts/summarize_r2.py`。本补充不修改 G1.1、P、预算扣减、四臂、24-run 顺序或任何搜索机制。

主指标分别是每算子三 seed 的独立终验加速比中位数、观察到的 Best-of-3，再分别跨两算子取几何均值。仅报告中位数和 Best-of-3，不标作 Best-of-5，也不将三 seed 结果等同于原文大运行池的总体估计。按相同统计量报告 C/B、C/A、C/D；历史最大加速比仅辅助。

必须分开画不同具体完整调度数轴、LLM HTTP 请求数轴（D 不含此轴）；额外保留收费候选尝试数轴。重复与失败仍消耗原候选预算，不因去重而退款；同一次 HTTP 产生的最多四个候选处于相同 HTTP 坐标。曲线使用当时搜索验对且 CONFIRMED 的 incumbent，不回填最终终验结果。正常 STOP/耗尽后的水平延伸显式标记，中断尾部为 UNKNOWN。

实际 Token、G3/原生调用/前缀重放、B/V/E、认证秒与搜索墙钟必须保留失败/重复成本。合法率与认证率使用各自明确分母，辅助诊断不能替代性能结果。缺失终验 seed 不静默剔除、不填成 1×；无法完整确认的组指标为 UNKNOWN。完整调度身份缺失时不猜测去重轴，收费轴仍保留。详见补充规范。

## 原生入口与自动导出接线（基于 15abffb）

`scripts/run_r2.py --mode smoke|pilot` 默认为离线计划；只有显式 `--execute` 才允许进入原生/HTTP 路径。Smoke 固定 8 组 seed5，内部账本 3 HTTP/4候选；Pilot 使用原24组与30/30。CLI 支持显式 `--max-http-requests` / `--max-candidate-attempts`，值必须匹配模式，直接传入 Coordinator/FrozenAAdapter 的 Budget，而不是限制循环轮数。D 的 HTTP 账本固定0。

每 run 的 `events.jsonl` 记录请求预留、原始回执、候选预留/完成、状态、搜索结束和独立 Finalizer；异常也保留已扣预算。`run-end.json` 保存结束账本，`experiment.json` 固化全部名册。自动从日志生成 `normalized-evidence.json`，包括未启动/中断 run 的 UNKNOWN 条目，再调用 `summarize_r2.py` 并执行 `--check`。Smoke 走8组专用汇总，不伪装为24组Pilot，不输出 Best-of-3；Pilot评价公式不变。

输出目录必须全新且位于仓库、冻结输入和参考环境证据之外。执行时强制核对源码指纹/干净 checkout、接受过的库指纹、实际硬件/Target、GPU新鲜回执、绑核、独立flock和1T/4T噪声。失败立即保留现场并停止，不选择性补跑。Smoke 的真实G3/BVE、P扩展或Token记录缺失时 gate=UNKNOWN，非零退出；不会自动启动Pilot。Pilot必须显式提供相同代码/manifest/同开机硬件的已人工接受smoke gate。

具体运行/导出命令及本地验证见 `reports/r2-wiring-validation.md`。本地交付不意味着已运行原生 Smoke。

### Smoke 前最小止损修订（基于 5ddb7d0）

四臂统一在基础设施/产物/验对异常时停止：包括 HOOK_ERROR、ARTIFACT_UNAVAILABLE、INVALID/UNKNOWN 验对、无效验证/计时/编译器回执、原生调用异常和传输/资源异常。A 在冻结控制器返回回执后检查，B/C/D 在每个候选回执后、下一候选之前检查；失败现场及已发生预算/费用保留，不继续发请求或执行组内后续候选。普通 DSL/G2/G3 搜索拒绝、重复、COMPILE_REJECTED、正常 UNCONFIRMED 不因此改成基础设施故障；D 原有无进展 STOP 保持。

P覆盖仍检查原来的两个C臂Smoke，不改变8组名册或D预算。每个C run必须找到同一参数扩展cohort的非原始参数候选：计划、candidate_index/ordinal、完整父状态、HTTP坐标和实际提案一致，并有CERTIFIED、实际B/V/E、VALID、有效配对计时回执及ELF/计时SHA。仅生成多个参数、原始参数成功、重复缓存命中、其他cohort成功均不足。允许CONFIRMED或UNCONFIRMED，不要求速度提升。gate记录具体见证回执；缺失则UNKNOWN，不能自动启动24-run。

完整调度身份优先使用原生canonical；必要时从已认证完整状态/完整调度DSL恢复，同run内有唯一原生身份对应时对齐。无法可靠恢复或对应冲突则UNKNOWN；不猜短角色或增量的完整含义，不将身份缺失加入Smoke硬闸门，也不把后续性能回填到早期提案。四臂、参数策略、Prompt、种子、预算及评价公式不变。
