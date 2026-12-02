# Stage 2A Postmortem：冻结归档的只读根因复盘

## Material Passport

模式：validate / Fidelity；Verification Status：ANALYZED。归档与推导统计已核验，未重跑任何实验。
实机代码 `eed7d676a7389a9d9dce68df4ed4f1096a864c33`；报告基线 `11965b02fa2fc9d782015a60e5550b1ae839bc9b`。仅新增本分析脚本及本报告、同名 JSON。
输入：`C:\Users\2025111355\Downloads\CP2A-eed7d67`。机器可读结果：[stage2a-postmortem.json](stage2a-postmortem.json)。
所有 715 条提案均保留 evidence 条目，含原始 HTTP 请求/回复、request_id、原始回执摘要与哈希、state.json JSON Pointer、journal 前后行号；无提案被采样丢弃。
本报告的 `NN-...:rK` 可直接查 JSON 的 `evidence[].id`，再定位原始 `runs/NN-.../controller/state.json#/history/K-1`。以下引用均来自本地原始证据。

## 核心结论

1. 146 次 INVALID_SUBMISSION = 123 次角色表达错误 + 8 次不支持的原语名 + 12 次 DSL 语法错误 + 3 次参数个数错误。按当轮角色表可唯一消除角色写法歧义的有 119/146（81.5%）；余下 27 次需要更多语义判断。不能据此证明 7B 存在不可克服的本质能力上限。
2. 3mm 的 10 条 G 轨迹中，只有 D+G/37 构成了三阶段 L0 完整前缀（r3），r4 再叠加 Unroll 成为 4.003× 终验冠军。其他轨迹的主要问题是裸 L 参数拒收、未覆盖第三阶段、重复同一原生子树，以及选择 L1 产生慢前缀；不是完整三阶段 L0 冠军被控制器删除。
3. 38 次 REVERT 中 20 次无状态改变；两次 RESET 都改变了 active。40 次控制中 active==incumbent 的有 21 次，但其中一次 RESET 实际离开冠军，不能算空转。
4. gemm/71 两条冠军都真实继承已有状态：A+G 4 条成功边、D+G 3 条成功边。存在累积构建价值，但不能证明完整调度采样原则上无法获得同样结果。
5. G 的作用域/绑定拒收率下降，同时协议表达拒收率上升。统一口径下全部硬拒收/HTTP：A+ 48.7%，A+G 53.5%，D+G 60.3%。这是不同提案分布的观测比较，不是逐提案反事实净收益。
6. D+G 的 300 次选父和 Q 更新可逐轮精确回放。自评分修复确实进入排名，但慢链仍存在；3mm/23 有 23/30 次选择已知慢父节点。D+G 相比 A+G 多用的 72 次请求均未更新最终搜索冠军；3mm 的恢复发生在匹配请求数内，无法进一步把树选父、不同回复采样、控制动作和早期路径分离为因果百分比。

## P0-1：146 次 INVALID_SUBMISSION 互斥拆解

分类单位是一次提案（含整个批次），不是 action 数。按冻结解析器实际返回的首个错误分类；后续未执行检查的潜在错误不重复计数。
代码依据：`phase2_g/transition.py::native_submission/resolve_delta/_resolve_external`。短 ID 先转换为内部角色句柄，再执行 DSL、作用域与原生认证检查。

| 首个错误 | A+G | D+G | 合计 | 占146 |
|---|---|---|---|---|
| 角色表达（裸 L、裸名称等） | 49 | 74 | 123 | 84.2% |
| 不支持的原语名 | 4 | 4 | 8 | 5.5% |
| DSL 语法/占位符/非法表达式 | 4 | 8 | 12 | 8.2% |
| 计算块或 Fuse 对象 | 0 | 0 | 0 | 0.0% |
| 角色/数值参数个数 | 1 | 2 | 3 | 2.1% |
| 数值参数越界/类型 | 0 | 0 | 0 | 0.0% |
| 其他 | 0 | 0 | 0 | 0.0% |

不支持原语分布：`{"Revert":2,"Tiler2D":2,"Rev":1,"Tiling":1,"MergeLoop":1,"Merge":1}`。数值类为 0 指实际首个回执为 0；不代表所有批次潜在数值均有效。
传输层另有 PARSE_FAILED 34 次、TRUNCATED 3 次（两个 G 臂），不在 146 内；STALE_ROLE 20 次也单列。完整错误口径见 P1-5。

### 表层可恢复与语义不确定性

保守的机械判据：对整个提案，只把 `L<n>` 映射到同 receiver、当轮唯一 `role.level=n` 的已签发 ID；裸角色名必须与当轮唯一角色精确同名。保持原语、接收者、数值及批次成员不变；不猜缺失参数。119 次通过这个**纯文本识别**判据。没有实际修改、提交或验收这些动作。
其余 27 次包括 8 原语名、12 语法、3 参数个数和 4 不能只靠角色替换解决的提案；并非 27 次已证明的“本质障碍”。例如 Tiler2D/Rev 可能只是拼写问题，但保守统计未自动修正；占位符、缺失展开因子、未签发轴名需要恢复意图。
角色表达 123 次中有 4 次不满足整个提案的唯一映射：D+G/3mm37 r16（b 无对应角色）、r19（comp04 无 L2）、D+G/gemm23 r11（把数字0放入轴位）、A+G/gemm71 r30（批内另一动作语法也错）。
原请求同时展示 canonical `active_prefix` 的 L0/L1 写法、语法层级说明和 @S 角色表；有 6 次直接回复 `<one action string>` 占位符。这支持“表示形式混淆”的诊断线索，但没有 Prompt 对照实验，不能断言具体提示片段造成了错误。

### 原始摘录：可唯一恢复角色写法

证据 `02-3mm-MEDIUM-s37-A+G:r2`；原始请求局部原文（各片段独立截取）：

```text
@S1.comp01.l","receiver":"comp01","computation":"AB","level":1,"role":"l","bounds":[0,190],"schedule_level":1}]},
"response":{"control":"APPLY_DELTA","base_state_id":"S1","state_version":1,"deltas":["<one action string>"]},
"grammar":"receiver.Op(@axis,...). Parallelize/Reverse: one axis (Parallelize L0/L1 only). Interchange: two distinct axes. Skew: two consecutive axes. Tile2D/Tile3D: two/three consecutive axes then one positive integer size per axis. Unroll
"last_outcome":{"base_state_id":"S0","status":"CONFIRMED","new_state_id":"S1","transition_status":"CERTIFIED","rolled_back":false,"performance":{"status":"CONFIRMED","baseline_ms":9.176016,"candidate_ms":39.656878,"speedup":0.23072391124687
```

原始回复：

````text
```json
{
  "control": "APPLY_DELTA",
  "base_state_id": "S1",
  "state_version": 1,
  "deltas": [
    "comp01.Parallelize(L1)"
  ]
}
```
````

回执：`INVALID_SUBMISSION` / `expected a compiler-issued @role`。

证据 `12-3mm-MEDIUM-s11-A+G:r29`；原始请求局部原文（各片段独立截取）：

```text
@S7.comp00.i","receiver":"comp00","computation":"AB_init","level":0,"role":"i","bounds":[0,180],"schedule_level":0},
@S7.comp02.l_1","receiver":"comp02","computation":"CD_init","level":0,"role":"l_1","bounds":[0,190],"schedule_level":0},
"response":{"control":"APPLY_DELTA","base_state_id":"S7","state_version":7,"deltas":["<one action string>"]},
"grammar":"receiver.Op(@axis,...). Parallelize/Reverse: one axis (Parallelize L0/L1 only). Interchange: two distinct axes. Skew: two consecutive axes. Tile2D/Tile3D: two/three consecutive axes then one positive integer size per axis. Unroll
"last_outcome":{"base_state_id":"S7","status":"INVALID_SUBMISSION","transition_status":"INVALID_SUBMISSION","reason":"expected a compiler-issued @role","rolled_back":true,"rejected_deltas":["comp01.Parallelize(L1)"]}
```

原始回复：

````text
```json
{
  "control": "APPLY_DELTA",
  "base_state_id": "S7",
  "state_version": 7,
  "deltas": [
    "comp00.Parallelize(L0)",
    "comp02.Parallelize(L0)",
    "comp04.Parallelize(L0)"
  ]
}
```
````

回执：`INVALID_SUBMISSION` / `expected a compiler-issued @role`。

证据 `27-gemm-MEDIUM-s37-D+G:r24`；原始请求局部原文（各片段独立截取）：

```text
@S5.comp01.j_0","receiver":"comp01","computation":"C_out","level":2,"role":"j_0","bounds":[0,220],"schedule_level":2}]}],
"response":{"control":"APPLY_DELTA","base_state_id":"S5","state_version":5,"deltas":["<one action string>"]},
"grammar":"receiver.Op(@axis,...). Parallelize/Reverse: one axis (Parallelize L0/L1 only). Interchange: two distinct axes. Skew: two consecutive axes. Tile2D/Tile3D: two/three consecutive axes then one positive integer size per axis. Unroll
"last_outcome":{"base_state_id":"S4","status":"INVALID_SUBMISSION","transition_status":"INVALID_SUBMISSION","reason":"expected a compiler-issued @role","rolled_back":true,"rejected_deltas":["comp01.Parallelize(L0)"]}
```

原始回复：

````text
```json
{
  "control":"APPLY_DELTA",
  "base_state_id":"S5",
  "state_version":5,
  "deltas":["comp01.Unroll(j_0,4)"]
}
```
````

回执：`INVALID_SUBMISSION` / `expected a compiler-issued @role`。

### 原始摘录：需要语义判断，不能归为已证实的能力上限

证据 `07-3mm-MEDIUM-s71-A+G:r7`；原始请求局部原文（各片段独立截取）：

```text
"response":{"control":"APPLY_DELTA","base_state_id":"S3","state_version":3,"deltas":["<one action string>"]},
"grammar":"receiver.Op(@axis,...). Parallelize/Reverse: one axis (Parallelize L0/L1 only). Interchange: two distinct axes. Skew: two consecutive axes. Tile2D/Tile3D: two/three consecutive axes then one positive integer size per axis. Unroll
"last_outcome":{"base_state_id":"S3","status":"INVALID_SUBMISSION","transition_status":"INVALID_SUBMISSION","reason":"expected a compiler-issued @role","rolled_back":true,"rejected_deltas":["comp04.Parallelize(L0)"]}
```

原始回复：

````text
```json
{
  "control":"APPLY_DELTA",
  "base_state_id":"S3",
  "state_version":3,
  "deltas":["<one action string>"]
}
```
````

回执：`INVALID_SUBMISSION` / `expected receiver.Op(@role,...[,integer factors])`。

证据 `05-gemm-MEDIUM-s23-D+G:r29`；原始请求局部原文（各片段独立截取）：

```text
@S8.comp00.j.inner","receiver":"comp00","computation":"C_init","level":2,"role":"j.inner","bounds":[0,2],"schedule_level":2}]},
"response":{"control":"APPLY_DELTA","base_state_id":"S8","state_version":8,"deltas":["<one action string>"]},
"grammar":"receiver.Op(@axis,...). Parallelize/Reverse: one axis (Parallelize L0/L1 only). Interchange: two distinct axes. Skew: two consecutive axes. Tile2D/Tile3D: two/three consecutive axes then one positive integer size per axis. Unroll
"last_outcome":{"base_state_id":"S9","status":"STOP"}
```

原始回复：

````text
```json
{
  "control":"APPLY_DELTA",
  "base_state_id":"S8",
  "state_version":8,
  "deltas":["comp00.Unroll(@S8.comp00.j.inner)"]
}
```
````

回执：`INVALID_SUBMISSION` / `incorrect number of roles or factors`。

证据 `29-gemm-MEDIUM-s71-A+G:r13`；原始请求局部原文（各片段独立截取）：

```text
@S5.comp01.j_0","receiver":"comp01","computation":"C_out","level":2,"role":"j_0","bounds":[0,220],"schedule_level":2}]}],
@S5.comp00.j","receiver":"comp00","computation":"C_init","level":1,"role":"j","bounds":[0,220],"schedule_level":1}]},
"response":{"control":"APPLY_DELTA","base_state_id":"S5","state_version":5,"deltas":["<one action string>"]},
"grammar":"receiver.Op(@axis,...). Parallelize/Reverse: one axis (Parallelize L0/L1 only). Interchange: two distinct axes. Skew: two consecutive axes. Tile2D/Tile3D: two/three consecutive axes then one positive integer size per axis. Unroll
"last_outcome":{"base_state_id":"S5","status":"PARSE_FAILED","error":"Expecting value: line 1 column 1 (char 0)"}
```

原始回复：

````text
```json
{"control":"APPLY_DELTA","base_state_id":"S5","state_version":5,"deltas":["comp00 Fuse comp01 @S5.comp01.j_0 @S5.comp00.j"]}
```
````

回执：`INVALID_SUBMISSION` / `expected receiver.Op(@role,...[,integer factors])`。

### 对 G 路线去留的证据边界

观察到的是当前 7B + 当前冻结 Prompt/DSL 接口在 528 次 G 请求中的不稳定服从，不是模型容量的普遍不可能性。119 次表层恢复候选不等于119次可认证，也不等于性能收益；同样，剩余27次不等于架构必败。判断核心应同时考虑三阶段覆盖失败、控制空转和真实继承成功，而不能只看 INVALID_SUBMISSION 总数。

## P0-2：3mm 三阶段并行完整生命周期

AB=comp00/comp01，CD=comp02/comp03，E=comp04/comp05；同一对共享原生外层子树，所以不能把 init/update 两个 receiver 当两个独立阶段。L0 和 L1 严格分列。表中 prefix 的 Parallelize 是历史注解，后续 Tile/Unroll 可能改变层级；不凭字符串推断最终机器码线程行为。
D+G的内部active字段一直为root，这是控制器设计；真正请求基准是每轮selected_parent/request.active_state。不能把D+G的active=root读成每轮RESET或状态继承失败。

### A+G / seed 11（12-3mm-MEDIUM-s11-A+G）

r1/r4 选择 AB-L1，r3/r6 回根；r8 AB-L0→r16 CD-L0（1.986×搜索）。r17 E-L0、r29 三阶段L0均为裸L拒收；r23还将 Reverse+Merge 混为批次。r10/r12/r19/r24/r27/r30又叠加L1慢路径，r14/r26回冠军。无完整三阶段L0被认证或丢失。

最终冠军 `r16`，终验 `1.962937×`；含三个阶段L0历史注解的已提交节点：`无`。

```text
comp01.Parallelize(L0) + comp03.Parallelize(L0)
```

以下逐条列出并行动作、控制离开与前缀状态。每行的完整请求/回复和所有其他失败步骤都可按同一 run 的 rN 在 JSON 追溯。

| 步 | 选父 | 原始 delta/控制 | 首个回执 | 提交子节点 | active / incumbent | 搜索速度 |
|---|---|---|---|---|---|---|
| r1 | root | comp01.Parallelize(@S0.comp01.l) | CONFIRMED | r1 | root→r1; inc=root | 0.4869× |
| r2 | r1 | comp01.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r1→r1; inc=root | — |
| r3 | r1 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r1→root; inc=root | — |
| r4 | root | comp00.Parallelize(@S0.comp00.l) | CONFIRMED | r4 | root→r4; inc=root | 0.4869× |
| r5 | r4 | comp02.Parallelize(L1); comp03.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r4→r4; inc=root | — |
| r6 | r4 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r4→root; inc=root | — |
| r7 | root | To optimize the given loop nest for Intel Xeon(R) 6982P-C on KVM with the specified constraints, we should focus on parallelizing the operations that can benefit most from hardware | PARSE_FAILED / Expecting value: line 1 column 1 (char 0) | — | root→root; inc=root | — |
| r8 | root | comp01.Parallelize(@S0.comp01.i) | CONFIRMED | r8 | root→r8; inc=r8 | 1.2749× |
| r9 | r8 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r8→r8; inc=r8 | — |
| r10 | r8 | comp05.Parallelize(@S3.comp05.m_1) | CONFIRMED | r10 | r8→r10; inc=r8 | 0.5275× |
| r11 | r10 | comp01.Parallelize(L0); comp05.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r10→r10; inc=r8 | — |
| r12 | r10 | comp01.Parallelize(@S4.comp01.l); comp05.Parallelize(@S4.comp05.m_1) | CONFIRMED | r12 | r10→r12; inc=r8 | 0.3202× |
| r14 | r12 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r12→r8; inc=r8 | — |
| r15 | r8 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r8→r8; inc=r8 | — |
| r16 | r8 | comp03.Parallelize(@S3.comp03.l_1) | CONFIRMED | r16 | r8→r16; inc=r16 | 1.9858× |
| r17 | r16 | comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r16→r16; inc=r16 | — |
| r19 | r16 | comp01.Parallelize(@S6.comp01.l) | CONFIRMED | r19 | r16→r19; inc=r16 | 0.5939× |
| r20 | r19 | comp01.Parallelize(L1); comp03.Parallelize(L1); comp05.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r19→r19; inc=r16 | — |
| r21 | r19 | comp05.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r19→r19; inc=r16 | — |
| r22 | r19 | comp00.Parallelize(@S7.comp00.i); comp00.Parallelize(@S7.comp00.l) | BATCH_NOT_INDEPENDENT / parallel actions overlap in computations or native loop ancestry | — | r19→r19; inc=r16 | — |
| r24 | r19 | comp01.Parallelize(@S7.comp01.l); comp03.Parallelize(@S7.comp03.l_1) | CONFIRMED | r24 | r19→r24; inc=r16 | 0.5939× |
| r25 | r24 | comp01.Parallelize(L0); comp01.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r24→r24; inc=r16 | — |
| r26 | r24 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r24→r16; inc=r16 | — |
| r27 | r16 | comp01.Parallelize(@S6.comp01.l) | CONFIRMED | r19 | r16→r19; inc=r16 | 0.5939× |
| r28 | r19 | comp01.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r19→r19; inc=r16 | — |
| r29 | r19 | comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r19→r19; inc=r16 | — |
| r30 | r19 | comp01.Parallelize(@S7.comp01.l); comp03.Parallelize(@S7.comp03.m) | CONFIRMED | r30 | r19→r30; inc=r16 | 0.3090× |

### D+G / seed 11（10-3mm-MEDIUM-s11-D+G）

r1 AB-L0→r2 E-L0成功；选父从r1另开r10 Tile→r12 E-L0形成最终冠军。r6 CD-L0裸L拒收，r24批次是E/CD/E（含重复子树且裸L先失败），没有三阶段完整L0。r9/r22/r27/r29慢L1分支未替代冠军。

最终冠军 `r12`，终验 `1.769672×`；含三个阶段L0历史注解的已提交节点：`无`。

```text
comp01.Parallelize(L0) + comp01.Tile2D(L0,L1,4,8) + comp05.Parallelize(L0)
```

以下逐条列出并行动作、控制离开与前缀状态。每行的完整请求/回复和所有其他失败步骤都可按同一 run 的 rN 在 JSON 追溯。

| 步 | 选父 | 原始 delta/控制 | 首个回执 | 提交子节点 | active / incumbent | 搜索速度 |
|---|---|---|---|---|---|---|
| r1 | root | comp01.Parallelize(@S0.comp01.i) | CONFIRMED | r1 | root→root; inc=r1 | 1.2693× |
| r2 | r1 | comp01.Parallelize(@S1.comp01.i); comp04.Parallelize(@S1.comp04.i_1) | CONFIRMED | r2 | root→root; inc=r2 | 1.7790× |
| r4 | r2 | comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r2 | — |
| r5 | r2 | comp01.Parallelize(@S2.comp01.k) | STRUCTURE_CONFLICT / comp01.Parallelize selected L2; Parallelize supports only L0 or L1. The role's level is shown in SCOPE_GROUPS; the state is unchanged. | — | root→root; inc=r2 | — |
| r6 | r1 | comp02.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r2 | — |
| r8 | r1 | comp01.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r2 | — |
| r9 | root | comp00.Parallelize(@S0.comp00.l) | CONFIRMED | r9 | root→root; inc=r2 | 0.4883× |
| r11 | r10 | comp05.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r2 | — |
| r12 | r10 | comp05.Parallelize(@S4.comp05.i_1) | CONFIRMED | r12 | root→root; inc=r12 | 1.7799× |
| r15 | r14 | comp05.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r12 | — |
| r16 | r14 | comp05.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r12 | — |
| r17 | r12 | comp05_PARALLELIZE_L0 | INVALID_SUBMISSION / expected receiver.Op(@role,...[,integer factors]) | — | root→root; inc=r12 | — |
| r19 | r10 | comp01.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r12 | — |
| r20 | r12 | comp01.Parallelize(L0); comp01.Tile2D(L0,L1,4,8); comp05.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r12 | — |
| r21 | r10 | comp05.Parallelize(@S4.comp04.i_1) | STALE_ROLE / role belongs to receiver comp04, but the action receiver is comp05; copy a role from the selected receiver's SCOPE_GROUPS entry | — | root→root; inc=r12 | — |
| r22 | r9 | comp05.Parallelize(@S3.comp05.m_1) | CONFIRMED | r22 | root→root; inc=r12 | 0.3290× |
| r23 | root | comp00.Parallelize(@S0.comp00.i) | CONFIRMED | r23 | root→root; inc=r12 | 1.2693× |
| r24 | r23 | comp04.Parallelize(L0); comp02.Parallelize(L0); comp05.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r12 | — |
| r25 | r23 | comp00.Parallelize(@S8.comp00.i) | CONFIRMED | r25 | root→root; inc=r12 | 1.2693× |
| r26 | r25 | comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r12 | — |
| r27 | r25 | comp00.Parallelize(@S9.comp00.l) | CONFIRMED | r27 | root→root; inc=r12 | 0.4921× |
| r28 | r27 | comp00.Parallelize(@S10.comp00.i); comp00.Parallelize(@S10.comp00.i); comp00.Parallelize(@S10.comp01.l) | STALE_ROLE / role belongs to receiver comp01, but the action receiver is comp00; copy a role from the selected receiver's SCOPE_GROUPS entry | — | root→root; inc=r12 | — |
| r29 | r22 | comp00.Parallelize(@S7.comp00.i); comp05.Parallelize(@S7.comp05.i_1) | CONFIRMED | r29 | root→root; inc=r12 | 0.3090× |
| r30 | r29 | ```json {"control":"APPLY_DELTA","base_state_id":"S11","state_version":11,"deltas":["comp01.Parallelize(L0)","comp03.Parallelize(L0)","comp01.Parallelize(L1)","comp03.Parallelize(L | PARSE_FAILED / invalid delta object | — | root→root; inc=r12 | — |

### A+G / seed 23（16-3mm-MEDIUM-s23-A+G）

r1 AB/E-L1慢→r3回根；r4 AB-L0。r7再叠加L1后，r8试三阶段L0裸L拒收；r9 AB/CD-L0批次成功但继承r7的L1慢前缀（0.600×），r14撤回r4。r24 Reverse成为冠军；r27补CD/E-L0仍裸L失败。没有三阶段L0成功状态。

最终冠军 `r24`，终验 `1.280044×`；含三个阶段L0历史注解的已提交节点：`无`。

```text
comp00.Parallelize(L0) + comp00.Reverse(L1)
```

以下逐条列出并行动作、控制离开与前缀状态。每行的完整请求/回复和所有其他失败步骤都可按同一 run 的 rN 在 JSON 追溯。

| 步 | 选父 | 原始 delta/控制 | 首个回执 | 提交子节点 | active / incumbent | 搜索速度 |
|---|---|---|---|---|---|---|
| r1 | root | comp00.Parallelize(@S0.comp00.l); comp04.Parallelize(@S0.comp04.m_1) | CONFIRMED | r1 | root→r1; inc=root | 0.3288× |
| r3 | r1 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r1→root; inc=root | — |
| r4 | root | comp00.Parallelize(@S0.comp00.i) | CONFIRMED | r4 | root→r4; inc=r4 | 1.2702× |
| r5 | r4 | comp04.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r4→r4; inc=r4 | — |
| r7 | r4 | comp00.Parallelize(@S2.comp00.l) | CONFIRMED | r7 | r4→r7; inc=r4 | 0.5051× |
| r8 | r7 | comp01.Parallelize(L0); comp03.Parallelize(L0); comp05.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r7→r7; inc=r4 | — |
| r9 | r7 | comp00.Parallelize(@S3.comp00.i); comp02.Parallelize(@S3.comp02.l_1) | CONFIRMED | r9 | r7→r9; inc=r4 | 0.6000× |
| r10 | r9 | comp00.Parallelize(@S4.comp00.i); comp00.Parallelize(@S4.comp00.l); comp00.Tile2D(@S4.comp00.l, @S4.comp01.k, 4) | INVALID_SUBMISSION / incorrect number of roles or factors | — | r9→r9; inc=r4 | — |
| r12 | r9 | comp00.Parallelize(L0); comp00.Parallelize(L1); comp02.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r9→r9; inc=r4 | — |
| r13 | r9 | comp00.Parallelize(L0); comp00.Parallelize(L1); comp02.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r9→r9; inc=r4 | — |
| r14 | r9 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r9→r4; inc=r4 | — |
| r15 | r4 | comp00.Parallelize(@S2.comp00.l) | CONFIRMED | r7 | r4→r7; inc=r4 | 0.5051× |
| r16 | r7 | comp00.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r7→r7; inc=r4 | — |
| r17 | r7 | comp00.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r7→r7; inc=r4 | — |
| r18 | r7 | comp00.Parallelize(@S3.comp00.l) | CONFIRMED | r18 | r7→r18; inc=r4 | 0.5051× |
| r19 | r18 | comp00.Parallelize(@S5.comp00.l) | CONFIRMED | r19 | r18→r19; inc=r4 | 0.5051× |
| r20 | r19 | comp00.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r19→r19; inc=r4 | — |
| r21 | r19 | comp00.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r19→r19; inc=r4 | — |
| r22 | r19 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r19→r4; inc=r4 | — |
| r23 | r4 | ```json {   "control":"APPLY_DELTA",   "base_state_id":"S2",   "state_version":2,   "deltas":["comp00.Parallelize('@S2.comp00.i')") } ``` | PARSE_FAILED / Expecting ',' delimiter: line 5 column 49 (char 122) | — | r4→r4; inc=r4 | — |
| r26 | r24 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r24→r24; inc=r24 | — |
| r27 | r24 | comp02.Parallelize(L0); comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r24→r24; inc=r24 | — |
| r28 | r24 | STOP | STOP | — | r24→r24; inc=r24 | — |

### D+G / seed 23（18-3mm-MEDIUM-s23-D+G）

r1 AB/E-L1慢，r3从root得到AB/CD-L0（1.994×搜索）并一直保留冠军。补E-L0的r5/r19等为裸L失败；r8提出三阶段L1也裸L失败。r10→r12→r15→r17反复扩展慢L1前缀，r17已有AB/CD的L0但仍0.587×。不是冠军丢失，是选父预算长期留在慢支路。

最终冠军 `r3`，终验 `2.003895×`；含三个阶段L0历史注解的已提交节点：`无`。

```text
comp00.Parallelize(L0) + comp02.Parallelize(L0)
```

以下逐条列出并行动作、控制离开与前缀状态。每行的完整请求/回复和所有其他失败步骤都可按同一 run 的 rN 在 JSON 追溯。

| 步 | 选父 | 原始 delta/控制 | 首个回执 | 提交子节点 | active / incumbent | 搜索速度 |
|---|---|---|---|---|---|---|
| r1 | root | comp00.Parallelize(@S0.comp00.l); comp04.Parallelize(@S0.comp04.m_1) | CONFIRMED | r1 | root→root; inc=root | 0.3160× |
| r3 | root | comp00.Parallelize(@S0.comp00.i); comp02.Parallelize(@S0.comp02.l_1) | CONFIRMED | r3 | root→root; inc=r3 | 1.9936× |
| r4 | r3 | comp02.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r3 | — |
| r5 | r3 | comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r3 | — |
| r7 | root | comp00.Parallelize(@S0.comp00.l) | CONFIRMED | r7 | root→root; inc=r3 | 0.4996× |
| r8 | r7 | comp01.Parallelize(L1); comp03.Parallelize(L1); comp05.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r3 | — |
| r9 | root | comp00.Parallelize(@S0.comp00.i); comp02.Parallelize(@S0.comp02.l_1) | CONFIRMED | r3 | root→root; inc=r3 | 1.9936× |
| r10 | r7 | comp00.Parallelize(@S3.comp00.l) | CONFIRMED | r10 | root→root; inc=r3 | 0.4996× |
| r11 | r10 | comp00.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r3 | — |
| r12 | r10 | comp00.Parallelize(@S4.comp00.i); comp02.Parallelize(@S4.comp02.l_1) | CONFIRMED | r12 | root→root; inc=r3 | 0.5866× |
| r13 | r12 | comp00.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r3 | — |
| r14 | r12 | comp00.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r3 | — |
| r15 | r12 | comp00.Parallelize(@S5.comp00.l) | CONFIRMED | r15 | root→root; inc=r3 | 0.5866× |
| r16 | r15 | comp00.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r3 | — |
| r17 | r15 | comp00.Parallelize(@S6.comp00.i); comp02.Parallelize(@S6.comp02.l_1) | CONFIRMED | r17 | root→root; inc=r3 | 0.5866× |
| r19 | r18 | comp00.Parallelize(L1); comp02.Parallelize(L0); comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r3 | — |
| r21 | r18 | comp02.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r3 | — |
| r22 | r17 | STOP | STOP | — | root→root; inc=r3 | — |
| r23 | r1 | STOP | STOP | — | root→root; inc=r3 | — |
| r24 | r10 | comp00.Parallelize(@S4.comp00.i) | CONFIRMED | r24 | root→root; inc=r3 | 0.5020× |
| r26 | r25 | comp00.Parallelize(@S10.comp00.i); comp00.Parallelize(@S10.comp00.l) | BATCH_NOT_INDEPENDENT / parallel actions overlap in computations or native loop ancestry | — | root→root; inc=r3 | — |
| r27 | r24 | comp00.Parallelize(@S9.comp00.i); comp00.Parallelize(@S9.comp00.l) | BATCH_NOT_INDEPENDENT / parallel actions overlap in computations or native loop ancestry | — | root→root; inc=r3 | — |
| r28 | r25 | STOP | STOP | — | root→root; inc=r3 | — |
| r29 | r24 | comp00.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r3 | — |
| r30 | r24 | comp00.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r3 | — |

### A+G / seed 37（02-3mm-MEDIUM-s37-A+G）

r1三阶段批次真实认证成功，但全是L1（0.231×），r3重复并行、r4 Unroll更慢；r8撤回root。r9 AB-L0→r10 Reverse成为冠军；r13补CD/E-L0裸L失败；r14 STOP。曾有三阶段并行，但从未有三阶段L0。

最终冠军 `r10`，终验 `1.281522×`；含三个阶段L0历史注解的已提交节点：`无`。

```text
comp00.Parallelize(L0) + comp00.Reverse(L1)
```

以下逐条列出并行动作、控制离开与前缀状态。每行的完整请求/回复和所有其他失败步骤都可按同一 run 的 rN 在 JSON 追溯。

| 步 | 选父 | 原始 delta/控制 | 首个回执 | 提交子节点 | active / incumbent | 搜索速度 |
|---|---|---|---|---|---|---|
| r1 | root | comp00.Parallelize(@S0.comp00.l); comp02.Parallelize(@S0.comp02.m); comp04.Parallelize(@S0.comp04.m_1) | CONFIRMED | r1 | root→r1; inc=root | 0.2307× |
| r2 | r1 | comp01.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r1→r1; inc=root | — |
| r3 | r1 | comp01.Parallelize(@S1.comp01.l) | CONFIRMED | r3 | r1→r3; inc=root | 0.2307× |
| r5 | r4 | comp00.Parallelize(L1); comp02.Parallelize(L1); comp04.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r4→r4; inc=root | — |
| r6 | r4 | comp01.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r4→r4; inc=root | — |
| r7 | r4 | comp01.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r4→r4; inc=root | — |
| r8 | r4 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r4→root; inc=root | — |
| r9 | root | comp00.Parallelize(@S0.comp00.i) | CONFIRMED | r9 | root→r9; inc=r9 | 1.2638× |
| r12 | r10 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r10→r10; inc=r10 | — |
| r13 | r10 | comp02.Parallelize(L0); comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r10→r10; inc=r10 | — |
| r14 | r10 | STOP | STOP | — | r10→r10; inc=r10 | — |

### D+G / seed 37（03-3mm-MEDIUM-s37-D+G）

r1 AB/CD-L0；r3重新选root提交三阶段L0批次，3.642×搜索；r4追加AB Unroll到4.018×，终验4.003×。后续UCB切换r3/r9/r10/root等，但incumbent始终r4。r28只终止r22分支，没有删除冠军。

最终冠军 `r4`，终验 `4.002512×`；含三个阶段L0历史注解的已提交节点：`r10, r18, r3, r4, r9`。

```text
comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0) + comp01.Unroll(L2,10)
```

以下逐条列出并行动作、控制离开与前缀状态。每行的完整请求/回复和所有其他失败步骤都可按同一 run 的 rN 在 JSON 追溯。

| 步 | 选父 | 原始 delta/控制 | 首个回执 | 提交子节点 | active / incumbent | 搜索速度 |
|---|---|---|---|---|---|---|
| r1 | root | comp00.Parallelize(@S0.comp00.i); comp02.Parallelize(@S0.comp02.l_1) | CONFIRMED | r1 | root→root; inc=r1 | 1.9841× |
| r2 | r1 | comp01.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r1 | — |
| r3 | root | comp00.Parallelize(@S0.comp00.i); comp02.Parallelize(@S0.comp02.l_1); comp04.Parallelize(@S0.comp04.i_1) | CONFIRMED | r3 | root→root; inc=r3 | 3.6419× |
| r5 | r4 | comp00.Parallelize(L1); comp02.Parallelize(L1); comp04.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r4 | — |
| r6 | r4 | comp02.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r4 | — |
| r7 | r3 | comp02.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r4 | — |
| r22 | root | comp00.Parallelize(@S0.comp00.i) | CONFIRMED | r22 | root→root; inc=r4 | 1.2656× |
| r24 | r23 | comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r4 | — |
| r26 | r1 | comp00.Parallelize(@S1.comp00.l); comp01.Reverse(@S1.comp01.k) | BATCH_NOT_INDEPENDENT / batch needs proven native parallel scopes | — | root→root; inc=r4 | — |
| r27 | r23 | comp02.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r4 | — |
| r28 | r22 | STOP | STOP | — | root→root; inc=r4 | — |
| r29 | r23 | comp00.Parallelize(L0); comp02.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r4 | — |
| r30 | root | comp00.Parallelize(@S0.comp00.i); comp01.Parallelize(@S0.comp01.l); comp02.Parallelize(@S0.comp02.l_1) | BATCH_NOT_INDEPENDENT / parallel actions overlap in computations or native loop ancestry | — | root→root; inc=r4 | — |

### A+G / seed 53（13-3mm-MEDIUM-s53-A+G）

r1/r2 AB-L1慢，r5撤回root；r6 AB-L0（1.262×）。r7裸L失败，r8/r9连续空REVERT；r10混合AB-L1、Reverse及格式错误的Fuse，并引用旧S1和未签发S8角色，首先被STALE_ROLE拒收；r11重复AB-L0，r12 STOP。CD/E未进入成功并行前缀。

最终冠军 `r6`，终验 `1.261998×`；含三个阶段L0历史注解的已提交节点：`无`。

```text
comp00.Parallelize(L0)
```

以下逐条列出并行动作、控制离开与前缀状态。每行的完整请求/回复和所有其他失败步骤都可按同一 run 的 rN 在 JSON 追溯。

| 步 | 选父 | 原始 delta/控制 | 首个回执 | 提交子节点 | active / incumbent | 搜索速度 |
|---|---|---|---|---|---|---|
| r1 | root | comp00.Parallelize(@S0.comp00.l) | CONFIRMED | r1 | root→r1; inc=root | 0.5002× |
| r2 | r1 | comp00.Parallelize(@S1.comp00.l) | CONFIRMED | r2 | r1→r2; inc=root | 0.5002× |
| r3 | r2 | comp00.Parallelize(L1); comp03.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r2→r2; inc=root | — |
| r4 | r2 | ```json {"control":"APOLY_DELTA","base_state_id":"S2","state_version":2,"deltas":["comp00.Parallelize(@S2.comp00.l)"]} ``` | PARSE_FAILED / invalid control for selected arm | — | r2→r2; inc=root | — |
| r5 | r2 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r2→root; inc=root | — |
| r6 | root | comp00.Parallelize(@S0.comp00.i) | CONFIRMED | r6 | root→r6; inc=r6 | 1.2615× |
| r7 | r6 | comp00.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r6→r6; inc=r6 | — |
| r8 | r6 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r6→r6; inc=r6 | — |
| r9 | r6 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r6→r6; inc=r6 | — |
| r10 | r6 | comp00.Parallelize(@S3.comp00.l); comp01.Reverse(@S3.comp01.k); comp03.Fuse(comp02.@S1.comp02.m, comp04.@S8.comp04.l_3) | STALE_ROLE / role '@S1.comp02.m' was not issued for selected state S3; exact current receiver role IDs: ['@S3.comp02.l_1', '@S3.comp02.m']. Copy the full ID including suffixes. | — | r6→r6; inc=r6 | — |
| r11 | r6 | comp00.Parallelize(@S3.comp00.i) | CONFIRMED | r11 | r6→r11; inc=r6 | 1.2615× |
| r12 | r11 | STOP | STOP | — | r11→r11; inc=r6 | — |

### D+G / seed 53（14-3mm-MEDIUM-s53-D+G）

r1/r2 AB-L1慢→r3从root成功AB/CD-L0；r5/r6/r8连续重复AB-L0，r9/r11 Tile成为冠军。r10三阶段L0裸L拒收。r20三个fuse语法错误，r27再并行AB/CD仅覆盖两个阶段。E从未进入成功外层并行。

最终冠军 `r11`，终验 `2.004278×`；含三个阶段L0历史注解的已提交节点：`无`。

```text
comp00.Parallelize(L0) + comp03.Parallelize(L0) + comp00.Parallelize(L0) + comp00.Parallelize(L0) + comp00.Parallelize(L0) + comp03.Tile2D(L0,L1,8,10) + comp02.Tile2D(L0,L1,6,11)
```

以下逐条列出并行动作、控制离开与前缀状态。每行的完整请求/回复和所有其他失败步骤都可按同一 run 的 rN 在 JSON 追溯。

| 步 | 选父 | 原始 delta/控制 | 首个回执 | 提交子节点 | active / incumbent | 搜索速度 |
|---|---|---|---|---|---|---|
| r1 | root | comp00.Parallelize(@S0.comp00.l) | CONFIRMED | r1 | root→root; inc=root | 0.4872× |
| r2 | r1 | comp00.Parallelize(@S1.comp00.l) | CONFIRMED | r2 | root→root; inc=root | 0.4872× |
| r3 | root | comp00.Parallelize(@S0.comp00.i); comp03.Parallelize(@S0.comp03.l_1) | CONFIRMED | r3 | root→root; inc=r3 | 1.9495× |
| r4 | r3 | ```json {"control":"APOLY_DELTA","base_state_id":"S3","state_version":3,"deltas":["comp03.Parallelize(L1)"]} ``` | PARSE_FAILED / invalid control for selected arm | — | root→root; inc=r3 | — |
| r5 | r3 | comp00.Parallelize(@S3.comp00.i) | CONFIRMED | r5 | root→root; inc=r3 | 1.9495× |
| r6 | r5 | comp00.Parallelize(@S4.comp00.i) | CONFIRMED | r6 | root→root; inc=r3 | 1.9495× |
| r7 | r6 | comp01.Parallelize(L0); comp03.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r3 | — |
| r8 | r6 | comp00.Parallelize(@S5.comp00.i) | CONFIRMED | r8 | root→root; inc=r3 | 1.9495× |
| r10 | r9 | comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r9 | — |
| r12 | r11 | STOP | STOP | — | root→root; inc=r11 | — |
| r13 | r9 | comp00.Parallelize(L0); comp03.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r11 | — |
| r14 | r9 | comp00.Parallelize(L0); comp03.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r11 | — |
| r15 | root | comp01.Parallelize(@S0.comp01.l_1) | STALE_ROLE / role '@S0.comp01.l_1' was not issued for selected state S0; exact current receiver role IDs: ['@S0.comp01.i', '@S0.comp01.l', '@S0.comp01.k']. Copy the full ID including suffixes. | — | root→root; inc=r11 | — |
| r16 | r3 | comp03.Parallelize(@S3.comp03.l_1) | CONFIRMED | r16 | root→root; inc=r11 | 1.9495× |
| r17 | r16 | comp02.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r11 | — |
| r18 | r8 | comp01.Parallelize(L0); comp03.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r11 | — |
| r19 | root | comp00.Parallelize(@S0.comp00.i) | CONFIRMED | r19 | root→root; inc=r11 | 1.2550× |
| r26 | r8 | comp00.Parallelize(@S6.comp00.i) | CONFIRMED | r26 | root→root; inc=r11 | 1.9495× |
| r27 | r26 | comp00.Parallelize(@S11.comp00.i); comp02.Parallelize(@S11.comp02.l_1) | CONFIRMED | r27 | root→root; inc=r11 | 1.9495× |
| r29 | r27 | comp00.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r11 | — |
| r30 | r27 | To optimize the given loop nest on the specified target, we need to carefully consider the memory hierarchy and parallelization opportunities. Given the constraints and observed pe | PARSE_FAILED / Expecting value: line 1 column 1 (char 0) | — | root→root; inc=r11 | — |

### A+G / seed 71（07-3mm-MEDIUM-s71-A+G）

r1批次AB-L0/AB-L1/CD-L0重叠被拒；r2 E-L0成功并经r3/r5 Tile，r8 RESET使active离开E支路但旧冠军保留。r9 AB-L0→r13 AB/CD-L0接替冠军。r15三阶段L1真实执行后0.226×，r16回r13；补E的r14选L1且裸L、r22裸L等均失败；r27再次回r13。没有三阶段L0完整状态被丢失。

最终冠军 `r13`，终验 `1.993064×`；含三个阶段L0历史注解的已提交节点：`无`。

```text
comp00.Parallelize(L0) + comp00.Parallelize(L0) + comp02.Parallelize(L0)
```

以下逐条列出并行动作、控制离开与前缀状态。每行的完整请求/回复和所有其他失败步骤都可按同一 run 的 rN 在 JSON 追溯。

| 步 | 选父 | 原始 delta/控制 | 首个回执 | 提交子节点 | active / incumbent | 搜索速度 |
|---|---|---|---|---|---|---|
| r1 | root | comp00.Parallelize(@S0.comp00.i); comp01.Parallelize(@S0.comp01.l); comp02.Parallelize(@S0.comp02.l_1) | BATCH_NOT_INDEPENDENT / parallel actions overlap in computations or native loop ancestry | — | root→root; inc=root | — |
| r2 | root | comp04.Parallelize(@S0.comp04.i_1) | CONFIRMED | r2 | root→r2; inc=r2 | 1.2698× |
| r6 | r5 | comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r5→r5; inc=r3 | — |
| r8 | r5 | RESET_ROOT | RESET_ROOT | — | r5→root; inc=r3 | — |
| r9 | root | comp00.Parallelize(@S0.comp00.i) | CONFIRMED | r9 | root→r9; inc=r3 | 1.2551× |
| r10 | r9 | comp02.Parallelize(@S4.comp02.l_1); comp03.Parallelize(@S4.comp03.l_1) | BATCH_NOT_INDEPENDENT / parallel actions overlap in computations or native loop ancestry | — | r9→r9; inc=r3 | — |
| r11 | r9 | comp02.Parallelize(@S4.comp02.l_1); comp03.Parallelize(@S4.comp03.l_1); comp05.Parallelize(@S4.comp05.i_1) | BATCH_NOT_INDEPENDENT / parallel actions overlap in computations or native loop ancestry | — | r9→r9; inc=r3 | — |
| r12 | r9 | To optimize the given loop nest on the specified target, we need to carefully schedule the computations to minimize overhead and maximize parallelism while leveraging the available | PARSE_FAILED / Expecting value: line 1 column 1 (char 0) | — | r9→r9; inc=r3 | — |
| r13 | r9 | comp00.Parallelize(@S4.comp00.i); comp02.Parallelize(@S4.comp02.l_1) | CONFIRMED | r13 | r9→r13; inc=r13 | 2.0017× |
| r14 | r13 | comp04.Parallelize(L1) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r13→r13; inc=r13 | — |
| r15 | r13 | comp00.Parallelize(@S5.comp00.l); comp02.Parallelize(@S5.comp02.m); comp04.Parallelize(@S5.comp04.m_1) | CONFIRMED | r15 | r13→r15; inc=r13 | 0.2259× |
| r16 | r15 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r15→r13; inc=r13 | — |
| r19 | r18 | To optimize the given loop nest and minimize verified paired runtime on the actual target, we will apply the following steps:  1. **Parallelize** the outermost loop `@S8.comp04.i_1 | PARSE_FAILED / Expecting value: line 1 column 1 (char 0) | — | r18→r18; inc=r13 | — |
| r22 | r21 | comp05.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r21→r21; inc=r13 | — |
| r23 | r21 | comp00.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r21→r21; inc=r13 | — |
| r24 | r21 | comp00.Parallelize(@S9.comp00.l.outer) | CONFIRMED | r24 | r21→r24; inc=r13 | 1.9515× |
| r26 | r24 | comp00.Parallelize(L0); comp02.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r24→r24; inc=r13 | — |
| r27 | r24 | REVERT_INCUMBENT | REVERT_INCUMBENT | — | r24→r13; inc=r13 | — |
| r29 | r13 | comp00.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | r13→r13; inc=r13 | — |
| r30 | r13 | comp00.Parallelize(@S5.comp00.l); comp02.Parallelize(@S5.comp02.m) | CONFIRMED | r30 | r13→r30; inc=r13 | 0.3197× |

### D+G / seed 71（08-3mm-MEDIUM-s71-D+G）

r1 AB-L0→r2 E-L0；r3/r4 Tile，r27 Unroll成为1.830×终验冠军。r15尝试三阶段但全L1（0.236×），只在r1另开慢子树；r28 CD-L0裸L被拒。r10/r16重复AB/E，r20外层回复解析失败；始终未补齐CD-L0。

最终冠军 `r27`，终验 `1.830074×`；含三个阶段L0历史注解的已提交节点：`无`。

```text
comp00.Parallelize(L0) + comp04.Parallelize(L0) + comp00.Tile2D(L0,L1,4,8) + comp01.Tile2D(L0,L1,4,8) + comp01.Unroll(L6,2)
```

以下逐条列出并行动作、控制离开与前缀状态。每行的完整请求/回复和所有其他失败步骤都可按同一 run 的 rN 在 JSON 追溯。

| 步 | 选父 | 原始 delta/控制 | 首个回执 | 提交子节点 | active / incumbent | 搜索速度 |
|---|---|---|---|---|---|---|
| r1 | root | comp00.Parallelize(@S0.comp00.i) | CONFIRMED | r1 | root→root; inc=r1 | 1.2609× |
| r2 | r1 | comp04.Parallelize(@S1.comp04.i_1) | CONFIRMED | r2 | root→root; inc=r2 | 1.7779× |
| r6 | r5 | comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r2 | — |
| r9 | r8 | comp00.Parallelize(L0); comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r2 | — |
| r10 | r8 | comp00.Parallelize(@S6.comp00.i.outer); comp04.Parallelize(@S6.comp04.i_1) | CONFIRMED | r10 | root→root; inc=r2 | 1.7753× |
| r11 | r10 | comp05.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r2 | — |
| r12 | r4 | To optimize the given loop nest on the specified target, we need to consider the hardware capabilities and potential parallelization opportunities. Given the 4 independent physical | TRUNCATED | — | root→root; inc=r2 | — |
| r13 | r5 | comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r2 | — |
| r14 | root | comp04.Parallelize(@S0.comp04.m_1) | CONFIRMED | r14 | root→root; inc=r2 | 0.4644× |
| r15 | r1 | comp00.Parallelize(@S1.comp00.l); comp02.Parallelize(@S1.comp02.m); comp04.Parallelize(@S1.comp04.m_1) | CONFIRMED | r15 | root→root; inc=r2 | 0.2362× |
| r16 | r2 | comp00.Parallelize(@S2.comp00.i); comp04.Parallelize(@S2.comp04.i_1) | CONFIRMED | r16 | root→root; inc=r2 | 1.7779× |
| r17 | r16 | comp00.Parallelize(L0); comp04.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r2 | — |
| r19 | r18 | To optimize the given loop nest and minimize verified paired runtime on the actual target, we will apply the following steps:  1. **Parallelize** the innermost loop `l.inner` of th | PARSE_FAILED / Expecting value: line 1 column 1 (char 0) | — | root→root; inc=r2 | — |
| r22 | r4 | comp00.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r2 | — |
| r23 | r5 | comp00.Parallelize(i.inner) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r2 | — |
| r24 | r16 | comp00.Parallelize(@S10.comp00.l) | CONFIRMED | r24 | root→root; inc=r2 | 0.5680× |
| r25 | r10 | comp05.Parallelize(@S7.comp05.l_1) | STALE_ROLE / role '@S7.comp05.l_1' was not issued for selected state S7; exact current receiver role IDs: ['@S7.comp05.i_1', '@S7.comp05.m_1', '@S7.comp05.l_3']. Copy the full ID including suffixes. | — | root→root; inc=r2 | — |
| r28 | r27 | comp02.Parallelize(L0) | INVALID_SUBMISSION / expected a compiler-issued @role | — | root→root; inc=r27 | — |
| r30 | r27 | ```json {   "control": "APPLY_DELTA",   "base_state_id": "S13",   "state_version": 13,   "deltas": [     "comp00.Parallelize(L0)",     "comp04.Parallelize(L0)",     "comp01.Tile2D( | PARSE_FAILED / invalid delta object | — | root→root; inc=r27 | — |

综合：三阶段正确 L0 批次在真实 G 引擎中可以成功（D+G/37 r3），没有证据表明引擎普遍拒收相互独立的三个阶段。被 BATCH_NOT_INDEPENDENT 拒收的原因必须区分重复原生子树和批内混入非 Parallelize；不能将它们都解释为合法三阶段方案被误杀。UCB换父改变下一次请求的基准，不删除已有树节点或incumbent；JSON states 列出每个节点之后被选父及保持冠军的全部步号。

## P0-3：40 次控制动作与循环审计

| 控制 | 次数 | 执行前 active==incumbent | active不变 | active改变 |
|---|---|---|---|---|
| REVERT_INCUMBENT | 38 | 20 | 20 | 18 |
| RESET_ROOT | 2 | 1 | 0 | 2 |

真实空转为20/40=50.0%，占38次REVERT的52.6%、A+G全部228 HTTP的8.77%。所有40次incumbent保持不变，指针变化与冻结语义逐条相符。A+G/gemm71 r8虽active==incumbent==r5，但RESET将active改为root，故不是空转。

| run | 步 | 控制 | active前→后 | incumbent前→后 | 空转 |
|---|---|---|---|---|---|
| 02-3mm-MEDIUM-s37-A+G | r8 | REVERT_INCUMBENT | r4→root | root→root | False |
| 02-3mm-MEDIUM-s37-A+G | r12 | REVERT_INCUMBENT | r10→r10 | r10→r10 | True |
| 04-gemm-MEDIUM-s23-A+G | r3 | REVERT_INCUMBENT | root→root | root→root | True |
| 04-gemm-MEDIUM-s23-A+G | r14 | REVERT_INCUMBENT | r5→root | root→root | False |
| 04-gemm-MEDIUM-s23-A+G | r22 | REVERT_INCUMBENT | r19→r15 | r15→r15 | False |
| 04-gemm-MEDIUM-s23-A+G | r25 | REVERT_INCUMBENT | r15→r15 | r15→r15 | True |
| 04-gemm-MEDIUM-s23-A+G | r26 | REVERT_INCUMBENT | r15→r15 | r15→r15 | True |
| 07-3mm-MEDIUM-s71-A+G | r8 | RESET_ROOT | r5→root | r3→r3 | False |
| 07-3mm-MEDIUM-s71-A+G | r16 | REVERT_INCUMBENT | r15→r13 | r13→r13 | False |
| 07-3mm-MEDIUM-s71-A+G | r27 | REVERT_INCUMBENT | r24→r13 | r13→r13 | False |
| 12-3mm-MEDIUM-s11-A+G | r3 | REVERT_INCUMBENT | r1→root | root→root | False |
| 12-3mm-MEDIUM-s11-A+G | r6 | REVERT_INCUMBENT | r4→root | root→root | False |
| 12-3mm-MEDIUM-s11-A+G | r9 | REVERT_INCUMBENT | r8→r8 | r8→r8 | True |
| 12-3mm-MEDIUM-s11-A+G | r14 | REVERT_INCUMBENT | r12→r8 | r8→r8 | False |
| 12-3mm-MEDIUM-s11-A+G | r15 | REVERT_INCUMBENT | r8→r8 | r8→r8 | True |
| 12-3mm-MEDIUM-s11-A+G | r26 | REVERT_INCUMBENT | r24→r16 | r16→r16 | False |
| 13-3mm-MEDIUM-s53-A+G | r5 | REVERT_INCUMBENT | r2→root | root→root | False |
| 13-3mm-MEDIUM-s53-A+G | r8 | REVERT_INCUMBENT | r6→r6 | r6→r6 | True |
| 13-3mm-MEDIUM-s53-A+G | r9 | REVERT_INCUMBENT | r6→r6 | r6→r6 | True |
| 16-3mm-MEDIUM-s23-A+G | r3 | REVERT_INCUMBENT | r1→root | root→root | False |
| 16-3mm-MEDIUM-s23-A+G | r14 | REVERT_INCUMBENT | r9→r4 | r4→r4 | False |
| 16-3mm-MEDIUM-s23-A+G | r22 | REVERT_INCUMBENT | r19→r4 | r4→r4 | False |
| 16-3mm-MEDIUM-s23-A+G | r26 | REVERT_INCUMBENT | r24→r24 | r24→r24 | True |
| 19-gemm-MEDIUM-s53-A+G | r3 | REVERT_INCUMBENT | r1→root | root→root | False |
| 19-gemm-MEDIUM-s53-A+G | r9 | REVERT_INCUMBENT | r8→r8 | r8→r8 | True |
| 19-gemm-MEDIUM-s53-A+G | r11 | REVERT_INCUMBENT | r8→r8 | r8→r8 | True |
| 23-gemm-MEDIUM-s11-A+G | r4 | REVERT_INCUMBENT | r2→r2 | r2→r2 | True |
| 23-gemm-MEDIUM-s11-A+G | r6 | REVERT_INCUMBENT | r2→r2 | r2→r2 | True |
| 23-gemm-MEDIUM-s11-A+G | r9 | REVERT_INCUMBENT | r7→r2 | r2→r2 | False |
| 23-gemm-MEDIUM-s11-A+G | r15 | REVERT_INCUMBENT | r10→r2 | r2→r2 | False |
| 23-gemm-MEDIUM-s11-A+G | r24 | REVERT_INCUMBENT | r17→r17 | r17→r17 | True |
| 23-gemm-MEDIUM-s11-A+G | r26 | REVERT_INCUMBENT | r17→r17 | r17→r17 | True |
| 26-gemm-MEDIUM-s37-A+G | r7 | REVERT_INCUMBENT | r5→r1 | r1→r1 | False |
| 26-gemm-MEDIUM-s37-A+G | r11 | REVERT_INCUMBENT | r1→r1 | r1→r1 | True |
| 26-gemm-MEDIUM-s37-A+G | r12 | REVERT_INCUMBENT | r1→r1 | r1→r1 | True |
| 29-gemm-MEDIUM-s71-A+G | r8 | RESET_ROOT | r5→root | r5→r5 | False |
| 29-gemm-MEDIUM-s71-A+G | r16 | REVERT_INCUMBENT | r14→r5 | r5→r5 | False |
| 29-gemm-MEDIUM-s71-A+G | r22 | REVERT_INCUMBENT | r5→r5 | r5→r5 | True |
| 29-gemm-MEDIUM-s71-A+G | r24 | REVERT_INCUMBENT | r5→r5 | r5→r5 | True |
| 29-gemm-MEDIUM-s71-A+G | r27 | REVERT_INCUMBENT | r5→r5 | r5→r5 | True |

循环的可复核定义：连续四个实际HTTP为“硬拒收→空REVERT→硬拒收→空REVERT”，四步保持同一active。以下不把不同错误或不同DSL伪装成相同动作，也不称有限轨迹为无限死循环。

| run | 连续步号 | 同具体错误原因 | 同receiver/原语族 | 同完整delta | 两次错误动作 |
|---|---|---|---|---|---|
| 23-gemm-MEDIUM-s11-A+G | r3→r4→r5→r6 | False | False | False | [["comp00.Tile2D(@S1.comp00.i,@S1.comp00.j,5,4)"],["comp00.Parallelize(@S1.comp01.k)"]] |
| 23-gemm-MEDIUM-s11-A+G | r23→r24→r25→r26 | False | True | False | [["comp00.Tile2D(@S4.comp00.j.outer,@S4.comp00.j.inner,4,2)"],["comp00.Tile2D(@S4.comp00.i,@S4.comp00.j.outer,10,2)"]] |
| 29-gemm-MEDIUM-s71-A+G | r21→r22→r23→r24 | True | False | False | [["comp00.Unroll(L2,4)"],["comp00.Parallelize(L0)"]] |

共3个四步窗口、12个不同请求，占A+G 228请求的5.26%；其中同具体回执原因1个、同原语族1个、完全同delta 0个。这些窗口含6次空REVERT（占20次空转30.0%）。
另外有三对连续空REVERT：gemm23 r25/r26、3mm53 r8/r9、gemm37 r11/r12。3mm11 r14/r15只有后一条为空，不计入这三对；完整40行表为准。
机制证据：`GroundedController.request` 只反馈上一轮 last_outcome。空REVERT后的下一次请求只显示 REVERT 结果，之前错误的 rejected_deltas/reason 消失；因此状态没变，但错误反馈被控制动作覆盖。此为冻结代码与请求日志直接支持的反馈断点，尚不能单独归因所有循环。

## P1-4：gemm / seed71 冠军状态继承链

### A+G：终验 3.427269×

| 证据 | 父→子 | 当轮delta | 累积完整前缀 | 搜索速度 |
|---|---|---|---|---|
| 29-gemm-MEDIUM-s71-A+G:r1 | root→r1 | comp00.Parallelize(@S0.comp00.i) | comp00.Parallelize(L0) | 1.304497× |
| 29-gemm-MEDIUM-s71-A+G:r2 | r1→r2 | comp00.Unroll(@S1.comp00.j,4) | comp00.Parallelize(L0) + comp00.Unroll(L1,4) | 1.341504× |
| 29-gemm-MEDIUM-s71-A+G:r3 | r2→r3 | comp01.Tile2D(@S2.comp01.k,@S2.comp01.j_0,30,7) | comp00.Parallelize(L0) + comp00.Unroll(L1,4) + comp01.Tile2D(L1,L2,30,7) | 1.467522× |
| 29-gemm-MEDIUM-s71-A+G:r5 | r3→r5 | comp01.Tile2D(@S3.comp01.k.outer,@S3.comp01.j_0.outer,30,7) | comp00.Parallelize(L0) + comp00.Unroll(L1,4) + comp01.Tile2D(L1,L2,30,7) + comp01.Tile2D(L1,L2,30,7) | 3.434915× |

最终选中ELF SHA-256：`6d15d28df997405a3ade3c14ebea2c7febbbef322011750e31f282463f9187b5`。完整独立Finalizer与验证/计时记录沿用归档，本次未执行。

### D+G：终验 3.288872×

| 证据 | 父→子 | 当轮delta | 累积完整前缀 | 搜索速度 |
|---|---|---|---|---|
| 30-gemm-MEDIUM-s71-D+G:r1 | root→r1 | comp00.Parallelize(@S0.comp00.i) | comp00.Parallelize(L0) | 1.312860× |
| 30-gemm-MEDIUM-s71-D+G:r20 | r1→r20 | comp01.Tile2D(@S1.comp01.k,@S1.comp01.j_0,10,10) | comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,10,10) | 3.320906× |
| 30-gemm-MEDIUM-s71-D+G:r24 | r20→r24 | comp00.Unroll(@S8.comp00.j,10) | comp00.Parallelize(L0) + comp01.Tile2D(L1,L2,10,10) + comp00.Unroll(L1,10) | 3.324549× |

最终选中ELF SHA-256：`1e9d877c0c2717a75a9d3b359b6bb380b79bc5c0313a4a82430a09fd30041dc2`。完整独立Finalizer与验证/计时记录沿用归档，本次未执行。

A+G 的跃升发生在r5，对r3已有 Tile2D 的外层角色再次 Tile，r4错误未改变基准；r8 RESET离开冠军后r16又REVERT回r5，最终仍选r5。D+G在r18 STOP关闭当时分支后，r20重新选择旧父r1加Tile到3.321×，r24追加Unroll略增。此处3×跃升的一步依赖已有Parallelize前缀，完整冠军并非单次从root采样。
观察性结论：真实成功路径使用了状态继承；但没有去掉继承的同分布对照，不能宣称G是得到这些机器码的必要条件，也不能由两个事后选中的正例估算普遍成功率。

## P1-5：A+ 与 G 的统一错误口径

将每个HTTP按首个结果互斥分到以下类别。CONFIRMED、未确认测量、控制动作与硬拒收分开；缓存回放的UNCONFIRMED按measurement_status计。

| 类别 | 映射规则 |
|---|---|
| protocol_expression | INVALID_SUBMISSION；PARSE_FAILED/TRUNCATED；STALE_ROLE中未签发/拼错名称；A+词法错误（除并行层级越界） |
| scope_binding | rebind_required（除非相邻轴顺序）；SCOPE_CONFLICT；STALE_ROLE错receiver；批内原生子树重叠；visible/native slot不一致；G3 rebind_required |
| structure_precondition | 并行L2及以上、轴顺序、与已认证操作冲突；A+ parallel_level_out_of_range / tiling非相邻顺序 |
| delta_batch_contract | 批内出现非Parallelize（batch needs proven native parallel scopes） |
| native_illegal | 实际native legality拒绝 |
| native_witness_failure | INVALID_COMPILER_RECEIPT |
| measurement_unconfirmed | 状态或测量回执UNCONFIRMED / NOISY_RETRY_EXHAUSTED；不是语法/作用域失败 |
| control | STOP / REVERT / RESET；不计硬拒收 |
| confirmed | 真实/缓存认可的CONFIRMED结果 |

| kernel / arm | HTTP | protocol_expression | scope_binding | structure_precondition | delta_batch_contract | native_illegal | native_witness_failure | measurement_unconfirmed | control | confirmed |
|---|---|---|---|---|---|---|---|---|---|---|
| gemm/A+ | 89 | 9 | 42 | 1 | 0 | 0 | 0 | 18 | 3 | 16 |
| gemm/A+G | 114 | 31 | 19 | 16 | 0 | 1 | 0 | 2 | 25 | 20 |
| gemm/D+G | 150 | 47 | 21 | 20 | 1 | 1 | 1 | 2 | 5 | 52 |
| 3mm/A+ | 98 | 14 | 17 | 4 | 0 | 4 | 0 | 26 | 3 | 30 |
| 3mm/A+G | 114 | 46 | 4 | 2 | 1 | 2 | 0 | 0 | 21 | 38 |
| 3mm/D+G | 150 | 72 | 10 | 2 | 4 | 2 | 0 | 0 | 5 | 55 |

| 臂 | HTTP | 作用域/绑定 | 协议表达 | 前两项合计 | 全部硬拒收 | 硬拒收/非控制HTTP |
|---|---|---|---|---|---|---|
| A+ | 187 | 59 / 31.55% | 23 / 12.30% | 82 / 43.85% | 91 / 48.66% | 50.28% |
| A+G | 228 | 23 / 10.09% | 77 / 33.77% | 100 / 43.86% | 122 / 53.51% | 67.03% |
| D+G | 300 | 31 / 10.33% | 119 / 39.67% | 150 / 50.00% | 181 / 60.33% | 62.41% |

按每100次HTTP标准化，两个G臂合并：作用域/绑定为54/528=10.23%，相对A+的59/187=31.55%少21.32次；协议表达为196/528=37.12%，相对A+的23/187=12.30%多24.82次；两类合计**净增3.50次/100HTTP**。这不是把20条G run的绝对次数直接减10条A+ run，也不是同一提案重放后的消除数。
原始 rebind_required=60 被拆为59作用域/绑定和1轴顺序；两个G臂并非‘作用域失败为0’，还包含31显式SCOPE_CONFLICT、7错receiver、9重叠批次、5可见/原生槽位不一致和2G3 rebind_required，共54。未签发角色名称另归协议，避免将所有STALE_ROLE笼统算作用域。
G中观测到的表达/批次契约负担为146增量解析失败+34 JSON/控制解析失败+3截断+13未签发/错名角色+6非Parallelize批次限制=202次；其中截断/JSON语法机制也可发生于A+，所以202不是严格的因果‘新增错误’。三臂提案不同、动作长度不同、控制/STOP不同，原始作用域冲突究竟被因果消除了多少不可识别。
G将大量风险截停在G1/G2，保护了已认证状态；但安全拒收与搜索效率是不同指标。此次数据不支持‘G降低总体提案失败率’。

## P1-6：D+G UCB、Q 与预算回放

回放独立转写冻结 `m3_search/selector.py::choose/backpropagate`、`phase2_stage1a/qfix.py::credit_self` 的选择/回传算术；未调用运行器。逐轮使用已封存checkpoint中的record_expansion计数和节点状态，验证候选资格、饱和门限、root补位、重复ELF惩罚、SHA-256 tie-break及实际选择。Q按测量key去重，独立由归档paired_blocks算中位log速度，再校验自评分和祖先回传，300/300轮完全一致。访问次数和骨架统计是归档输入，不冒充它们的独立全状态重演。

评分：mean(Q) + exploration × sqrt(log(1+总尝试)/(1+N_expand+0.5×骨架expansions)) − 0.35×duplicate_hits；重复ELF额外缩小bonus。节点/骨架配额与临时饱和是候选过滤，不应只看最高Q。
对照是固定真实已发生树、边、回执和访问计数，仅去掉credit_self，保留每条边对祖先的回传，重新累计shadow Q。它比较相同前沿上的下一步排名，**不是旧实现的完整反事实运行**；即使第一次选父不同，仍沿用真实后续前沿，所以不能据此估计速度因果增益。

| kernel | seed | 选父/Q一致轮数 | 真实选慢父 | 最长连续慢父 | 移除self同前沿选慢父 | 排名选择变化 |
|---|---|---|---|---|---|---|
| 3mm | 37 | 30/30 | 0 | 0 | 0 | 15 |
| gemm | 23 | 30/30 | 3 | 3 | 18 | 22 |
| 3mm | 71 | 30/30 | 0 | 0 | 16 | 28 |
| 3mm | 11 | 30/30 | 4 | 3 | 19 | 20 |
| 3mm | 53 | 30/30 | 1 | 1 | 11 | 16 |
| 3mm | 23 | 30/30 | 23 | 21 | 27 | 12 |
| gemm | 53 | 30/30 | 6 | 2 | 8 | 3 |
| gemm | 11 | 30/30 | 24 | 24 | 24 | 12 |
| gemm | 37 | 30/30 | 0 | 0 | 0 | 2 |
| gemm | 71 | 30/30 | 2 | 1 | 8 | 17 |

合计300个固定前沿：实际选择已知慢父63次；移除self但保留祖先回传的对照为131次；147次排名赢家不同。修复使68个前沿从慢父改选非慢父，反向0个。这说明自评分修复在选择算术上起作用，同时仍未根治慢链。

慢父定义为已获得CONFIRMED reward<0（搜索速度<1×），不是‘低于当前冠军’。root未经搜索确认时不归慢父。3mm/23 的慢父为23/30，gemm/11为24/30且最终baseline胜出，说明修复未消除死链。相反3mm/53在r1/r2慢链后r3切回root，重新得到两阶段L0；3mm/37也由root分支得到三阶段L0。

具体联动根因（`18-3mm-MEDIUM-s23-D+G`）：r3已得到1.993615×快冠军；r4/r5均为裸L导致INVALID_SUBMISSION，r6为PARSE_FAILED。三轮都消耗扩展，r6后r3的N_expand=3、consecutive_no_gain=3，status仍EXPANDABLE、Q仍为正，但temporarily_saturated=True。r7从root生成约0.500×的慢节点r7，r8即选择该慢节点；当有未饱和节点时，choose的fresh过滤会排除快r3。原始证据：`runs/18-3mm-MEDIUM-s23-D+G/controller/history.jsonl` 第7行、`/snapshot/tree/nodes/r3`；机器可读汇总见slow_chain_mechanism。
因此‘快节点丢失’在该例实际是**协议错误耗尽无进展容忍度，使快节点暂时退出优先候选集合**；不是Q自评分未写入，也不是incumbent被覆盖。修复self-credit只改变评分，不能绕过评分前的候选过滤。此诊断不擅自外推为所有慢链的唯一原因。

| run | 真实父序列 r1→r30 |
|---|---|
| 03-3mm-MEDIUM-s37-D+G | root → r1 → root → r3 → r4 → r4 → r3 → r4 → r3 → r9 → r10 → r9 → r10 → r9 → r10 → r3 → root → r9 → r18 → r18 → r18 → root → r22 → r23 → r1 → r1 → r23 → r22 → r23 → root |
| 05-gemm-MEDIUM-s23-D+G | root → root → root → r3 → r3 → r5 → r5 → r3 → r8 → r5 → r8 → root → r8 → r13 → r13 → r15 → r15 → r15 → r18 → r18 → r18 → r3 → r15 → r23 → r23 → r23 → r26 → r26 → r23 → r8 |
| 08-3mm-MEDIUM-s71-D+G | root → r1 → r2 → r3 → r4 → r5 → r2 → r3 → r8 → r8 → r10 → r4 → r5 → root → r1 → r2 → r16 → r3 → r18 → r18 → r18 → r4 → r5 → r16 → r10 → r3 → r4 → r27 → r27 → r27 |
| 10-3mm-MEDIUM-s11-D+G | root → r1 → r2 → r2 → r2 → r1 → root → r1 → root → r1 → r10 → r10 → r12 → r12 → r14 → r14 → r12 → r14 → r10 → r12 → r10 → r9 → root → r23 → r23 → r25 → r25 → r27 → r22 → r29 |
| 14-3mm-MEDIUM-s53-D+G | root → r1 → root → r3 → r3 → r5 → r6 → r6 → r8 → r9 → r9 → r11 → r9 → r9 → root → r3 → r16 → r8 → root → r19 → r19 → r19 → r16 → r8 → r16 → r8 → r26 → r27 → r27 → r27 |
| 18-3mm-MEDIUM-s23-D+G | root → r1 → root → r3 → r3 → r3 → root → r7 → root → r7 → r10 → r10 → r12 → r12 → r12 → r15 → r15 → r17 → r18 → r18 → r18 → r17 → r1 → r10 → r24 → r25 → r24 → r25 → r24 → r24 |
| 21-gemm-MEDIUM-s53-D+G | root → r1 → r1 → root → r1 → root → r6 → r6 → r6 → root → root → root → r6 → r13 → r14 → r14 → r16 → r16 → r18 → r18 → r18 → r16 → r16 → r13 → r18 → r1 → root → root → r28 → r28 |
| 24-gemm-MEDIUM-s11-D+G | root → root → root → root → root → root → r6 → r7 → r7 → r9 → r10 → r6 → r10 → r7 → r6 → r10 → r7 → r9 → r9 → r19 → r19 → r21 → r22 → r22 → r24 → r25 → r26 → r26 → r26 → r29 |
| 27-gemm-MEDIUM-s37-D+G | root → r1 → root → r1 → r4 → r5 → r5 → root → r1 → r5 → r10 → r10 → r10 → r5 → r1 → r15 → r15 → r15 → r4 → r4 → r4 → root → r10 → r15 → root → root → r26 → r26 → root → root |
| 30-gemm-MEDIUM-s71-D+G | root → r1 → root → r2 → root → root → r2 → r2 → r8 → r9 → r10 → r1 → r9 → r11 → r9 → r9 → r16 → r16 → r1 → r1 → r20 → r21 → r21 → r20 → r24 → r24 → r24 → r21 → r20 → r29 |

### 预算与 STOP 分离

300 vs 228是两个kernel合计；3mm本身是150 vs114（额外36）。逐种子将D+G真实前缀截到同种子A+G的实际HTTP数，读取当时incumbent；不重新发请求，不重新终验截断冠军。以下三个速度列是搜索回执，不冒充独立Finalizer。

| kernel | seed | A+G HTTP | D+G HTTP | A+G搜索冠军 | D+G等HTTP冠军 | D+G全部搜索冠军 | D+G等HTTP节点→最终节点 |
|---|---|---|---|---|---|---|---|
| gemm | 11 | 30 | 30 | 1.3355 | 1.0000 | 1.0000 | root→root |
| gemm | 23 | 28 | 30 | 1.3094 | 1.3143 | 1.3143 | r3→r3 |
| gemm | 37 | 14 | 30 | 1.2961 | 1.3380 | 1.3380 | r10→r10 |
| gemm | 53 | 12 | 30 | 1.3148 | 1.3332 | 1.3332 | r6→r6 |
| gemm | 71 | 30 | 30 | 3.4349 | 3.3245 | 3.3245 | r24→r24 |
| 3mm | 11 | 30 | 30 | 1.9858 | 1.7799 | 1.7799 | r12→r12 |
| 3mm | 23 | 28 | 30 | 1.2759 | 1.9936 | 1.9936 | r3→r3 |
| 3mm | 37 | 14 | 30 | 1.2678 | 4.0181 | 4.0181 | r4→r4 |
| 3mm | 53 | 12 | 30 | 1.2615 | 1.9722 | 1.9722 | r11→r11 |
| 3mm | 71 | 30 | 30 | 2.0017 | 1.8272 | 1.8272 | r27→r27 |

3mm中A+G/A+=0.583564，D+G/A+=0.846656。将D+G相对A+G的最终对数差拆为：等请求数搜索差 0.369199408 + 额外尾部请求带来的搜索更新 0.000000000 + 独立Finalizer与搜索比值差 0.002939728 = 0.372139136。这是恒等式账本分解，不是回归/因果贡献率。
10个种子配对中，D+G等HTTP节点和最终节点完全相同；额外72次请求（3mm36、gemm36）的观测冠军增量均为0。对3mm，优势主要由seed37、23、53在很早的r4、r3、r11得到不同冠军体现，不能解释为额外HTTP尾部救回。
A+G STOP终止整个run；D+G STOP只关闭当前父节点，仍可选其他树节点。固定现有D+G轨迹，以首次STOP作截断的描述性检查如下；这不是把另一控制器部署回放。

| kernel | seed | D首次STOP | 该时搜索冠军 | 最终搜索冠军 | STOP之后增益 |
|---|---|---|---|---|---|
| gemm | 11 | 无 | 1.0000 | 1.0000 | 1.0000× |
| gemm | 23 | 28 | 1.3143 | 1.3143 | 1.0000× |
| gemm | 37 | 8 | 1.3189 | 1.3380 | 1.0144× |
| gemm | 53 | 12 | 1.3332 | 1.3332 | 1.0000× |
| gemm | 71 | 18 | 1.3191 | 3.3245 | 2.5203× |
| 3mm | 11 | 无 | 1.7799 | 1.7799 | 1.0000× |
| 3mm | 23 | 22 | 1.9936 | 1.9936 | 1.0000× |
| 3mm | 37 | 28 | 4.0181 | 4.0181 | 1.0000× |
| 3mm | 53 | 12 | 1.9722 | 1.9722 | 1.0000× |
| 3mm | 71 | 无 | 1.8272 | 1.8272 | 1.0000× |

3mm各轨迹在首次STOP之后没有新增冠军（无STOP轨迹不作假定）；gemm/71则由r18时1.319×在STOP后升至3.325×搜索冠军。STOP差异确实能影响部分轨迹，但不能把gemm案例的收益归给3mm。
树选父自身的独立贡献比例：**不可识别**。等请求截断剔除了已发生的多请求尾部收益，却仍混有不同父状态、随机模型回复、prompt上下文、此前REVERT/RESET和STOP分支处理。固定前沿排名对照可验证修复机制发挥作用，但不能把剩余100%都归给UCB。

## 统计与推断审查（11/11）

| 风险 | 处理/限制 |
|---|---|
| Simpson悖论 | 按kernel/seed分层，gemm与3mm不合并宣称统一性能提升。 |
| 生态谬误 | 总体错误率不推断每个提案的可修复或收益。 |
| Berkson选择偏差 | 审计全部30 runs/715提案；两个正例为指定事后案例，不估计成功概率。 |
| 碰撞变量偏差 | 等STOP长度截断是描述性条件化，非随机控制。 |
| 忽视基率 | 同时给计数、全部HTTP和非控制HTTP分母。 |
| 均值回归 | 搜索冠军与独立Finalizer分列，不将事后冠军外推。 |
| 幸存者偏差 | 包含失败、UNCONFIRMED、baseline冠军和提前STOP。 |
| 多重搜索效应 | 不对挑选的seed71作显著性声称。 |
| 分析自由度 | 本分类为事后明确规则，JSON暴露每条分组；不冒充预注册检验。 |
| 相关当因果 | 机械映射、预算截断、固定前沿UCB均非干预实验。 |
| 逆向因果 | 时间顺序有日志证明；路径差异与性能关系仍不可分离成因果比例。 |

## 只读完整性与复现

原始tar.gz SHA-256：`cd850fa1f363dc0d8a182f53bac85a01059526a8dcd9f06444fe9a5950a03ef3`；读取前后均一致。
解包目录逐文件核验 `2786` 项、`1080870460` 字节，读取前后均匹配封存inventory。Inventory SHA-256：`a11bbe8f5bb1a7b8ce3eb02c0ef39679407d9c4481205fff0d0b369c85646d96`。
accepted-source.tar 中 `41` 个源文件逐字节匹配eed7d67 Git对象及当前HEAD对象；`9111` 个已跟踪本地文件读取前后哈希一致，git diff HEAD为空。没有修改G/M3/Controller、Prompt或冻结清单。
没有连接云主机，没有调用LLM、编译、原生合法性、数值验对或测速；本文‘回放’仅指JSON日志与选择评分的离线算术核对。没有新实验结果。
分析脚本SHA-256：`bbd99cb0b6958dc32cab14bcbd233e620c3cdb985da12f3d206d0f6498518fc3`。输出仅此报告、同名JSON及 `scripts/postmortem_stage2a.py`。

在仓库根目录复算并只读比较已生成报告：

```powershell
python -B m3m4-sandbox/scripts/postmortem_stage2a.py --root "C:/Users/2025111355/Downloads/CP2A-eed7d67" --archive "C:/Users/2025111355/Downloads/ComPilot-Stage2A-eed7d67-20261202/compilot-stage2a-eed7d67-20261202.tar.gz" --check
```

默认禁止覆盖既有报告；初次生成不加--check；仅显式--replace可覆盖这两个新增分析输出。脚本不导入任何实验模块，Git仅用于读取对象和检查差异。
