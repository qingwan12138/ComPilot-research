# R3.0A 本地底座机制与离线验证

R3.0A.1 校正：原 31 次命中实际为 29 次完全重复与 2 次部分重复批次，见 `r3-0a-1-local-revision.md`。下列测试计数属于 fed5140 原验收，最新计数见修订报告。

## 范围与设计

基于 `d77c013f4d8e69b1530ba4f210f6eb16a3cc57be`，仅新增 `r3/`、R3 测试、离线核验脚本与报告。执行分支 `phase2/stage1b-g-v1` 保持原提交，开发在 `research/r3-0a-foundations`。本次没有连接云机、请求模型、原生编译、验对或测速。没有新增实验臂、在线启动器、R3.1 语义信息、L、树搜索或代价模型。

实现通过回调适配器串接四项底座；测试回调均为 Mock，离线回归仅恢复封存 State 并运行纯 Python 生成/证明逻辑。这不是 R3.0B 原生验收，也不声称新候选合法或提速。

| 底座 | 实现与边界 |
|---|---|
| P v2 | 原始参数优先；内部整除因子、内部 2 的幂、混合边界逐级覆盖；同级按最大最小归一化 log 距离，数值升序破平局；每组最多 4，按剩余预算截断。自动域排除全 extent，原始参数不改写。完整静态边界复用冻结 `extents`，未知/不支持时返回原提案继续原认证路径。 |
| 幂等与认证过滤 | 用真实树路径及计算节点所有权，联合封存认证步骤证明共享并行作用域已执行；跨 receiver 生效，结构变换打断证据则保守放行。认证后另检并行重复或完整树/canonical 重复；不把任意同名 Tile/Reverse/Unroll 当幂等。 |
| ELF 复用 | 仅完整 program/input/validation/measurement/hardware/libraries/target/affinity/threads 契约一致且已有 VALID、CONFIRMED 结果才复用；编译仍计费，后续 V/E 为零并记录来源。不同编译器状态及后续空间身份均保留。 |
| 状态管理 | 父状态相对性能 >1.02 改善；[0.98,1.02] 噪声；[0.90,0.98) 轻度退化；<0.90 严重退化。最多一条探索分支、深度 2，未超过锚点 2% 则耗尽回退。严重退化默认不推进，保留 VALID/CONFIRMED 状态供显式短 ID 引用；显式引用共享同一深度和预算约束。无结构变化不推进；未确认测量不推进；数值/基础设施失败停下。 |
| Prompt | 复用冻结格式器，只净化复制件；短 ID 替换完整状态身份，移除 ELF/指纹字段并净化嵌套消息 JSON 与错误文本。完整原文和指纹保留内部记录，输出采用确定性 JSON 字节。保留原控制动作与失败反馈；不增加 R3.1 静态语义。 |

## 封存证据回归

详见 `r3-0a-offline-regression.json`：每项包含 run_id、events.jsonl 行号、完整父状态 ID、旧/新提案、作用域证明及扣费。对应 Markdown 给出完整 5 组对照。

| 验收项 | 观测结果 |
|---|---:|
| C 臂 P cohort 恢复与生成 | 5/5 |
| 自动生成的 factor==extent / 全维度 extent 角点 | 0 |
| B 臂可证明重复并行拦截 | 14 |
| C 臂完全重复并行拦截 | 15 |
| C 臂部分重复批次 | 2 |
| 上述过滤候选仍扣候选预算 | 31/31 |
| 同算子同种子 B/C 原始首轮 payload 净化后字节一致 | 6/6 对 |
| 原始文件逐项 SHA-256 校验 | 1,928/1,928，前后两遍 |
| 新候选原生合法性/性能 | UNKNOWN |

历史样例原始参数为 Unroll 2、Tile2D (10,10)、Tile3D (10,10,10)、Unroll 10、Unroll 4，均保留。新生成参数来自恢复状态的真实边界，未把上述参数写入 P v2。31 次是整批拒绝计数（29 次完全重复、2 次部分重复），不是 31 次纯 no-op，不等于全部 ELF 重复，也不推算节省墙钟或性能收益。

## 冻结检查的可复现运行方式

原 `check_r2_freeze.py` 白名单禁止所有 R3 新增跟踪文件。因此它在新增 R3 的 HEAD 上直接运行会因白名单失败；本次未修改该检查或 manifest，也不宣称其接受 R3 HEAD。`check_r3_isolation.py` 先验证当前分支相对 d77c013 仅允许 R3 新增文件，再在干净的 d77c013 本地检出调用原检查。原执行分支仍可以直接运行原检查。

```powershell
python -B m3m4-sandbox/scripts/check_r3_isolation.py --frozen-checkout <干净的-d77c013-检出>
python -B m3m4-sandbox/scripts/regress_r3_offline.py --archive <ComPilot-R22-Pilot-d77c013-20261204> --out m3m4-sandbox/reports/r3-0a-offline-regression --check
python -B -m pytest m3m4-sandbox/tests -q --tb=short -p no:cacheprovider --basetemp <新的临时目录>
```

测试环境：本地 Python 3.14；`PYTHONPATH=m3m4-sandbox`，`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`。最终计数见同名 JSON。原 R2 checker 输出 PASS，manifest SHA 为 `aa6a2750bb18ca51c3d719c8f1a8f4ece170426ba41d458a1a91a3d9d09b8d2d`。

R2.2 压缩包 SHA-256：`b160edae71c77948aa0985cb95fa07d025eca31d02781f776016ec7edbaef18f`。R2.3 JSON 以 `857dab23cc6f539e6c3fac566847a24a09a4fe85` 的 Git blob 只读取得，其摘要保存在离线回归 JSON。未改写任何冻结源码、manifest、测试或封存输入。

## Review 注意事项

本轮状态阈值为预先固定设计常量，并无原生效果证据。P v2 的混合边界仍在域内，若内部整除因子足够则会因低优先级未进入四候选槽；并未删除该域。ELF 相同不代表编译器状态相同；无法证明幂等或契约不完整时不复用。下一阶段是否原生重放须另行放行。
