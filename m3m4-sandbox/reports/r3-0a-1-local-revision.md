# R3.0A.1 本地修订验收

基于 `fed5140`，分支 `research/r3-0a-foundations`。仅修订 R3 过滤、状态反馈、回执接线及其本地测试/报告。无云连接、LLM 请求、原生编译/测速、R3.1 分析或在线 Runner。

## 五项修订

1. **批次分类**：逐成员保留动作、索引与编译器树/所有权证据。全部成员可证明重复为 `IDEMPOTENT_SCOPE`，部分可证明重复为 `PARTIAL_IDEMPOTENT`，没有可证明重复为 `UNKNOWN`。前两类均整批拒绝、扣一次候选预算，不删改、不部分执行；后一类继续原认证路径。`idempotence_feedback` 明确返回 proven/unproven 成员，UNKNOWN 不等于已证明新颖。
2. **模型可见状态管理**：`state_management` 包含 active/incumbent 短 ID、exploration 的 anchor/remaining_depth，以及 VALID+CONFIRMED retained_states 的短 ID、speedup、classification。无探索分支时 exploration 为 null。包括严重退化和 below_parent 状态，保留显式探索权；所有内容经原 R3 净化出口，完整 SHA/ELF 只留内部审计。未增加程序静态语义字段。
3. **incumbent 单独门槛**：必须 VALID、CONFIRMED、有效结构变化、非 ELF 复用且严格 `speedup > 1.02 * incumbent_speedup`；与是否相对父状态值得推进分开判定。2.000→2.001 与等于 2.04 均不更新 2.000 的 incumbent。原探索阈值 ±2%、严重退化比例 0.90 和最大深度 2 不变。
4. **适配器防错与成本保留**：带 State 的认证回执必须明确 CERTIFIED，State 完整身份可还原且父状态相符，才能进入编译。ELF SHA 与完整契约先检查，再执行评估；最终回执必须带 VALID、CONFIRMED/UNCONFIRMED 与匹配的 `evaluation_contract`。仅 CONFIRMED 的有限正 speedup 可推进或缓存。完整契约覆盖 program/input/validation/measurement/hardware/libraries/target/affinity/threads，逐字段一致才可 ELF 复用。
5. **P v2 保持原样**：`parameters.py` 的 Git blob 与 fed5140 均为 `75bb78d53bbd2ba4dce83e8a23d3a5e711e91628`。没有修改候选域、优先级或四槽上限。

回调现在保存独立 `callback_receipts`。通过可选 `record_receipt` 在编译/验证/测速阶段登记已发生工作，或在异常上携带 `r3_receipt`（兼容 `r2_receipt`），均可保留认证、ELF、验证回执与 B/V/E/physical_cost。计数约定为**单回调阶段内累计**；各阶段求和，检查点不重复加账。未提供任何部分回执的异常仍立即停下，明确标记 `unknown_cost_phases`，不捏造不可观测成本或把这些记录当完整结果。

## 31 条历史命中重新分类

| 臂 | 完全重复，纯 no-op | 部分重复批次 | 合计扣费拒绝 | UNKNOWN，正常放行认证 |
|---|---:|---:|---:|---:|
| B | 14 | 0 | 14 | 27 |
| C | 15 | 2 | 17 | 35 |
| 合计 | **29** | **2** | **31** | **62** |

分母是封存日志中实际 `CANDIDATE_STARTED` 的 93 次候选，不混入只有外层拒绝、未产生该事件的请求。完整证据见 `r3-0a-offline-regression.json` 的 `filtered_proposals` 与 `filter_classification_by_arm`。

| run_id / 候选 | 已证明重复成员（零起始索引） | 尚未证明重复成员 | 原始定位 |
|---|---|---|---|
| 09-3mm-MEDIUM-s89-C / 4 | 2：`comp05.Parallelize(@S3.comp05.m_1)` | 0：comp01；1：comp02 | runs/09-3mm-MEDIUM-s89-C/events.jsonl:26 |
| 09-3mm-MEDIUM-s89-C / 5 | 0：`comp01.Parallelize(@S4.comp01.i)` | 1：comp05 | runs/09-3mm-MEDIUM-s89-C/events.jsonl:32 |

两条都完整退回模型，未执行任何成员，未把其余成员当作“自动修复”的新提案。模型若重提须再次计费。

## 离线复算与冻结核验

- 5 个 P cohort 生成对照不变，新增参数原生合法性/性能依然 UNKNOWN。
- 将新 ROOT 状态管理区块插入历史真实 payload 中原请求的序列化位置，再净化：6/6 对同算子/种子 B/C payload 逐字节一致。原净化与新区块后哈希均在 JSON。
- `regress_r3_offline.py --check`：更新报告后逐字节复算 PASS；原始归档 1,928/1,928 文件前后两遍校验一致。
- `check_r3_isolation.py`：PASS。原 R2 checker 在干净 d77c013 检出 PASS，当前 R3 分支相对该基线仅有允许新增文件。没有改动原 checker/manifest 或声称原新增文件白名单直接接受 R3 HEAD。
- 新增 41 项修订测试；原 43 项 R3 测试按新三态返回和回执契约更新 Mock，合计 84 项 R3 测试 PASS。全量 pytest 最终结果见同名 JSON；4 项历史 skip 保持原样。

首轮全量测试记录为 847 passed / 1 failed / 4 skipped：旧 Stage 1D Mock 的 `os.replace(run-summary.tmp, run-summary.md)` 出现 Windows `WinError 5`。未改冻结代码、未屏蔽测试；新临时目录下该测试文件 13/13 PASS，随后完整套件 848 passed / 4 skipped / 190 subtests passed。具体占用进程未归因，不能把首次失败隐去或声称修复了 Windows 文件占用机制。

归档 SHA-256：`b160edae71c77948aa0985cb95fa07d025eca31d02781f776016ec7edbaef18f`。

```text
python -B m3m4-sandbox/scripts/check_r3_isolation.py --frozen-checkout <clean-d77c013-checkout>
python -B m3m4-sandbox/scripts/regress_r3_offline.py --archive <ComPilot-R22-Pilot-d77c013-20261204> --out m3m4-sandbox/reports/r3-0a-offline-regression --check
python -B -m pytest m3m4-sandbox/tests -q --tb=short -p no:cacheprovider --basetemp <new-temp-directory>
```

## 留待 R3.0B 的实测问题

- **较大内部 Unroll 因子**：例如 Unroll(110)、Unroll(90)，可能有代码膨胀或认证风险；当前只有生成证据，没有风险是否实际发生、合法性或性能结论。
- **混合边界覆盖**：例如 (240,10) 虽保留在自动域中，但低优先级可能使其在四槽预算下未被选中。是否损失有用覆盖交由 R3.0B 原生验证，本轮不凭历史参数或直觉调整策略。

提交供 Review；没有启动 R3.0B。
