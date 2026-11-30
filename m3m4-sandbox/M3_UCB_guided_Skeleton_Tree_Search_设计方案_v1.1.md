# M3 v1.1 正式设计：UCB 引导的骨架树搜索

本版冻结 B′ 完整调度接口、Macro-Edge、静态证据反馈、前沿选择和测量契约。节点描述一条路径上的可恢复程序状态，机器码身份用于节省重复评测。一次成功提案只产生一条实际执行的边。完整绑定、合法性检查和独立数值验对沿用 [v1.0 原文](M3_UCB_guided_Skeleton_Tree_Search_设计方案_v1.0.md)。

## 节点、路径和结果升级

控制器保留完整活动调度、参数实例、SkeletonKey、迭代器血缘、计算块作用域、前置条件和逐动作绑定见证。同一父节点再次到达同一完整状态且 ELF 相同，保留原子节点与本次尝试记录。不同父节点到达同一状态时分别建点、建边。例如 A→C 与 B→C 各有独立节点，即使二者可复用同一次测量。全局最佳独立保存。每条实际祖先链按完整测量键去重回传。

同父同状态只有在测量契约匹配、独立验对通过、CONFIRMED、无噪声标记且配对块数达到门槛时才能升级有效测量。此前未确认的节点可以取得首个有效奖励；已有有效奖励时仅接受更优值。奖励是逐块 log(基线耗时/候选耗时) 的中位数。

## 身份和缓存

| 身份 | 冻结用途 |
|---|---|
| SkeletonKey | 归类结构和汇总骨架预算。保留操作数顺序、Skew 因子和稳定迭代器身份；Tile/Unroll 的具体数值保留在节点。 |
| KernelCodeKey | 通过符号、代码及作用域摘要、架构和 ABI 复用固有静态事实。 |
| ArtifactSymbolKey | 以完整 ELF SHA-256 和目标 kernel symbol 定位静态事实。缺少符号的旧 ELF 缓存条目在恢复时跳过。父节点相关的 M4 比较仍按本次事件生成。 |
| MeasurementCacheKey | 完整产物、目标 kernel 和执行契约共同决定 V/E 复用；缓存保留来源及合格测量回执。 |

### 执行契约

`execution_contract_fingerprint` 是 MeasurementCacheKey 的派生属性。取除 artifact 和 kernel 外的全部字段，另取 kernel.architecture 和 kernel.abi，以键名排序的紧凑 UTF-8 JSON 编码计算 SHA-256。字段包括 workload、source、shape、io_contract、compiler、llvm、halide、tiralib、compile_options、target_profile、execution_profile、threads、有序 cpu_affinity、measurement_protocol、paired_baseline、verification_contract。此派生值不改变既有键序列化及完整测量键摘要。

新 run 在构造 Controller 时传入完整 baseline_key。已有根测量必须与该键的产物和完整测量摘要相符；合格根测量同时预填缓存。根仅有一个身份摘要时只核对已提供的摘要；两项摘要均无或仅有一项时，该键只声明执行契约，保留缺失身份且不预填测量。仅保留根测量摘要的旧调用方，可以在取得与根摘要精确吻合的完整键后展开契约；在此之前，其他候选的完整键不能获得奖励。控制器不会用任意候选猜测根契约。

run、节点和提案编译回执均记录指纹。候选偏离 run 契约，或同一搜索状态与已有节点契约不符，均记录 EXECUTION_CONTRACT_MISMATCH，并在读取或写入测量缓存、验对、测速和回传之前退出。已有节点还须匹配完整测量键；相同 ELF 下更换符号或作用域时返回 MEASUREMENT_KEY_MISMATCH。升级函数在写入前再次核验三方指纹和完整测量键。即使缓存中已有其他契约的有效读数也不会使用。若需比较不同线程数、绑核或协议，分别建立 run。保存时冻结 run 指纹，恢复时复核根、回执和节点；已有尝试但缺少 run 指纹的旧检查点不能按本版直接续跑，原始数据可继续用于历史审计。

## 前沿选择

实现中的搜索配置类为 `m3_search.controller.Config`。节点分数使用有效奖励均值 Q 与探索项。探索项分母计入 1 + 节点扩展次数 + 0.5 × 骨架扩展次数；同 ELF 衍生节点的探索项再除以 sqrt(max(2, artifact_hits))。最终扣除 `duplicate_elf_penalty × duplicate_hits`，默认系数为 0.35，可随 run 配置冻结。静态 M4 特征不进入奖励。

父节点遇到重复 ELF 会累计命中次数。局部饱和时优先选择其他可用分支；重复 ELF 本身不会把节点置为 TERMINAL。按 T 计费且没有未饱和的非根前沿时允许根节点突破本地上限，仍服从总预算。Top-2 按有效奖励排序，同时要求骨架和 ELF 均不同。

## 上下文与反馈

完整 Active Schedule 始终保留。Ancestor path 的 public_levels() 仅向模型显示计算块及可用公共层级，如 L0、L1。可证实没有公共层级时显示 []；血缘缺失、无目标或信息不完整时显示 UNKNOWN。内部迭代器名不进入这一段。

蒸馏器选择与当前 parent_id 和 PARENT_SCOPE 都精确匹配的最近尝试。只有该尝试含有已知的重复二进制代表节点时，才注入以下事实；切换父节点后分别取各自的反馈。

```text
DUPLICATE_ARTIFACT: Current candidate produced the same binary as node <node_id>. No new machine code was generated.
```

## 验收

回归覆盖双父路径、相同 ELF 的不同状态、静态符号隔离、作用域反馈、同契约升级及跨契约拒绝。跨契约用例先以 4 线程和 CPU 4/6/8/10 取得有效结果，恢复检查点后，从同一父节点重新提出相同调度和 ELF，改用 1 线程和 CPU 4。即使存在该单线程契约的缓存回执，原测量、全局最佳和祖先奖励也必须保持原值。[全量离线测试记录](reports/m3-v1_1-pytest.txt)
