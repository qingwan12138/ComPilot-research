# 被拒动作反馈修复（2026-12-02）

`0d6c0d6` 在新 CPU 上完整执行 Stage 1D，噪声及确定性原生闭环通过。
A+ gemm 有真实认证与 B/V/E；A+G gemm 六次请求出现四次 STALE_ROLE 和两次
REVERT_INCUMBENT，没有原生认证或 B/V/E，因此按硬闸门停止。未执行后四条 Smoke，
未启动 Stage 2A。完整现场保留于 `/root/compilot-stage1d-0d6c0d6`，并归档到 4090。

诊断发现每轮请求独立构造，G1/G2 拒绝时 steps 为空，下一轮 last_outcome 没有上一轮
被拒动作原文。此次仅补充有界 rejected_deltas，并细化不存在角色和接收者不匹配的
错误信息。不存在角色的诊断列出当前相同接收者已有的精确角色 ID，便于复制后缀；
这些 ID 已存在于原状态输入。原始历史完整保留，不代替模型修正动作，不改变任何
接受条件、状态隔离、G1/G2/G3、搜索/STOP 控制、采样参数、预算、噪声或终验阈值。

系统提示保持 `short-role-syntax-v3-scope`，新增反馈版本 `rejected-delta-v1`，
请求协议 version=5，manifest version=stage2a-v6-g-feedback。这是明确登记的新反馈
版本，须重新完整验收；不能拼接此前通过项为本次通过。

两项回归先失败复现遗漏，修复后相关测试为 166 passed、1 skipped，23.55 秒。
测试覆盖被拒原动作进入下一轮、历史不变、精确角色诊断、状态/控制器/原生验收与
manifest 协议登记。前一版本的全量测试结果不冒充本版本全量结果。
