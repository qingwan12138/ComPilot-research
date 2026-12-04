# R3.1A 底座修订设计与本地验证

基于 `77528c8`，分支 `research/r3-1-cse`。仅本地离线开发；未连接云机、未调用模型、未运行原生编译/测速。未实现 R3.1B 的 CSE 摘要或 R3.1C 在线 Runner。

## 实现与信任边界

1. `r3/grounding.py` 是版本化原生节点解析适配层。只在同 receiver 的裸坐标有多个别名时，证明 native_node_id、完整 owner 集合与全部祖先节点路径一致，再选择确定性代表。每个原别名和证明路径保留；显式旧角色不重绑，无法证明唯一性仍拒绝。规范化后仍调用冻结 G2/结构/批次校验，原树、G2 与 P v2 均未修改。没有算子名称分支。
2. `r3/evidence.py` 定义 RuntimeContract 与 MeasurementIdentity。运行时所有者须在处理提案之前锁定当前实验目录内 manifest 的 SHA-256；普通调用方字典不再构成缓存身份。9 个运行时维度加实际 Artifact 构成十维身份：Program/Input/Artifact/Validation/Measurement/Hardware/Libraries/Target/Affinity/Threads。实际 ELF 文件哈希与冻结 MeasurementCacheKey.artifact 一致，typed key 中的源、形状、验证/测量方法、flags/target、绑核、线程与锁定 manifest 逐项核对。验证器、参考文件、动态库快照也核验文件 SHA。
3. 原始 validation JSON、measurement JSON 和配对 times.jsonl 均强制存在且位于当前实验目录（resolve 后检查，拒绝越界与符号链接逃逸），哈希一致。检查 VALID 的真实数值检查项、measurement_key、原始 ELF、CONFIRMED、speedup、配对样本、baseline/candidate 身份、affinity/threads；缺失或不一致立即停止并保存已发生成本。UNCONFIRMED 不缓存、不推进 incumbent。缓存读取时重新验证源回执与当前文件，缓存失效不免费返还候选预算；不同编译器状态身份不合并。
4. CertifiedFilter 根据已登记父状态和完整新 steps 的前后树连续性逐成员记录作用域；部分重复返回事实，不删改动作、不丢弃整个结构变化候选。只有全部新动作均证实幂等且完整结果树相同，或完整 tree+canonical 状态身份已存在，才判整候选重复。缺失链证据返回 UNKNOWN，继续正常认证后路径。

信任边界：本阶段提供被动的证据校验与身份绑定接口，不提供在线运行时采集器。manifest 必须由可信运行时所有者以带外固定哈希提供，不能从 LLM 回复或 evaluate 回调中重新取得信任根。哈希校验不是对任意宿主机声明的远程证明；本轮全部证据接口测试使用真实临时文件与 Mock 原生回调，不声称完成新原生验收。后续 R3.1C 必须从真实运行时采集并锁定这些字段，不能用占位字典替代。

## 回归结果

- 全量 `pytest m3m4-sandbox/tests -q`：947 passed、5 skipped、190 subtests passed（152.00 s）。
- 相比基线 889 passed / 4 skipped，增加 59 个执行用例：58 passed，1 个 Windows 符号链接权限用例 skipped。新增独立测试文件含 57 个用例，旧 R3 十维契约参数化扩展增加 2 个。
- Covariance 指定 8 例全部从原拒绝变为解析通过，且封存原生回执为 CERTIFIED。全部有界探测解析通过由 26/49 到 38/49；额外 4 条也只报告解析结果，不据此宣称原生合法或性能提升。
- FDTD-2D 原 18 条拒绝全部保留；Jacobi-2D 原 12 条拒绝全部保留。8 个开发算子的逐动作证据见 `r3-1a-offline-regression.json/md`。4 个留出算子未读取、未用于开发或调参。
- 冻结 R2/P v2 未修改；P v2 blob `75bb78d53bbd2ba4dce83e8a23d3a5e711e91628`。
- R3.0B/C 完整包 SHA-256 `a347cd08063575cc4ef1d665617ab693b68ff591c3608856626e55977a761aaf`；R2.2 完整包 SHA-256 `b160edae71c77948aa0985cb95fa07d025eca31d02781f776016ec7edbaef18f`。读前读后保持一致。

## 复算命令

```text
python -B m3m4-sandbox/scripts/regress_r3_1a.py --archive <r3-retry1-complete-77528c8.tar.gz> --check
python -B m3m4-sandbox/scripts/check_r3_isolation.py --frozen-checkout <clean-d77c013-checkout>
python -B -m pytest m3m4-sandbox/tests -q
```

旧 R3 测试仅将标签型 Mock 更新为文件型 Mock；冻结 R2 测试、manifest、Prompt、P v2 采样策略和原始归档均未改动。等待 Review，再决定 R3.1B。
