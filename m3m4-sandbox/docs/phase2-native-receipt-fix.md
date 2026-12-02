# Stage 1D 原生回执序列化修复（2026-12-02）

基于 a4c3383。真实 c9i 运行在噪声采样前退出，原始证据保留于
`/root/compilot-stage1d-a4c3383-env3`。独立诊断目录为
`/root/compilot-stage1d-diagnostic-cert-20261202`，不计入验收通过证据。

原生绑定器对 gemm `comp00.Parallelize(L0)` 返回 CERTIFIED，合法性与坐标证明均通过。
适配层把含 tuple 节点 ID 的原生树直接交给 Engine；State 已通过 JSON 保存，节点 ID
变成 list。`before != current.tree` 因表示类型差异而误拒绝，报
`native receipt does not extend the selected state`。

仅在 BoundSchedules 原生适配边界将树、步骤、调用记录和结构按 JSON 规范化；保留原生
schedule 对象供真实编译使用。G1/G2/G3 校验条件、冻结绑定器、Prompt、搜索策略、预算、
噪声及数值门槛均未修改。失败记录不覆盖，修复后从新目录完整执行 `--stage all`。

回归使用此次真实回执归档，恢复原生 tuple ID 后先复现失败。修复后必须通过完整状态
推进、checkpoint 回放、真实 schedule 对象保留，以及被篡改前态、负合法性、未通过
坐标证明三类拒绝测试。首次针对性测试另发现旧测试假设回执共享可变对象，已更新为
断言内容一致且不共享所有权。
