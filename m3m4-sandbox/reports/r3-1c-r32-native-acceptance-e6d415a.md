# R3.2 CPU-only 0-LLM 原生功能验收

**总裁决：FAIL，已熔断。新鲜噪声预检 4/4 PASS；首项 Seidel Unroll(i,2) 在坐标等价证明阶段被拒。未修代码、未放宽门限、未补跑。**

执行提交 `e6d415a4aa62fcfeb5514563a9559cbc0551259c`，新版真实工厂 `r3/runtime_v2.py::open_native_v2` / `r3.2-unroll-origin-v2`。
冻结配置 SHA-256 `c796bc64574771dedd93df5c1a260dcf6839f770842a0022b42944311b1c5455`；boot_id `09d163d8-f34f-4d2d-b155-891117a3b71c`。
CPU：121.41.219.195，Xeon 6982P-C、8 vCPU/4 核/SMT×2、L3 504 MiB；编排亲和性 1,3,5,7，计时保持冻结 profile。无卡 4090 容器仅传输环境与文件，0 模型服务启动、0 LLM/HTTP；未读取权重。本次一键恢复 21927 文件、8 项部署检查 PASS。

## 固定六提案

| 编号 | 固定提案 | 认证 | 候选 B/V/E | 结果 |
|---:|---|---|---|---|
| 1 | seidel-2d `comp00.Unroll(L1,2)` | CERTIFICATION_REJECTED | 0/0/0 | FAIL |
| 2 | seidel-2d `comp00.Unroll(L1,199)` | 未执行 | 0/0/0 | 首项失败后停止，非非法/失败结论 |
| 3 | seidel-2d `comp00.Unroll(L1,16)` | 未执行 | 0/0/0 | 首项失败后停止，非非法/失败结论 |
| 4 | seidel-2d `comp00.Unroll(L1,64)` | 未执行 | 0/0/0 | 首项失败后停止，非非法/失败结论 |
| 5 | gemm `comp01.Unroll(L2,2)` | 未执行 | 0/0/0 | 首项失败后停止，非非法/失败结论 |
| 6 | seidel-2d `comp00.Parallelize(L0)` | 未执行 | 0/0/0 | 首项失败后停止，非非法/失败结论 |

六提案未全部完成，不能生成 PASS 准入。实际只调用 1 次固定候选认证、0 次候选编译/验对/测速，建立 1 个固定 ROOT；2 个噪声辅助 ROOT 单独分账。原计划为满足两 ROOT 上限采用 1/2/3/4/6/5 物理顺序，未执行部分没有被替换、跳过后续跑或扩样。

## 首项拒绝的原始证据

- `seidel-2d/factory.json`、`seidel-2d/native/run/r32-certification-factory.json`：真实新版 factory 指纹、ROOT 空调度见证和证书 SHA-256 已落盘；不是仅写版本标签。
- `seidel-2d/case-1/result.json → transition.steps[0]`：`scope_status=SCOPE_COMPATIBLE`、动作 `comp00.Unroll(L1,2)`。
- `compiler_receipt.calls[1]`：`operation=legality`、`legality=true`、实际 schedule `U(L1,2,comps=['comp_A_out'])`。
- `compiler_receipt.steps[0].unroll_coordinate_origins.comp_A_out`：`lower=1`、`level=1`、来源 `certified_previous_schedule_map`。说明新下界修订已真实运行。
- 同一 step 的 `coordinate_proofs.comp_A_out.verified=false`，预期变化：

```text
{ [x0,x1,x2] -> [x0,floor((x1-(1))/2),(x1-(1) mod 2),x2] }
```

原生实际 map：

```text
{ comp_A_out[t4, t5, t6] -> [t = t4, t22, t24, j = t6] : (1 + t5 + t24) mod 2 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 and -2 + t5 <= 2t22 < t5 and 0 <= t24 <= 1 }
```

原始错误为 `native schedule coordinates disagree ...`，binder 返回 `rebind_required`，G3 返回 `CERTIFICATION_REJECTED`，原 ROOT 不变。**因此不能归因为原生 dependence legality=false，也不能声称坐标补丁已完成原生验收。** 当前证据只定位到等价见证失败；表达式解析/证明调用等更深原因待纯离线 Review，不在本次修改或额外探测。

没有该正例的候选 ELF、候选 VALID 或候选计时：认证未通过即停止。证据包保留 ROOT/噪声控制的 ELF、VALID 与原始计时，不能冒充候选通过证据。

## 新鲜安全预检

硬件、库指纹、Target、flock、磁盘与前后隔离检查 PASS；同开机。噪声严格保持 IQR <1.5%、block median 最大相对偏差 <2%。

| 门控 | 50点 IQR/median | 最大 block median 偏差 | 结果 |
|---|---:|---:|---|
| gemm/1T | 0.9088% | 0.2673% | PASS |
| gemm/4T | 1.0732% | 0.7722% | PASS |
| 3mm/1T | 0.8747% | 0.8176% | PASS |
| 3mm/4T | 1.0137% | 0.6020% | PASS |

## 成本分账

| 范围 | G3 binder | 原生物理认证/witness | prefix steps | 认证秒 | B/V/E 或采样 |
|---|---:|---:|---:|---:|---|
| 噪声 gemm（含辅助ROOT） | 1 | 12 | 1 | 2.533312 | observer B=1,V=2,150 samples；非paired E |
| 噪声 3mm（含辅助ROOT） | 3 | 80 | 6 | 4.643988 | observer B=1,V=2,150 samples；非paired E |
| 固定Seidel ROOT认证 | 0 | 3 | 0 | 2.457088 | 初始化见下文 |
| 固定提案1增量 | 1 | 7 | 1 | 0.556933 | 0/0/0 |

三个已初始化 ROOT（噪声 GEMM、噪声 3mm、固定 Seidel）的 `native/run/unscheduled/candidate.json` 原始回执各 B=1/V=1/E=1、3 个配对 block、VALID。这些初始化发生在 NativeMeter 安装之前，以上为**原始回执口径**，不伪称 observer 计数。Target 预检编译另存 environment-target / target-3mm，不占固定候选预算。总验收进程墙钟 52.261 秒（不含环境传输恢复）。

## 封存与停止

完整包：`r3-1c-r32-native-acceptance-e6d415a.tar.gz`，SHA-256 `17514fed8eb87dacee88e1b51f0fd6ae4e8997987b2f90d98ad979193724e158`。
本地文件：`C:/Users/2025111355/Downloads/r32-native-e6d415a-20261205/r32-native-e6d415a-20261205.tar.gz`。
包级 SHA-256 与 124/124 inventory 文件 SHA-256/字节数通过，附加部署日志由整包哈希保护；包内 native-acceptance.json 为 FAIL，字段兼容准入但不能通过正式入口。原始源代码工作区干净，前后 check_r3_isolation.py 与冻结 R2 检查 PASS。报告独立分支推送，research/r3-1-cse 保持 e6d415a 不动。
证据已回到本地，CPU 已空闲；已通知用户可关闭 CPU。没有自动重试、没有启动 R3.2A，等待最终 Review。
