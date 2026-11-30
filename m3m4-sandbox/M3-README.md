# M3 v1.1 · 离线模块与验真入口

当前契约见 [M3 v1.1 正式设计](M3_UCB_guided_Skeleton_Tree_Search_设计方案_v1.1.md)。上一版见 [M3 v1.0 正式设计](M3_UCB_guided_Skeleton_Tree_Search_设计方案_v1.0.md)。历史原文见 [v0.9 设计稿](reports/design-m3-v0.9.md)，SHA-256 为 `c837580203c452741ecb2297e7109810c65fea4eec375e10cd0bdb1cde60635d`。本目录实现沙盒状态机。用于正式实验的探索参数、在线预算和模型调用尚未登记。

| 模块 | 职责 |
|---|---|
| m3_search/keys.py | 四层身份。按完整有序绑定动作、稳定迭代器、作用域及源程序/形状形成骨架。Tile 和 Unroll 的数值改为带类型的槽位；Skew 必须提供原生系数。只有完全相邻且绑定一致的重复 Parallelize 可折叠。 |
| m3_search/state.py | 具体节点、父子边、失败尝试、原始请求/响应、独立全局最佳与 JSON/JSONL 检查点。允许同骨架上不同节点共存。 |
| m3_search/diff_step.py | 对已解析的完整动作列表做精确有序比较：ADD、DELETE、REPLACE、PARAMETERS；全同和多编辑分别记账，不拆动作。 |
| m3_search/selector.py | 可扩展前沿上的 UCB；Q 只读去重的有效配对性能样本。独立数值验对通过后，从同场正耗时块计算 median(log baseline − log candidate)。 |
| m3_search/cache.py | KernelCodeKey 缓存固有静态证据。完整 MeasurementCacheKey 才能返回带来源的 V/E 回执。独立验对信息、配对原始块或有效性证明缺失时拒绝缓存。 |
| m3_search/distiller.py | 完整活动调度、公开合法层级的祖先路径、骨架和 ELF 均不同的全局 Top-2、作用域化失败、最新 M4 事实。超过上限先省略较早细节，必需内容仍放不下时返回 ContextOverflow。 |
| m3_search/controller.py | 配置、单轮编排、每轮及累计 T/A/S/B/V/E/H。所有外部阶段均通过显式 hook 注入；单元测试使用回执夹具。 |

### v1.1 冻结契约

- 不同父路径到达相同状态时分别保留 SearchNode 与 SearchEdge，沿实际祖先链按测量身份回传。同父节点上的完整重复状态可在契约一致时升级既有测量。
- ArtifactSymbolKey 用 ELF SHA-256 和目标符号复用静态事实。完整 MeasurementCacheKey 匹配才能复用 V/E。其派生的 execution_contract_fingerprint 包含目标 kernel 的 architecture、abi，并保留线程、绑核、编译环境、输入输出及测速协议；偏离 run 或已有节点契约时记为 EXECUTION_CONTRACT_MISMATCH。已有节点升级还要求完整测量键相同；同 ELF、同执行契约下切换符号或作用域时记为 MEASUREMENT_KEY_MISMATCH。
- Config.duplicate_elf_penalty 默认 0.35。重复 ELF 降低探索优先级，分支仍可扩展。根节点保留空前沿预算保底。
- DUPLICATE_ARTIFACT 事实只交付给匹配父节点及 PARENT_SCOPE 的上下文。public_levels() 使用公开层级，已证实无公共层级显示 []，缺失血缘显示 UNKNOWN。

### v0.9 到 v1.0 的扩展契约

B′ 继续返回完整 Schedule。每轮保留原始响应，按父调度生成有序 edit_ops。成功扩展只建一条边与一个实际子节点，depth 增一。一个编辑为 SINGLE_STEP，多个为 MACRO_STEP。零编辑 NO_OP 写入父节点失败尝试。蒸馏保留完整 Active Schedule，并在预算内展示父节点近期尝试、失败原因和相关静态证据。

合法性适配器只记录原生回执证实的前缀。重复前缀的键隔离 run、程序、计算块和迭代器作用域、前提、编译器与 Target。节点证据可多次渲染。尝试级 m4_evidence_delivered 仅在有效原始响应和实际送达的反馈随检查点持久化后成立，异常与截断保留 False。

离线配置默认 max_skeleton_expansions=12、max_skeleton_no_improve=3、min_paired_blocks=3。按被选父节点的 SkeletonKey 累计扩展次数，包括失败；连续无改善按新取得的唯一合格测量计数。独立验对有效、CONFIRMED、显式 noise_flagged=False、正且有限的配对块数达到门槛后，才能以块内对数比中位数计奖。相同测量在同一祖先只计一次。旧状态恢复时重新审查测量资格。KernelCodeKey 同时包含 ELF 架构和 ABI；缺少这两项的旧静态缓存不复用。

[本轮复核](reports/M3-v1-review.md) · [逐提案 M4 关联表](reports/m4-p1-correlation.md)

### 使用与恢复

`Controller(root, Config(...), baseline_key=baseline_key).step(hooks)` 执行一次扩展，最多发起一次提案调用。具体回执接口和成功、失败、STOP、缺失身份、UNCONFIRMED 的可执行例子见 [M3.0 测试](tests/test_m3_0.py)。默认参数用于工程验真。UCB 平局按 seed 与稳定节点 ID 的哈希裁决。调用方可以传冻结 tokenizer 的计数函数；缺省采用保守的 UTF-8 字节上界。

`controller.save(directory)` 写入带完整快照和校验的 `history.jsonl` 与最新 `state.json`。在已完成轮次之间调用 `Controller.load(directory)` 可恢复树、缓存、账本与配置。轮中外部调用还没有事务级恢复协议。Same-H 按活动控制器墙钟时间判断阶段准入；已获准的同步 hook 返回前可能超过截止点。测试中的 B、V、E 计数代表夹具阶段调用；本次实际编译、模型请求和性能评测均为零。

### 离线复核

在服务器沙盒下执行。搜索行为脚本只读取封存回执指定的 run。B′ 兼容性脚本另行读取中断 run 的持久化响应并复原父调度。两份 Markdown 和 JSON 的逐项证据与分母独立保存。

```bash
cd /root/ComPilot-research/m3m4-sandbox
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=/tmp/m4-work
export PYTHONPATH=/tmp/m4-work/dependencies:$PWD
PY=/root/miniconda3/bin/python
"$PY" -B -m pytest -q -p no:cacheprovider --basetemp=/tmp/m4-work/m3-review
"$PY" -B scripts/audit_bprime_single_step.py --frozen ../feasibility-v1.1 --output reports
"$PY" -B scripts/audit_p1_search_behavior.py --batch ../feasibility-v1.1/P1-Batch1 --a1 reports/a1.json --out reports
```

[兼容性逐 run 报告](reports/bprime-single-step.md) · [封存轨迹行为审计](reports/p1-search-behavior.md) · [状态机验真与立项判断](reports/M3.0-复验简报.md)
