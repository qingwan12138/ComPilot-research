# M3 v1.0 与 M4 沙盒离线复核

| 优先级 | 实现位置 | 专项测试 |
|---|---|---|
| P0 | m3_search/diff_step.py、state.py、controller.py、distiller.py，scripts/audit_bprime_single_step.py | test_macro_edge 4 项、test_bprime_audit 3 项 |
| P1 | m4_static/frontend_diag.py，m3_search/controller.py、distiller.py、state.py、selector.py | test_prefix_delivery 25 项、test_skeleton_budget 10 项 |
| P2 | m4_static/schema.py、binary_e1.py，m3_search/keys.py、cache.py，scripts/build_m4_correlation_table.py | test_m4_correlation 2 项，另有 binary 和 keys 回归测试 |

全沙盒 113 项通过。集成测试用离线回执贯通控制器、适配器、同作用域重复前缀记忆、下一轮上下文及跨作用域隔离。详见 [pytest](m3-v1-pytest.txt) 和 [版本契约](../M3-README.md)。

6 条封存及 8 条中断轨迹合计有 390 个历史优化轮次。56 个解析失败、5 个 STOP、2 个截断，余下 327 个可比较。其中单步 93（28.44%），多步 224（68.50%），无变化 10（3.06%）。差分入口接受 317/327（96.94%），占全部历史轮次 317/390（81.28%）。该口径仅检查是否存在可表达的调度编辑。见 [重放明细](bprime-single-step.json)。

[6 条封存轨迹的静态关联表](m4-p1-correlation.md) 保留 262 个提案与 6 个基线。5 个提案和 6 个基线关联到 A1，11 个提案有历史产物身份但缺少可关联的 A1 静态证据，246 个提案无产物。3mm-MEDIUM-s11/p017 的 XMM/YMM/ZMM 指令差为 +7/+45/0，栈帧增 80 B，栈访问指令增 39。搜索加速 3.0314×，最终 2.7058×，终验噪声标记为真。fdtd-2d-MEDIUM-s23/p038 搜索 0.8557×，缺少归属该提案的终验读数。

[冻结核查](v1-freeze-check.txt) 包含运行时配置、启动清单、6 份封存回执与回执中的 1477 个文件。前后 git status -sb 输出逐字节一致，保留原先 ahead 3 与未跟踪目录。全程离线，无模型调用、编译、真机测速或 M4-A3。
