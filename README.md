# ComPilot 研究 · P0

feasibility-v1.1 已停在 **Gate A**，等待人工审阅。4 个 MEDIUM 程序各完成 2 个独立 T30 run，合计 240 个不同调度，41 个通过独立数值验证并完成测速。

| 审阅内容 | 文件 |
|---|---|
| Gate A 结论、限制与成本 | [审阅摘要](Gate_A_审阅摘要.md)、[资源计划](resource_plan.md)、[失败记录](missing_evidence.md) |
| 编译与硬件体检 | [编译链](compiler_flags_report.md)、[工作集](working_set_report.csv)、[perf](perf_capability_report.md) |
| 实验方法与实现 | [协议与设计](docs/)、[基线映射](BASELINE_MAPPING.md)、[配置](configs/)、[P0 脚本](observed/) |
| 原始证据 | [逐 run 记录](runs/)、[物理体检与复测](analyses/P0/)、[完整证据包](evidence/ComPilot-P0-evidence.tar.gz) |

完整证据包的 SHA-256 为 `0bf66e3ac1762a12bdf6116dabda6e1cbdc87073641b62a9312f3378e024f600`。在 Linux 仓库根目录运行 `sha256sum -c manifest.sha256` 可逐项校验 Gate A 证据文件。
