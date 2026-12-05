# R3.3B B0 本地接线验收

基线为 ec12d5b。B0 在本地阻断网络套接字和外部进程的环境下执行 56 项测试。在线阶段的 HTTP 与 NativeBackend 依赖由本地替身提供。三臂最终请求由 hash-pinned Qwen2.5-Coder-7B-Instruct tokenizer 实际计数。未开云机，未执行真实模型请求、原生候选探针、编译、测速或 12 轮正式实验。

| 项目 | 结果 | 验收证据 |
|---|---|---|
| B0.1 冻结执行链 | PASS | 调度器使用 open_native_v2 与 NativeBackend。三臂使用原 Session.run、Foundations、Grounding、P v2、Native Certification、Verify、Measure 和 Finalizer。测试覆盖有文件证据的 mock 原生回执及状态推进。 |
| B0.2 语义同源 | PASS | 三臂使用 Session.request 生成同源 CSE 与历史。同组先核对 RootAccess、认证 ROOT 和程序快照指纹，随后复用首臂的已绑定 RootAccess 对象。 |
| B0.3 菜单与 ticket | PASS | 当前认证状态推进后重建菜单。原始模型文本走独立的严格选择解析。过期、重复 ticket 及不符合协议的回复均拒绝。 |
| B0.4 P v2 谱系 | PASS | action_id 进入原 APPLY_DELTA。候选保留、完成及 B/V/E 阶段记录携带 menu_id/action_id。测试覆盖多子候选和实际计费路径。 |
| B0.5 正常终止 | PASS | MODEL_STOP、MENU_EMPTY 和窗口耗尽保留 incumbent 并走冻结 Finalizer。空菜单与超限均产生零 HTTP。 |
| B0.6 无效回复 | PASS | 无效 ID、重复 JSON 键、额外 DSL、代码围栏和截断回复计一个 HTTP、零候选。下一轮重新发 ticket。 |
| B0.7 窗口 | PASS | 8192 窗口预留 512 输出。真实 tokenizer 逐臂核对最终发送文本，另以边界夹具验证 7680 放行、7681 拒绝。 |
| B0.8 机制与成本 | PASS | 每轮记录菜单摘要去重、选择、历史过滤、事件分布、完整输入 token、候选与 B/V/E 变化及用时。每 run 同时记录累计统计、Finalizer 实证加速比和总用时。 |
| B0.9 12 轮矩阵 | PASS | 四组各三臂，全部使用 15 HTTP / 30 candidates。离线 check 及完整 12 轮 mock 路径通过，也核对了两个运行预算边界。 |
| B0.10 共同分母与熔断 | PASS | 每轮 POST 前及 Finalizer 后读取真实路径的 ELF 字节验证 SHA-256，匹配同组预检和 boot_id。mock 验证了篡改 ELF、RootAccess 漂移、boot 变化和错误 Finalizer 分母的熔断。|

重复动作率的分母为具备原 Grounding/P v2 规范化提案的已尝试候选。一条批量提案作为一个有序动作组，以完整父状态与规范动作序列判定重复。格式非法且未进入候选阶段的请求另外归入协议失败计数。

## 冻结调度

| 组 | 中号算子 | Seed | 执行顺序 |
|---:|---|---:|---|
| 1 | GEMM | 601 | C → C-Compact → Menu |
| 2 | Jacobi-2D | 601 | C-Compact → Menu → C |
| 3 | GEMM | 701 | Menu → C → C-Compact |
| 4 | Jacobi-2D | 701 | C → Menu → C-Compact |

全批次最多 180 HTTP / 360 candidates。冻结模型为 Qwen/Qwen2.5-Coder-7B-Instruct，revision c03e6d358207e414f1eca0bb1891e29f1db0e242，temperature=1.0，top_p=1.0，max_tokens=512。矩阵 SHA-256 为 b9926b093a6e139b6e1329eb12088a4e54d64331313b4b0703aea82039a6bb54。

## 复核与后续入口

- 本地入口为 [run_r3_3b.py](../scripts/run_r3_3b.py)。默认行为与 --check 都只输出冻结计划。
- 测试来自 [在线桥接](../tests/test_r33b_online.py)、[12 轮调度与预检](../tests/test_r33b_batch.py) 及五个 R3.3A 专项测试文件。24 项为 R3.3A 回归，32 项为 B0；合计 56 项全部通过。原版 check_r3_isolation.py 在 d3aa777 隔离检出上通过，并调用原 R2 冻结检查。以 ec12d5b 为基准的分支差异亦核对了冻结目录、菜单生成规则及协议。
- CPU 与 4090 上线后，在 provisioned Linux CPU 及固定控核配置执行 --preflight。预检只使用已有环境验证和冻结 Unoptimized / ROOT 初始化，不生成优化候选或调用模型。随后以同一 commit、boot_id、GPU 权重回执和 nonce 执行 --execute，并指向预检生成的 r33b-preflight.json。两阶段使用独立的外部输出目录。
- 维持冻结 Finalizer 的失败规则。数值无效、环境或证据异常，以及 Finalizer 未通过均保留现场并终止批次；没有启用续跑或改写终验分类的逻辑。
