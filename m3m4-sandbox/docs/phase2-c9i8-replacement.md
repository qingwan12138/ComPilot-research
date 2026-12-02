# 2026-12-02 新 CPU 实例对齐

用户在旧机噪声失败后明确提供新实例并要求使用环境包恢复、尽快测噪声。
当前实例 `i-bp1bcmvhtl3o3o39rrao`，IP `8.136.215.49`，规格 `ecs.c9i.2xlarge`。
真实 SSH 核查为 Ubuntu 22.04.5 / Xeon 6982P-C / 8 vCPU / 4 物理核 / SMT×2；
名义 16 GiB，MemTotal 15,689,324 KiB。L1D 48 KiB、L1I 64 KiB、L2 2 MiB、
L3 504 MiB、Cache Line 64 B，系统盘恢复前约 35 GiB 可用。

从此前 16 vCPU / 8 物理核 / 32 GiB 配置改为当前实测拓扑，并记录上一份 manifest
摘要。测速核 `[4,2,6,0]`、主核 4、控制核 `[1,3,5,7]` 保持；原生认证、Prompt、
搜索策略、独立数值验对、噪声阈值（严格 <2% / <1.5%）及最终确认规格不变。
Stage 2A manifest 的 30 条运行次序、种子和 HTTP 预算不变；本次不启动 Stage 2A。

完整 CPU 环境从已封存包恢复：archive SHA-256
`03502a2bb1cd02a1307ca93144f9c5866868c30049a81ad61c9f8acaa34c5871`；
manifest 文件 SHA-256
`d39a752778a40a8e3c32fc605eb9be8e8982fb6c74dad433c61dee8063f27a08`。
旧机噪声 FAIL 记录保留，新机结果必须独立产生，不能沿用旧机通过项。
