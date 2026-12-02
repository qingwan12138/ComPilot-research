# 2026-12-02 c9i.4xlarge 硬件合同对齐

用户已明确批准继续使用实例 `i-bp1ehygoz2qfwwjbc5k1`，并授权在 `e01ea9555fa1c154aa428f630acd043d1b880642` 上仅调整硬件规格。实测与实例元数据记录保存在本地 `ComPilot-Stage1D-e01ea95-20261202-214226` 证据目录。

实施范围：Stage 1D 硬件校验、Stage 2A manifest 的预期硬件与相应测试。G1/G2/G3、Prompt、搜索/模型参数、30 runs 顺序、900 HTTP 总预算、flock 和噪声门槛不变。

| 字段 | 原合同 | 本次合同 |
|---|---|---|
| 在线 vCPU / 物理核 / SMT | 8 / 4 / 2 | 16 / 8 / 2 |
| 实例类型 / 标称内存 | c9i.2xlarge / 16 GiB | c9i.4xlarge / 32 GiB |
| CPU / 可见 L3 | Xeon 6982P-C / 504 MiB | 不变 |
| L1D / L1I / L2 / Cache Line | 实测留档 | 48 KiB / 64 KiB / 2 MiB / 64 B，逐 CPU 校验 |
| 计时核 / 主核 | [4,2,6,0] / 4 | 不变 |
| 控制核 | [1,3,5,7]，计时核的 SMT 同胞 | 不变 |

新增的其余四个物理核不加入计时核组。内存为实例标称规格，Linux MemTotal 的保留页差异只记录，不用精确 32 GiB 门槛误判。当前磁盘空闲值为现场状态，仍执行原有至少 20 GiB 空闲检查。

实施与验收顺序：先写 16-vCPU 正例、旧 8-vCPU/错误 SMT/缓存/绑核负例以及 manifest 顺序不变断言；确认旧代码失败后更新共享硬件合同；运行本地全量 pytest 并检查差异范围；提交后同步完全相同的提交，核对服务器 HEAD 与干净工作区，才执行一次 Stage 1D --stage all。每项 FAIL/UNKNOWN 即停止，不选择性重跑；Stage 2A 必须另获人工确认。

原 manifest payload SHA-256 为 `badbf7991787cb07bf57a27771e41a06298081b7d4804255e584f7b7c3d2bb01`。新版本 `stage2a-v2-c9i16` 显式记载原提交、原 manifest 摘要及 8→16 / 4→8 差异，原版本保留在 Git 历史；全部 runs 与预算逐项对比原版本。

本地最终全量 pytest：484 passed、4 skipped、190 subtests passed，102.66 秒，退出码 0。四个跳过项仍为已披露的原生 Linux/历史服务器依赖；新增硬件验收测试全部执行。已完成独立只读代码复核，未发现阻塞项。原始输出保存在上述证据目录的 `hardware16-full-pytest.txt`。

新 manifest payload SHA-256：`a212254251d8a072a9b243ac5e2b4850ea23f86a4401272e9f6b18f4324513de`。
