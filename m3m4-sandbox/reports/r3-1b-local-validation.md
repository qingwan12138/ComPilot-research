# R3.1B 本地验证与交付记录

基于 `c2768a7`，分支 `research/r3-1-cse`。结论：**本地 PASS，等待 Review**。完整 G1–G9、八算子九组字段/精确词法 token 数、Compact 与 Detailed 示例见 [CSE 阶段报告](r3-1b-cse.md) 及同名 JSON。

- 全量 `pytest m3m4-sandbox/tests -q`：**1007 passed、5 skipped、190 subtests passed**（138.12 秒）。新增 **37** 个 CSE 用例全部通过；最后定向回归 **37 passed**。
- `validate_r3_1b_cse.py --archive <sealed tar.gz> --check`：8/8 生成成功，16 个精确 development 成员读取；规范对象、Compact、Detailed、原生节点证明、按状态绑定的探测证据与归档夹具一致。报告逐字节复算 PASS。
- `check_r3_isolation.py --frozen-checkout <clean d77c013>`：PASS；原始 R2 freeze checker PASS。
- `regress_r3_1a.py --archive <sealed tar.gz> --check`：PASS；Covariance 指定 8/8，FDTD 18 条和 Jacobi 12 条原拒绝边界保留。
- `regress_r3_offline.py --archive <R2.2 archive directory> --out m3m4-sandbox/reports/r3-0a-offline-regression --check`：PASS；29 条完全重复、2 条部分重复、5 cohorts、6/6 首轮请求一致，1,928/1,928 封存文件校验通过。

留出集边界：用户明确补充授权“仅允许原有冻结回归测试读取”。全量测试依此执行；CSE 实现、离线验证脚本、新增测试、八份真实 ROOT 夹具与报告未读取或使用留出算子数据。封存包整体哈希校验仅处理不透明字节；内容解析白名单是八开发算子的 ROOT/result 共 16 个成员。

## 重要口径

1. 所有 analysis_status 为 PARTIAL：未知 target、pieces/uncertainty、已证明依赖关系或搜索状态反馈均保留 UNKNOWN。8/8 PASS 是构建与证据边界验收，不宣称语义分析完整。
2. token 数采用明示的 Unicode 词法计数，并非 Qwen tokenizer：Compact 的 3mm=2198、Covariance=2023、FDTD-2D=1931、Cholesky=1564 超出 1500。为保持所有 owner/alias、非矩形条件与参数回退信息，没有静默截断。其余四个在 800–1500 内。
3. 原生合法性只引用该具体目标在同一认证状态上的封存 witness；没有 witness 的 CERTIFIED 标签不能升级为 PROVEN_FEASIBLE。G1.1、G2 与 Native Binder 独立登记。未探测目标逐一 NOT_PROBED。
4. Compact 与 Detailed 从同一 CSE 对象投影；详细访问表达式、逐目标回执与原语前提通过本地查询展开。开关在独立纯函数中实现，关闭后冻结请求序列化字节完全一致，开启仅附加 Compact CSE。
5. 仅新增 CSE/验证脚本/测试与报告；隔离检查器只增加本阶段白名单。R2、P v2、基础 Prompt、状态推进阈值、R3.1A evidence/filters/pipeline、历史归档均零修改。云连接、LLM、原生编译/测速均为 0。

## R3.1C 接入前必检（仅登记，未实现）

- 分别绑定 baseline（1T）与 candidate（并行或 1T）的线程和绑核执行身份。
- 多候选 cohort 的模型反馈须保留中间 UNCONFIRMED 噪声候选。
- 将真实 verifier 的 seed、输入模式与运行时锁定契约绑定。

R3.0B/C 包 SHA-256：`a347cd08063575cc4ef1d665617ab693b68ff591c3608856626e55977a761aaf`。
R2.2 包 SHA-256：`b160edae71c77948aa0985cb95fa07d025eca31d02781f776016ec7edbaef18f`。
P v2 blob：`75bb78d53bbd2ba4dce83e8a23d3a5e711e91628`。校验均保持一致。
