# PASS_OFFLINE_IMPLEMENTATION · Phase 2 Stage 1B / 1C 验收

**Stage 1D 原生环境集成待验证。** Stage 1A 检查点为 `575fcba652d4e39feb08b0031967eb92e934fb1a`。Sprint 2 在其子分支 `phase2/stage1b-g-v1` 实现，实际启动云主机、模型 POST、原生编译、独立数值验对及内核测速均为 0。以下认证重放使用封存的原生证据，控制器预算测试使用本地模拟回执。

## G2 冲突与逐步召回

| Stage 0 的 gemm 冲突来源 | A | D | E | 合计 |
|---|---:|---:|---:|---:|
| 有原始失败步骤、绑定记录和实际所有者不一致的案例 | 46 | 47 | 31 | 124 |
| 被标记为 SCOPE_COMPATIBLE | 0 | 0 | 0 | **0/124** |

验证脚本逐条读取失败动作前的真实状态，按各计算块对应的实际 `node_id` 独立找出冲突，对照当时状态能提供的整个菜单。124 条均未进入菜单。可恢复率的分母另取 6 条成功轨迹中实际执行过的 22 个步骤。回放逐步核对版本角色、影响集合、已确认前缀、坐标证明和 native AST，再调用同一 G3 入口生成下一个状态。下表的倍数来自历史配对终验。

| 历史轨迹 | 代表动作 | 菜单直接暴露 | 经 UNKNOWN 认证 | 逐步召回 |
|---|---|---:|---:|---:|
| gemm/s53/A p027，2.452034× | comp01 依次 Tile2D(L1,L2,32,16)、Interchange(L2,L1)、Parallelize(L0) | 3 | 0 | 3/3 |
| 3mm/s11/D p015，5.574159× | comp01、03、05 各 Tile2D(L1,L2,32,32)，随后 comp00、02、04 各 Parallelize(L0) | 6 | 0 | 6/6 |
| 3mm/s11/D p009 | 三组 Fuse | 3 | 0 | 3/3 |
| 3mm/s37/D p012 | 两组 Parallelize 与 Reverse | 4 | 0 | 4/4 |
| fdtd-2d/s23/E p021 | 两次 Tile2D 与两次 Unroll | 4 | 0 | 4/4 |
| fdtd-2d/s11/D p022 | Fuse 后接 Interchange | 1 | 1 | 2/2 |
| **合计** | | **21** | **1** | **22/22** |

`fdtd-2d/s11/D/p022` 的第一步 `comp01.Fuse(comp00,L0)` 涉及多计算块。G2 给出显式 UNKNOWN 入口，G3 消费该前缀的原生合法回执后才产生子状态。两条冠军的加速比分别用各自 11 个原始块的配对比值中位数复算。另对冻结 V-G 原有 15 个接受用例的 19 个动作回放了菜单，覆盖全部 8 类原语。这些结果衡量指定历史样本的接口覆盖，在线搜索收益待测。[逐案例 JSON](phase2-stage1bc-replay.json)

## 认证、回滚和控制器

| 检查 | 已验证行为 |
|---|---|
| G1/G2 身份与作用域 | 每个编译器签发状态保存父状态、版本、完整前缀、树和回执。完整契约导出角色 ID、lineage 和所有权。G2 使用固定源码中的 level_of 与 ensure_scope，G3 对实际返回的所有者调用 expected_ownership / verify_ownership。可见层与原生调度坐标分开处理。 |
| 原语边界 | Tile2D/3D 按有序相邻轴枚举，保留原生填充；Interchange 枚举不同层对。未证实嵌套等前置条件的路径须经原生验真。Skew 检查有序相邻轴，Unroll 参数和分支历史均纳入检查。 |
| 独立批次 | 真实 3mm 冠军的最后三个并行目标分别属于 AB、CD、E 阶段。三步保持原顺序，每步后重绑定余下动作，三步成功仅提交一次、状态版本加一。gemm 两个不同 receiver 共享 L0 的批次在首次原生回调前拒绝。 |
| 原子失败 | 第二步出现原生否决、受影响计算块错误、前态错误、坐标证明缺失或动作文本不匹配时，均返回原始状态；第三步未执行。另测首步后剩余角色变化、跨版本角色或动作 ID、伪造 ID、批次超限及混用非并行动作。失败回执保留全部已尝试前缀供审计。 |
| A+G | 模拟正确轨迹 1.0× → 0.8× → 2.4× 中，慢节点成为 active，并实际产生快子节点。VALID 且未确认可推进 active，incumbent 仅采用合格奖励。INVALID 拒绝推进。回退和重置更新指针并计 POST，B/V/E 为零。 |
| D+G | 使用冻结的前沿选择器与 Stage 1A 自身 Q 修复。相同父节点、完整状态与测量键的缓存命中按原规则去重。REVERT/RESET 被拒绝且计费。完成轮次恢复后树、Q、账本与下一次选父一致。真实 3mm 归档联测另走了一次默认节点构造、Stage 1A 缓存和恢复路径。 |
| 双口径账本 | 一条 APPLY 计一个 independent_schedule_attempt。另记提交的 atomic_action_attempt 与实际触发的 atomic_native_check，批次在第 2 步失败时可分别为 3 和 2。整批只提交一次 certified_transition。POST 重试、logical_request、B/V/E、H、Token、revert/reset、candidate_origin 及原始回执分列。direct_complete 作为保留来源。 |
| 请求及断点 | 两臂共用同一 G 状态与菜单，无 Top-2、M4-in-Prompt、前缀恢复或覆盖摘要。每次 POST 前登记意图，已收到的回执可恢复；崩溃导致 POST 或物理操作结果不明时保留现场，停止自动重试。 |

## 运行与证据

- [G1 / G2](../phase2_g/state.py) 与 [固定 V-G 源函数加载器](../phase2_g/vg.py)；[G3 及冻结绑定器适配器](../phase2_g/transition.py)；[A+G / D+G 控制器与账本](../phase2_g/controller.py)。
- 模型接口压缩了重复的身份和参数说明，完整审计契约单独保留。对 3mm p015 的初态及三次分块后状态，菜单分别保留 138 / 318 个选择，紧凑表示分别为 7,106 / 14,900 字节。这里统计序列化字节；实际模型 Token 消耗留给 Stage 1D。
- **Sprint 2 专项 pytest 52 项通过**。全沙盒 277 通过、22 失败，另有 185 个子测试通过。Stage 1A 本机基线为 225 通过、22 失败。失败用例 ID 逐项相同，相关旧测试依赖封存 Linux 路径、ELF 夹具和预构建原生程序。[完整本地 pytest 输出](phase2-stage1bc-pytest.txt)
- 本次只新增 Sprint 2 文件。Phase 1 tar 的 SHA-256 为 `63dcebde0f034ca0591b6a331e247724c0904f93221a6dc3b62c61701d0b6516`。读取 tar 内的两端终态回执，均为 6 份、1,477/1,477 匹配，回执清单 SHA-256 为 `b27b60e36a673e0ff1b25a6dece4d628e5ca66b713d8fd07063d9c4d21fbe108`。本轮重新校验本地 tar 与回放 run 包，未在远端重算这 1,477 个文件。
- 在 `m3m4-sandbox` 下执行 `python -B scripts/verify_phase2_stage1bc.py` 可从原始 tar 复算 JSON；`python -B -m pytest -q -k stage1bc` 复跑新增验收，`python -B -m pytest -q` 运行全沙盒。Stage 1D 及 Stage 2A 等待人工批准。
