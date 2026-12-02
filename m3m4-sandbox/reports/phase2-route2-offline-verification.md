# 路线 2 与 Stage 1D 运行器离线验收

**PASS_OFFLINE_IMPLEMENTATION**。本轮复用封存编译器回执并执行模拟端到端测试。Linux 原生编译、独立数值验对、配对计时与真实模型服务的联合运行仍待 Stage 1D 验收。

## 作用域和事务

新版请求按当前认证树的真实 owners 分组，每个计算块的每个存活循环角色只出现一次。组内给出 receiver、版本化角色 ID、物化及调度层号与真实边界。发布视图的体积取决于角色及作用域成员数量，省去了两两枚举动作的开销。G2 按请求解析指定动作，复用冻结 V-G 检查。结果不确定时进入原生认证。G3 只在批次全部通过时提交。

| 项目 | 实测 |
|---|---|
| gemm 共享迭代器或 ownership 冲突 | A 为 46，D 为 47，E 为 31。124 条全部返回 `SCOPE_CONFLICT`，误标 `SCOPE_COMPATIBLE` 为 0 |
| 六条成功轨迹 | 全部 22 步可用增量角色 DSL 回放。21 步直接匹配，`comp01.Fuse(comp00,L0)` 经 `UNKNOWN` 路径匹配封存原生认证 |
| 状态与事务 | 跨版本角色、伪造状态、共享轴并行和批内中途失败均触发拒绝。三阶段互不相交的 Parallelize 批次可提交 |
| 三臂端到端 | A+、A+G、D+G 各五步，分别从 checkpoint 恢复四次，核对 POST、Token、绑定及物理操作账本 |
| 证据与恢复 | 窗口不足时落盘且 POST 为零。复用和恢复核验验对回执、测量摘要和原始计时文件。磁盘保护触发时保留未完成的物理操作证据 |

详见[逐步回放证据](phase2-route2-replay.json)和[离线测试输出](phase2-route2-focused.txt)。

## 模型输入与运行入口

三臂共享同一硬件说明、领域信息与实际程序表示。A+ 使用完整 schedule 和受限词法恢复。A+G 与 D+G 使用严格 JSON、当前认证状态和版本化角色。D+G 的模型控制限于 APPLY_DELTA 与 STOP。已确认结果显示基线和候选的毫秒中位数与配对加速比。受噪声影响的读数带 UNCONFIRMED 标记，不更新 incumbent。模型侧的失败原因最多 240 字符，完整回执留在运行目录。

五个归档状态产生 15 个完整输入。最大为 3,865 Token，预留 512 个输出后合计 4,377。计数器使用本地 Qwen 词表和分词规则复算，与 1,350 条历史 HTTP 计费记录逐条相符。旧版数字为基于 `c5e7d10` 重建的同程序完整消息。新版本通过实际窗口预检入口生成消息。深分块截面的反馈与 incumbent 使用报告中列明的归档依据。有关分词文件哈希、全部数字和实际 18 行输入，见 [Token 对照](phase2-route2-tokens.md)和[消息指纹](phase2-route2-tokens.json)。

统一 Linux 入口为 `scripts/run_phase2_stage1d.py`。参数包括 `--arm`、`--kernel`、`--size`、`--seed`、`--budget-limit`、`--out`、`--tokenizer` 和 `--resume`。原生入口要求已配置的编译器、独立验证器和标准计时输入，在控制核组 `1,3,5,7` 启动。计时由共享锁串行化，配置使用主核 4 与四核组 4,2,6,0。HTTP 客户端使用本地冻结 tokenizer，在 POST 前检查输入加保留输出。服务脚本 `scripts/serve_phase2.sh` 支持 `MAX_MODEL_LEN`，默认 8192；客户端会核对服务公布的窗口。整个离线验收真实模型请求、原生构建、验对与计时均为零。

## 测试与冻结证据

| Windows 本地测试 | 结果 |
|---|---|
| Stage 1A/B/C、路线 2 和新运行器 | 149 passed，1 skipped，185 subtests passed |
| 完整沙盒套件 | 327 passed，22 failed，1 skipped，185 subtests passed |
| 对照基线 | 22 个失败用例的文件与参数化测试名称逐一匹配 `c5e7d10` 全量记录。涉及 Linux 原生可执行文件、绝对归档路径和 ELF 夹具。跳过项为 Linux flock 互斥测试 |

详见[完整 pytest 输出](phase2-route2-pytest.txt)和[基线测试记录](phase2-stage1bc-pytest.txt)。

Phase 1 tar SHA-256 为 `63dcebde0f034ca0591b6a331e247724c0904f93221a6dc3b62c61701d0b6516`，内部 45/45 条 run 包均重新匹配 manifest。读取两端已封存的终态回执，各为 6 份、1,477/1,477 匹配。本次复核仅使用本地文件。冻结 B″ 文本 SHA-256 为 `5af4c63d1ea61f9be9e3616a3ff82be3f80affb21b3eee54a5dfba59275f9ca1`。
