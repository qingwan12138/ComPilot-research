# R3.2 Preparation — Commit 1 local validation

基线 f29cca0；仅修正模型可见反馈身份、历史投影与窗口管理，未改状态推进阈值、P v2 或任何冻结资产。

## 结果

- 全量本地 `pytest m3m4-sandbox/tests`：1076 passed、5 skipped、190 subtests passed。
- 新增 11 项专项测试：重复候选精确测量关联/缺测量 UNKNOWN、真实父状态、B/C 反馈一致、15 轮 30 候选（5 个四候选 cohort + 10 个单候选）、真实 Qwen 7168/7169/7680/7681 边界、超窗零 POST 并进入 Finalizer。父状态归属修正后专项复跑 11 passed。
- `check_r3_isolation.py` PASS；原 d77c013 checker PASS；P v2、状态阈值、Prompt 模板无改动。
- 3 个 seed102 在线归档只读历史投影重放：30 条请求 / 36 候选，读取前后包哈希一致。详见 `r3-1c-r32-context-replay.json`。

## 实现边界

同一候选测量登记供 B/C 共用；duplicate_of 使用原状态精确查找，不拿其他候选速度补缺。active/incumbent/latest_candidate 分别给出测量状态和噪声标记；没有已登记测量时明确 UNKNOWN（ROOT 的基准分数不冒充独立候选终验）。成功与真实拒绝分列。原始程序角色注明 S0 来源，历史动作注明父状态；当前可用角色仍仅取当前 SCOPE_GROUPS。

完整内部 history/log/state registry 不裁剪。发送视图保留当前核心、最近两个完整候选结果 cohort，以及按完整父身份和规范化动作分组的全局账本。重复次数、候选编号、测量关联与拒绝类别保留；没有免费重试或新增过滤策略。

真实 tokenizer 为本地 hash-pinned Qwen2.5-Coder-7B-Instruct / c03e6d358207e414f1eca0bb1891e29f1db0e242，local_files_only；未下载或加载权重。实际发送前重新计数：≤7168 正常；超出后仅压缩 JSON 空白与 CSE 中完全相同的基础反馈/历史字段，使用明确 same_as 引用，固定语义核心不截断。仍 >7680 则 CONTEXT_BUDGET_EXHAUSTED，HTTP 不预扣、不发送，incumbent 进入 Finalizer。

历史投影重放的 B 最大 6955 tokens；C 从最大 12765 压至最大 7793，仍有 1 条超过硬门限。该条如在线出现将停止，**没有声称任意 30 候选轨迹都能容纳**。重放只验证旧 wire 的历史投影和窗口行为，不是假装重新认证状态或重跑模型。Mock 长轨迹与真实封存重放分别报告。

本轮 HTTP=0、云连接=0、原生编译/测速=0。R3.2A 尚未启动；Commit 3 的 24-run 算子/种子/预算/顺序仍待完整规格。
