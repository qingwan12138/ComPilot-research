# Unroll origin v2：后续原生功能验收计划（本轮不执行）

状态：NOT_EXECUTED，等待单独云端授权。本计划不包含模型服务、LLM、性能筛选、参数搜索或 R3.2A。

## 固定范围

同一次 CPU 开机、同一冻结运行库、同一已审提交，使用全新外部目录。先完成来源/硬件/库指纹、flock 与原有安全预检；不改变阈值。

使用 `r3.vg_unroll_v2.clone_binding(frozen_binding)` 建立独立绑定对象，核验其 manifest；保留旧 `frozen_binding` 及历史目录不动。R3.2 B/C 必须使用这一相同对象工厂及指纹，不允许只给 C 开启补丁。旧 R3.1C 入口不会隐式激活本补丁。为新执行目录记录版本、旧/新 SHA-256、当前父状态完整身份与原生前序 map。

| 功能组 | 固定提案 | 需要的证据 |
|---|---|---|
| Seidel 非零下界 | 从同一原始父状态独立 Unroll(i,2)、Unroll(i,199) | 原生 legality、当前 map 下界、完整等价证明；逐候选编译 ELF、独立数值 VALID |
| Seidel full/tail | 从同一原始父状态独立 Unroll(i,16)、Unroll(i,64) | full/tail 原始 map；互斥及完整覆盖；full 使用归一化、tail 保持原坐标；ELF 与独立数值 VALID |
| 零下界对照 | GEMM ROOT 上预检确认零下界的合法轴，固定 Unroll factor=2 | 旧/新预期 map 逐字一致，原生认证、ELF、独立数值 VALID；若轴不满足前提则登记拒绝，不换目标 |
| 原生非法负例 | Seidel ROOT Parallelize(L0) | 原生 legality=false 仍拒绝，不进入编译；不以本补丁跳过合法性检查 |

上限：6 个固定认证提案、最多 5 个候选编译/数值验对，另计两个 ROOT/baseline 初始化成本。无额外采样或选择性补跑，不做优化性能排名；全部通过前不得声称补丁完成原生验收。基础设施、证据缺失或数值失败立即停止并保存现场。

## 输出

完整保存每条绑定/legality/coordinate/partition 回执、前后 schedule map、ELF SHA-256、原始数值回执、版本清单及逐项物理成本。全部原始日志包级与逐文件 SHA-256 回传，分别标记 CERTIFIED、原生非法、坐标拒绝、数值失败或 UNKNOWN。没有新的计时数据时性能结论必须 UNKNOWN。完成后等待人工核验，不自动启动 R3.2A。
