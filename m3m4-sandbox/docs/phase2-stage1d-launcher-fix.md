# Stage 1D 独立快照启动顺序修复

2026-12-02，用户在首轮原生验收停止后明确授权修复并重新执行完整验收。

首轮提交 `ddc23c38a0361536f1dea7031ca693a91bd1d2c9` 在北京时间 22:14:50–22:14:58 执行一次 `--stage all`，因 `another frozen planner protocol origin is already loaded` 返回 1。环境和 flock 两项 FAIL，其余 UNKNOWN；噪声、模型 POST 与 Smoke 尚未开始。原输出保留，不覆盖、不并入新轮。

根因：验收 launcher 在选定 snapshot 后直接导入 `phase2_g`，包初始化经 transition → lexical 提前加载代码副本内的顶层 protocol；之后原生 bootstrap 才要求独立 snapshot 路径，因此拒绝。单 run launcher 已有正确的预加载顺序，验收 launcher 漏了这一步。

修复仅在验收 launcher 导入任何 Phase 2 包前，核对协议的冻结 SHA-256 并加载所选 snapshot 的 protocol。保留哈希异常和既有不同来源模块的拒绝行为；不修改 G1/G2/G3、Prompt、搜索、B/V/E、噪声门槛或预算。

回归测试使用独立子进程、真实包导入链、独立 snapshot 副本，只替换最终执行入口以避免原生/HTTP 副作用。旧代码重现了完全相同的 origin 错误；修复后 3 个回归场景（合法独立路径、文件篡改、已加载另一来源）通过。相关 launcher、acceptance、adapters、runner 专项合计 **94 passed、1 skipped**，9.36 秒，退出码 0；跳过项为 Windows 上的真实 Linux flock。

部署后使用新提交、新 nonce 和全新输出目录完整执行 `--stage all`；不能复用首轮 FAIL 门控或选择性跳过阶段。Stage 2A 仍需用户人工确认。
