# R3.2 Preparation — Commit 2 versioned Unroll origin

新增版本 `r3.2-unroll-origin-v2`，位于 `r3/vg_unroll_v2/`；旧 P0.6-final/vg、R1/R2/R3.0C/R3.1C 快照均不修改。新文件及旧源 SHA-256 见同目录 manifest.json。

生产差异限定于 `coordinates.coordinate_change / unroll_origin`、`binding.certified`、`split_proof.certify`。Unroll 通过冻结 extrema 见证读取已认证前序 schedule map 的当前轴整数下界；未知、无界、无有效前序 map 时拒绝。仅对 Unroll 使用 floor((i-l)/f)、(i-l) mod f；未影响的轴及 full/tail 中 tail 分支保持原映射。原生 legality、AST、所有权、严格等价、分区覆盖/互斥证明继续执行。没有按算子名分支或试探偏移。

工厂创建独立模块对象，不改写已加载旧绑定模块，也不自动启用任何实验。B/C 后续共用同一个版本工厂和 manifest。离线测试不能替代未来 native Runner 接入核验。

## 本地验证

34 项专项测试通过：零/正/负下界、四个 factor、未知原点、精确前序 map/轴绑定、其他原语 AST 不变、普通坐标见证拒绝、full/tail 分区拒绝、tail 恒等变换、错误偏移/绑定拒绝、旧 legality=false 不能颁发认证状态，以及工厂 globals 隔离与 manifest 篡改拒绝。

全量本地测试 1108 passed、5 skipped、190 subtests passed；末尾新增的两项工厂/指纹测试另随 34 项专项复跑通过，不把它们冒充已纳入先前全量计数。`check_r3_isolation.py` 及原 d77c013 checker PASS。独立只读代码复核未发现 P0/P1；冻结模块、P v2、状态阈值与基础 Prompt 的 Git diff 为零。

| 封存 Seidel 候选 | 原事件行 | 原状态 | 本地数据检查 |
|---|---:|---|---|
| c3 Unroll(i,2) | 30 | legality=true / rebind_required | i=1..398 归一化坐标满足原生整数约束，唯一 quotient/residue |
| c4 Unroll(i,199) | 35 | legality=true / rebind_required | 同上，原点取已认证 ROOT map 的 1 |
| c5 Unroll(i,16) | 40 | legality=true / rebind_required | full 1..384；tail 385..398；互斥且合并覆盖 1..398 |
| c6 Unroll(i,64) | 45 | legality=true / rebind_required | 同上；tail 坐标不做拆分 |

夹具源为 `r31c-last2-retry1-s102-evidence.tar.gz`（6228aee853c26540ad7724370d29bb36bb1a56073085a3617e807acd6fd87ddb）中的 seidel-2d/events.jsonl；保留 ROOT 原始认证 map 和四条回执。检查是受限于这些有界封存关系语法的逐点整数坐标检查，并配合 Mock 测试强制证明调用与拒绝路径。**未运行新的 ISL 原生见证、编译或数值验对，不把本地 PASS 标为新的 CERTIFIED。**

后续极小无 LLM 原生功能验收详见 `r3-1c-r32-unroll-native-plan.md`；本轮不执行。
