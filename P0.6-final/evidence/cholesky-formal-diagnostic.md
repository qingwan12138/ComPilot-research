# Cholesky LARGE 正式轨迹为何没有候选进入执行

B 臂、种子 11 共提出 11 个可解析方案。一条全文重复，余下 10 条计入 T。**9 条在第一步被 V-G 拒绝绑定，1 条得到原生合法性检查的否定结果。** 三种失败原因如下。所有优化提案均未执行，E=0、V=0；最终确认使用未调度基线。[正式摘要](../formal/P06F-cholesky-LARGE-s11/summary.json) · [终验记录](../formal/P06F-cholesky-LARGE-s11/confirmation/result.json)

| 首个失败点 | 计入 T | 提案 | 已有证据支持的判断 |
|---|---:|---|---|
| Tile2D 跨兄弟分支，L1 迭代器身份不同 | 8 | p001、p002、p003、p004、p006、p008、p010、p011 | V-G 无法证明这些计算共享所选轴。每条仅有空调度合法回执。 |
| Interchange 的计算集合与 V-G 要求的外层子树集合不同 | 1 | p007 | V-G 在提交该动作之前拒绝。仅有空调度合法回执。 |
| Unroll 的原生合法性检查返回 false | 1 | p005 | 原生否定的是作用于四个计算的具体 `U(L0,4,…)` 前缀。 |

**八条 Tile2D 触发的是同一项检查。** `comp02` 是 `A_sub`。它的 L0（`i`）由 `A_sub`、`A_div`、`A_diag`、`A_out` 四个计算共享；TiraLib 的 Tile2D 默认从所选最外层迭代器取整个子树作为作用范围。所选 L1（`j`）只由 `A_sub` 和 `A_div` 共享，其原生节点为 `('A_sub',1)`。同深度的 `A_diag` 位于另一个兄弟循环（`k_0`），节点为 `('A_diag',1)`。两个循环在原始 AST 中都打印成 `c3`，分别位于第 2 和第 6 行；Tree 对后者消歧为 `c3_1`。因此 `ensure_scope` 比较节点标识时返回 `A_diag does not share the requested iterator on L1`。浅一层的 `A_out` 符合缺少末轴的特例，实际报错来自已有另一根 L1 的 `A_diag`。[冻结程序及初始树](../formal/P06F-cholesky-LARGE-s11/program.json) · [p001 原始 AST、节点和回执](../formal/P06F-cholesky-LARGE-s11/p001/planner.json) · [TiraLib Tile2D 作用范围](../../dependencies/TiraLib/tiralib/tiramisu/tiramisu_actions/tiling_2d.py) · [V-G 作用范围检查](../vg/binding.py)

这八条全文各异，首步都是 `comp02.Tile2D(L0,L1,…)`，共七种因子组合。p003 与 p010 的首步同为 `(4,4)`，后者另有并行后缀。四条带 `comp01.Parallelize(L0)` 后缀的提案（p001、p008、p010、p011）全部在首步停止，未检验后缀。另有 p009 与 p003 **整条**相同，去重后 T=0，未发起原生调用。因此模型共写出九次这一类 Tile 提案，独立计入预算八次。[p003](../formal/P06F-cholesky-LARGE-s11/p003/candidate.json) · [p009 去重](../formal/P06F-cholesky-LARGE-s11/p009/planner.json) · [p010](../formal/P06F-cholesky-LARGE-s11/p010/candidate.json) · [完整轨迹](../formal/P06F-cholesky-LARGE-s11/checkpoint.json)

p007 请求 `comp02.Interchange(L0,L1)`。冻结的 Interchange 构造器默认从所选**内层**节点取计算集合，此处为 `A_sub` 和 `A_div`。V-G 的作用范围契约要求该集合等于**外层**节点的四个成员，于是第一项集合检查就失败。九条绑定拒绝均发生在 `s.add_optimizations` 之前，不能从本轮判断这些变换原生是否合法。唯一的原生非法证据是 p005：空前缀返回 true，其后 `U(L0,4,comps=['A_sub','A_div','A_diag','A_out'])` 明确返回 false。回执未给出具体依赖边，不能据此否定该核的其他展开层级或因子。[p007 绑定记录](../formal/P06F-cholesky-LARGE-s11/p007/planner.json) · [TiraLib Interchange 构造器](../../dependencies/TiraLib/tiralib/tiramisu/tiramisu_actions/interchange.py) · [p005 原生回执](../formal/P06F-cholesky-LARGE-s11/p005/planner.json)

