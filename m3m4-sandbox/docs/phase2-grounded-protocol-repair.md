# 真实 Smoke 协议说明修复（2026-12-02）

用户在新机噪声和确定性原生闭环通过、A+G Smoke 未通过后明确要求修复并继续实验。
失败基线为 `8779362078af42287096674ac37cb807313fe05c`，现场在新 CPU
`/root/compilot-stage1d-8779362` 及 4090 的 `newcpu-8.136.215.49/native-evidence.tar.gz`。

实际 6 次 A+G gemm 回复中：4 次 INVALID_SUBMISSION、1 次 STALE_STATE、1 次输出
512 token 截断，原生调用与 B/V/E 均为零。示例为 `Parallelize(L0)`、
`Parallelize(comp00,i)`，不符合既定 `receiver.Op(@S<number>...)` 协议。

请求构造存在具体缺口：response 模板中的 state_version 是字符串占位符，G 的系统提示
只有抽象说明，未像 A+ 一样给出完整协议输入输出示例。修复保持既定接口并补充：

- response 模板直接携带当前短状态 ID 和整数版本；动作仍由模型提出。
- 完整操作签名，以及独立玩具计算 comp91 的 Parallelize、Tile2D、增量 Reverse、STOP
  JSON 示例；不提供实际工作负载的候选动作或性能建议。
- 明确复制当前角色、拒绝后不自增版本、不重复 active_prefix、不回显输入状态。
- 请求协议登记为 version=3 / grounded_prompt_revision=short-role-syntax-v2；同步封存
  Stage 2A manifest，30 条运行次序和全部预算保持。

这是明确记录的新 G Prompt 版本；不声称与旧 Prompt 完全相同。A+ 的冻结文本、静态
scope 和消息构造不变。G1/G2/G3、角色绑定、模型参数、HTTP 上限、输出保留 512 token、
噪声门槛和独立终验均不变；不自动修补模型错误输出，不注入预选动作，不新增研究模块。
旧失败不会覆盖。新版本须重新完整执行 Stage 1D，任一硬闸门失败仍停止；Stage 2A 仍需
用户人工核验后另行授权。

回归先复现了模板错误类型和缺失完整示例，修复后相关 155 项通过、1 项 Linux 专属跳过；
最终全量 `pytest tests -q`：513 passed、4 skipped、190 subtests passed，100.47 秒。
新机既有噪声通过结果不自动拼接为新版本整体通过。
