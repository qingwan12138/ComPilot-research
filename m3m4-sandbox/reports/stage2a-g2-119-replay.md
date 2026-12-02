# Stage 2A：119 条角色写法提案的只读离线 G2 重放

冻结输入基线 `62ff655f15b7ba427270fea9f510526e2b7f47d7`；原始实验 `eed7d676a7389a9d9dce68df4ed4f1096a864c33`。基线标识输入版本，不要求当前 HEAD 等于该提交。仅重放封存证据；没有新模型请求、G3 调用、原生编译、数值验对或测速。

## 六层漏斗（按提案计数，层层包含）

| 层 | 条件 | 数量 |
|---|---|---:|
| 1 | 角色写法可唯一机械映射 | 119 |
| 2 | 全部单动作 G2 通过（含作用域、结构、参数前置条件） | 98 |
| 3 | 完整冻结解析器通过，含批次独立性 | 90 |
| 4 | 同一 run 全历史未见的完整有序 DSL 调度 | 77 |
| 5 | 上一层中可补齐 3mm 三阶段 L0 声明前缀 | 10 |
| 6 | 上一层的原生状态/性能仍为 UNKNOWN | 10 |

冻结 `resolve_delta` 将作用域与单动作结构/参数检查放在同一路径中，不能声称存在额外独立的‘仅作用域’通过率。第三层重新调用原版 `_resolve_external`，进一步执行 `_scope_footprint` / `_independent`；单动作前置条件已计入第二层。拒绝后下游记 NOT_REACHED。

| 工作负载/实验臂 | 可映射 | G2 | 批次/前置条件 | 历史未见 | 三阶段补齐 | 补齐原生 UNKNOWN |
|---|---:|---:|---:|---:|---:|---:|
| gemm/A+G | 16 | 11 | 11 | 9 | 0 | 0 |
| gemm/D+G | 21 | 13 | 12 | 10 | 0 | 0 |
| 3mm/A+G | 32 | 28 | 23 | 18 | 7 | 7 |
| 3mm/D+G | 50 | 46 | 44 | 40 | 3 | 3 |

## 拒收原因与真实检查顺序

| 检查层 | 拒收码 | 原因原文 | 条数 |
|---|---|---|---:|
| batch_preconditions | BATCH_NOT_INDEPENDENT | batch needs proven native parallel scopes | 2 |
| batch_preconditions | BATCH_NOT_INDEPENDENT | parallel actions overlap in computations or native loop ancestry | 6 |
| g2 | SCOPE_CONFLICT | Tile2D: C_out does not share the requested iterator on L1 | 1 |
| g2 | STRUCTURE_CONFLICT | comp00.Parallelize selected L4; Parallelize supports only L0 or L1. The role's level is shown in SCOPE_GROUPS; the state is unchanged. | 1 |
| g2 | STRUCTURE_CONFLICT | conflicts with a previously certified operation | 18 |
| g2 | STRUCTURE_CONFLICT | visible loop differs from native schedule slot | 1 |

逐动作结果（后续未到达不伪造通过）：`{"NOT_REACHED":6,"PASS":132,"REJECT":21}`。

## 去重、时间边界与 UNKNOWN

通过完整 G2 的 90 条中，13 条与本 run 历史生成调度相同；77 条全历史未见，折合 75 个不同的 (run, 完整调度)。全部通过项去除反事实提案间重复后为 88 个调度。
若只看提案当时已有历史，未见数为 87；其中 10 条仅与未来日志重复。未来匹配只用于封存归档去重，绝不作为当时已知证据。

身份口径是有序、完整、由冻结 Action.render 生成的 DSL，包含继承前缀。历史索引覆盖 tree.attempts.proposal、已签发 states、certificates 和真实原生批次已访问的中间完整前缀；不把原来在 G2 拒绝的模型文本当作已生成候选。不会把 comp00/comp01 等可能等价的接收者、动作重排或重复 Parallelize 擅自合并成原生等价调度。所以‘未见’指精确 DSL 身份未见，不代表语义创新或可获性能收益。

反事实原生转换 UNKNOWN：全部通过项 80/90，历史未见项 77/77；即便仅问完整调度是否存在历史原生结论，仍有 77 条 UNKNOWN。JSON 分开记录 historical_schedule_statuses、历史 state_id、相同 base+schedule 的证书与 counterfactual_transition。历史证书和回执不能冒充本次离线生成了新状态。所有反事实性能均为 UNKNOWN；不推测加速比。

## 3mm 三阶段 L0 补齐机会

所有完整 G2 通过项中有 10 条从不足三阶段补齐到三阶段；其中 10 条历史未见，折合 10 个不同调度。
这 10 条不能全部解读成干净的三次并行调度：按完整操作序列逐条分类，仅三次 L0 Parallelize 为 2 条，三次 L0 加 Reverse 为 2 条，其余混有 L1 并行、重复操作或 Tile/Unroll 的为 6 条。后者只算声明前缀覆盖机会，不声称保留了三个原生有效 L0 并行循环。
AB/CD/E 的历史覆盖来自认证回执 affected_computations 与 bindings.level；新增覆盖来自冻结 G2 Action.affected/levels。按 AB_init+AB、CD_init+CD、E_init+E 三组原生所有者核对，允许对应 comp00/01、comp02/03、comp04/05 的真实共享作用域。这里只确认 L0 并行操作的完整前缀机会；既有 L1 并行、其他变换及后续原生合法性仍可能影响结果。

| 提案 | 基状态 | 原有 L0 | 新增 L0 | 历史去重 | 原生状态 |
|---|---|---|---|---|---|
| 02-3mm-MEDIUM-s37-A+G:r13 | S5 / r10 | AB | CD,E | HISTORICALLY_UNSEEN | UNKNOWN |
| 08-3mm-MEDIUM-s71-D+G:r28 | S13 / r27 | AB,E | CD | HISTORICALLY_UNSEEN | UNKNOWN |
| 12-3mm-MEDIUM-s11-A+G:r17 | S6 / r16 | AB,CD | E | HISTORICALLY_UNSEEN | UNKNOWN |
| 12-3mm-MEDIUM-s11-A+G:r20 | S7 / r19 | AB,CD | E | HISTORICALLY_UNSEEN | UNKNOWN |
| 12-3mm-MEDIUM-s11-A+G:r21 | S7 / r19 | AB,CD | E | HISTORICALLY_UNSEEN | UNKNOWN |
| 12-3mm-MEDIUM-s11-A+G:r29 | S7 / r19 | AB,CD | AB,CD,E | HISTORICALLY_UNSEEN | UNKNOWN |
| 14-3mm-MEDIUM-s53-D+G:r10 | S7 / r9 | AB,CD | AB,CD,E | HISTORICALLY_UNSEEN | UNKNOWN |
| 16-3mm-MEDIUM-s23-A+G:r8 | S3 / r7 | AB | AB,CD,E | HISTORICALLY_UNSEEN | UNKNOWN |
| 16-3mm-MEDIUM-s23-A+G:r27 | S7 / r24 | AB | CD,E | HISTORICALLY_UNSEEN | UNKNOWN |
| 18-3mm-MEDIUM-s23-D+G:r5 | S2 / r3 | AB,CD | E | HISTORICALLY_UNSEEN | UNKNOWN |

十条机会的完整操作序列如下；没有删除任何继承操作或批次成员。

| 提案 | 完整调度 |
|---|---|
| 02-3mm-MEDIUM-s37-A+G:r13 | `comp00.Parallelize(L0) + comp00.Reverse(L1) + comp02.Parallelize(L0) + comp04.Parallelize(L0)` |
| 08-3mm-MEDIUM-s71-D+G:r28 | `comp00.Parallelize(L0) + comp04.Parallelize(L0) + comp00.Tile2D(L0,L1,4,8) + comp01.Tile2D(L0,L1,4,8) + comp01.Unroll(L6,2) + comp02.Parallelize(L0)` |
| 12-3mm-MEDIUM-s11-A+G:r17 | `comp01.Parallelize(L0) + comp03.Parallelize(L0) + comp04.Parallelize(L0)` |
| 12-3mm-MEDIUM-s11-A+G:r20 | `comp01.Parallelize(L0) + comp03.Parallelize(L0) + comp01.Parallelize(L1) + comp01.Parallelize(L1) + comp03.Parallelize(L1) + comp05.Parallelize(L0)` |
| 12-3mm-MEDIUM-s11-A+G:r21 | `comp01.Parallelize(L0) + comp03.Parallelize(L0) + comp01.Parallelize(L1) + comp05.Parallelize(L0)` |
| 12-3mm-MEDIUM-s11-A+G:r29 | `comp01.Parallelize(L0) + comp03.Parallelize(L0) + comp01.Parallelize(L1) + comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0)` |
| 14-3mm-MEDIUM-s53-D+G:r10 | `comp00.Parallelize(L0) + comp03.Parallelize(L0) + comp00.Parallelize(L0) + comp00.Parallelize(L0) + comp00.Parallelize(L0) + comp03.Tile2D(L0,L1,8,10) + comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0)` |
| 16-3mm-MEDIUM-s23-A+G:r8 | `comp00.Parallelize(L0) + comp00.Parallelize(L1) + comp01.Parallelize(L0) + comp03.Parallelize(L0) + comp05.Parallelize(L0)` |
| 16-3mm-MEDIUM-s23-A+G:r27 | `comp00.Parallelize(L0) + comp00.Reverse(L1) + comp02.Parallelize(L0) + comp04.Parallelize(L0)` |
| 18-3mm-MEDIUM-s23-D+G:r5 | `comp00.Parallelize(L0) + comp02.Parallelize(L0) + comp04.Parallelize(L0)` |

### 指定案例：12-3mm-MEDIUM-s11-A+G:r17

精确基状态 `state-4b03caecbbbb2cd9a2e464a2d7773f2cf3d86ab6ee51754b4c6948d2f2ddd8a7`，轮前 journal 第 17 行；公开编号 S6，内部 version=2（两者不能混用）。
继承前缀：`comp01.Parallelize(L0) + comp03.Parallelize(L0)`。
原始回复：`{"base_state_id":"S6","control":"APPLY_DELTA","deltas":["comp04.Parallelize(L0)"],"state_version":6}`。
仅替换角色后的增量：`comp04.Parallelize(@S6.comp04.i_1)`。
G2=PASS，批次/前置条件=PASS；去重=HISTORICALLY_UNSEEN；原生状态=UNKNOWN，性能 UNKNOWN。

### 指定案例：02-3mm-MEDIUM-s37-A+G:r13

精确基状态 `state-d0fb4abb47f017535bb483c7df1fbbe57a88a72a5b4dd28c8b620c1e4005f610`，轮前 journal 第 13 行；公开编号 S5，内部 version=2（两者不能混用）。
继承前缀：`comp00.Parallelize(L0) + comp00.Reverse(L1)`。
原始回复：`{"base_state_id":"S5","control":"APPLY_DELTA","deltas":["comp02.Parallelize(L0)","comp04.Parallelize(L0)"],"state_version":5}`。
仅替换角色后的增量：`comp02.Parallelize(@S5.comp02.l_1) + comp04.Parallelize(@S5.comp04.i_1)`。
G2=PASS，批次/前置条件=PASS；去重=HISTORICALLY_UNSEEN；原生状态=UNKNOWN，性能 UNKNOWN。

## 精确恢复与安全边界

每条从原始 history.jsonl 的轮前 snapshot 恢复被选父节点，校验封印 SHA-256、完整历史、State.from_dict 的状态身份、原始 parent_state_id、双向短 ID 分配表、当轮完整 prompt_contract（含角色表与循环树）。119 条原始 INVALID_SUBMISSION 均用冻结 G2 原样复现后才机械映射。D+G 使用被选父节点，不以 active 或最终 incumbent 替代。

机械映射仅处理轴参数位置的裸 L<n> 或精确同名裸角色，要求当轮 receiver+level/精确名称唯一；保留现有显式 @role 并核对其确实已签发。旧状态、跨 receiver、缺层级、歧义、未知原语和错误元数均不补救。替换仅改 token 字节范围，参数、批次顺序、成员及其他空白保持原样。内置 11 项检查覆盖旧角色、歧义、层级缺失、因素不变、跨 receiver 等边界。

只导入已核验的纯 Python G2 路径；vg.py 对冻结 binding/ownership 的 Python 函数做 AST 装载，未装载原生运行时。审计钩子拒绝网络、子进程、动态原生库和非报告写入；调用监视器拒绝 Engine.apply、FrozenBinder、_certified_tree。Git 只读核验在导入前完成，无远程命令。

## 完整性与复现

原始 tar.gz SHA-256：`cd850fa1f363dc0d8a182f53bac85a01059526a8dcd9f06444fe9a5950a03ef3`。
inventory SHA-256：`a11bbe8f5bb1a7b8ce3eb02c0ef39679407d9c4481205fff0d0b369c85646d96`。
输入 postmortem JSON SHA-256：`5f31e253d5bd5c78596ec0835025ee3579905550c90b5afa25e2809a8e147ebd`。
归档前后全量 2786 文件散列一致；52 个固定输入文件核验通过：41 个 accepted-source 文件、8 个前序审计文件和 3 个纯 Python 依赖。accepted-source 与依赖核对 eed7d67/62ff655 的 Git blob，前序审计文件核对 62ff655；当前 HEAD 中的对应 blob 和实际工作区内容也必须相符（文本允许 Git 的 CRLF 换行转换）。运行前后仍核验所有已跟踪文件的实际字节，但不把会随审计提交变化的文件集合或报告自身哈希写入报告。

Stage 2B.0 修复了 HEAD 锁死、已跟踪报告自引用和本地绝对路径进入产物的问题。仅本脚本与两份输出报告允许修改；旧 postmortem、冻结实现和原始归档保持不变。未触发 Stage 2B.1。

```powershell
python -B m3m4-sandbox/scripts/replay_g2_119_offline.py --replace
python -B m3m4-sandbox/scripts/replay_g2_119_offline.py --check
python -B m3m4-sandbox/scripts/replay_g2_119_offline.py --root ./moved/evidence --archive ./moved/sealed.tar.gz --check
python -B m3m4-sandbox/scripts/replay_g2_119_offline.py --self-test
```

默认输入位置相对于仓库上级目录；也可显式传 --root / --archive。输出仅登记相对证据路径、逻辑输入参数名和指纹，不保存运行机器的实际路径或当前 HEAD。路径搬迁、压缩包重命名或新增审计提交不改变报告字节。已有报告默认拒绝覆盖；--replace 显式更新两份报告，--check 只在内存重算并比较字节。

## 119 条逐提案审计索引

JSON proposals 保存每条原始请求/回复、原始文件指针/散列、轮前 journal 行号/封印、完整 ID、角色替换、逐动作 G2 判定、批次判定、历史匹配及 UNKNOWN；base_states 保存复原循环树与已签发角色表，完整 native receipt 通过归档路径/指针与散列引用。

| 提案 | 基状态 | G2 | 批次/前置条件 | 去重 | 三阶段补齐 |
|---|---|---|---|---|---|
| 02-3mm-MEDIUM-s37-A+G:r2 | S1 / r1 | PASS | PASS | DUPLICATE | — |
| 02-3mm-MEDIUM-s37-A+G:r5 | S3 / r4 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 02-3mm-MEDIUM-s37-A+G:r6 | S3 / r4 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 02-3mm-MEDIUM-s37-A+G:r7 | S3 / r4 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 02-3mm-MEDIUM-s37-A+G:r13 | S5 / r10 | PASS | PASS | HISTORICALLY_UNSEEN | 是 |
| 03-3mm-MEDIUM-s37-D+G:r2 | S1 / r1 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 03-3mm-MEDIUM-s37-D+G:r5 | S3 / r4 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 03-3mm-MEDIUM-s37-D+G:r6 | S3 / r4 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 03-3mm-MEDIUM-s37-D+G:r7 | S2 / r3 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 03-3mm-MEDIUM-s37-D+G:r11 | S5 / r10 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 03-3mm-MEDIUM-s37-D+G:r12 | S4 / r9 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 03-3mm-MEDIUM-s37-D+G:r13 | S5 / r10 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 03-3mm-MEDIUM-s37-D+G:r15 | S5 / r10 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 03-3mm-MEDIUM-s37-D+G:r24 | S8 / r23 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 03-3mm-MEDIUM-s37-D+G:r27 | S8 / r23 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 03-3mm-MEDIUM-s37-D+G:r29 | S8 / r23 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 04-gemm-MEDIUM-s23-A+G:r16 | S2 / r15 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 04-gemm-MEDIUM-s23-A+G:r17 | S2 / r15 | PASS | PASS | DUPLICATE | — |
| 04-gemm-MEDIUM-s23-A+G:r21 | S4 / r19 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 05-gemm-MEDIUM-s23-D+G:r9 | S3 / r8 | PASS | PASS | DUPLICATE | — |
| 05-gemm-MEDIUM-s23-D+G:r16 | S6 / r15 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 07-3mm-MEDIUM-s71-A+G:r6 | S3 / r5 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 07-3mm-MEDIUM-s71-A+G:r14 | S5 / r13 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 07-3mm-MEDIUM-s71-A+G:r22 | S9 / r21 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 07-3mm-MEDIUM-s71-A+G:r23 | S9 / r21 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 07-3mm-MEDIUM-s71-A+G:r25 | S10 / r24 | PASS | BATCH_NOT_INDEPENDENT | NOT_REACHED | — |
| 07-3mm-MEDIUM-s71-A+G:r26 | S10 / r24 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 07-3mm-MEDIUM-s71-A+G:r29 | S5 / r13 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 08-3mm-MEDIUM-s71-D+G:r6 | S5 / r5 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 08-3mm-MEDIUM-s71-D+G:r9 | S6 / r8 | PASS | PASS | DUPLICATE | — |
| 08-3mm-MEDIUM-s71-D+G:r11 | S7 / r10 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 08-3mm-MEDIUM-s71-D+G:r13 | S5 / r5 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 08-3mm-MEDIUM-s71-D+G:r17 | S10 / r16 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 08-3mm-MEDIUM-s71-D+G:r21 | S11 / r18 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 08-3mm-MEDIUM-s71-D+G:r22 | S4 / r4 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 08-3mm-MEDIUM-s71-D+G:r23 | S5 / r5 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 08-3mm-MEDIUM-s71-D+G:r28 | S13 / r27 | PASS | PASS | HISTORICALLY_UNSEEN | 是 |
| 10-3mm-MEDIUM-s11-D+G:r4 | S2 / r2 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 10-3mm-MEDIUM-s11-D+G:r6 | S1 / r1 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 10-3mm-MEDIUM-s11-D+G:r8 | S1 / r1 | PASS | PASS | DUPLICATE | — |
| 10-3mm-MEDIUM-s11-D+G:r11 | S4 / r10 | PASS | PASS | DUPLICATE | — |
| 10-3mm-MEDIUM-s11-D+G:r15 | S6 / r14 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 10-3mm-MEDIUM-s11-D+G:r16 | S6 / r14 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 10-3mm-MEDIUM-s11-D+G:r19 | S4 / r10 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 10-3mm-MEDIUM-s11-D+G:r20 | S5 / r12 | PASS | BATCH_NOT_INDEPENDENT | NOT_REACHED | — |
| 10-3mm-MEDIUM-s11-D+G:r24 | S8 / r23 | PASS | BATCH_NOT_INDEPENDENT | NOT_REACHED | — |
| 10-3mm-MEDIUM-s11-D+G:r26 | S9 / r25 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 12-3mm-MEDIUM-s11-A+G:r2 | S1 / r1 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 12-3mm-MEDIUM-s11-A+G:r5 | S2 / r4 | PASS | BATCH_NOT_INDEPENDENT | NOT_REACHED | — |
| 12-3mm-MEDIUM-s11-A+G:r11 | S4 / r10 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 12-3mm-MEDIUM-s11-A+G:r17 | S6 / r16 | PASS | PASS | HISTORICALLY_UNSEEN | 是 |
| 12-3mm-MEDIUM-s11-A+G:r20 | S7 / r19 | PASS | PASS | HISTORICALLY_UNSEEN | 是 |
| 12-3mm-MEDIUM-s11-A+G:r21 | S7 / r19 | PASS | PASS | HISTORICALLY_UNSEEN | 是 |
| 12-3mm-MEDIUM-s11-A+G:r25 | S8 / r24 | PASS | BATCH_NOT_INDEPENDENT | NOT_REACHED | — |
| 12-3mm-MEDIUM-s11-A+G:r28 | S7 / r19 | PASS | PASS | DUPLICATE | — |
| 12-3mm-MEDIUM-s11-A+G:r29 | S7 / r19 | PASS | PASS | HISTORICALLY_UNSEEN | 是 |
| 13-3mm-MEDIUM-s53-A+G:r3 | S2 / r2 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 13-3mm-MEDIUM-s53-A+G:r7 | S3 / r6 | PASS | PASS | DUPLICATE | — |
| 14-3mm-MEDIUM-s53-D+G:r7 | S5 / r6 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 14-3mm-MEDIUM-s53-D+G:r10 | S7 / r9 | PASS | PASS | HISTORICALLY_UNSEEN | 是 |
| 14-3mm-MEDIUM-s53-D+G:r13 | S7 / r9 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 14-3mm-MEDIUM-s53-D+G:r14 | S7 / r9 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 14-3mm-MEDIUM-s53-D+G:r17 | S9 / r16 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 14-3mm-MEDIUM-s53-D+G:r18 | S6 / r8 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 14-3mm-MEDIUM-s53-D+G:r28 | S12 / r27 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 14-3mm-MEDIUM-s53-D+G:r29 | S12 / r27 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 16-3mm-MEDIUM-s23-A+G:r5 | S2 / r4 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 16-3mm-MEDIUM-s23-A+G:r8 | S3 / r7 | PASS | PASS | HISTORICALLY_UNSEEN | 是 |
| 16-3mm-MEDIUM-s23-A+G:r12 | S4 / r9 | PASS | BATCH_NOT_INDEPENDENT | NOT_REACHED | — |
| 16-3mm-MEDIUM-s23-A+G:r13 | S4 / r9 | PASS | BATCH_NOT_INDEPENDENT | NOT_REACHED | — |
| 16-3mm-MEDIUM-s23-A+G:r16 | S3 / r7 | PASS | PASS | DUPLICATE | — |
| 16-3mm-MEDIUM-s23-A+G:r17 | S3 / r7 | PASS | PASS | DUPLICATE | — |
| 16-3mm-MEDIUM-s23-A+G:r20 | S6 / r19 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 16-3mm-MEDIUM-s23-A+G:r21 | S6 / r19 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 16-3mm-MEDIUM-s23-A+G:r27 | S7 / r24 | PASS | PASS | HISTORICALLY_UNSEEN | 是 |
| 18-3mm-MEDIUM-s23-D+G:r2 | S1 / r1 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 18-3mm-MEDIUM-s23-D+G:r4 | S2 / r3 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 18-3mm-MEDIUM-s23-D+G:r5 | S2 / r3 | PASS | PASS | HISTORICALLY_UNSEEN | 是 |
| 18-3mm-MEDIUM-s23-D+G:r8 | S3 / r7 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 18-3mm-MEDIUM-s23-D+G:r11 | S4 / r10 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 18-3mm-MEDIUM-s23-D+G:r13 | S5 / r12 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 18-3mm-MEDIUM-s23-D+G:r14 | S5 / r12 | PASS | PASS | DUPLICATE | — |
| 18-3mm-MEDIUM-s23-D+G:r16 | S6 / r15 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 18-3mm-MEDIUM-s23-D+G:r19 | S8 / r18 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 18-3mm-MEDIUM-s23-D+G:r21 | S8 / r18 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 18-3mm-MEDIUM-s23-D+G:r29 | S9 / r24 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 18-3mm-MEDIUM-s23-D+G:r30 | S9 / r24 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 19-gemm-MEDIUM-s53-A+G:r2 | S1 / r1 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 21-gemm-MEDIUM-s53-D+G:r2 | S1 / r1 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 21-gemm-MEDIUM-s53-D+G:r7 | S2 / r6 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 21-gemm-MEDIUM-s53-D+G:r15 | S4 / r14 | PASS | PASS | DUPLICATE | — |
| 21-gemm-MEDIUM-s53-D+G:r29 | S7 / r28 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 23-gemm-MEDIUM-s11-A+G:r8 | S2 / r7 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 23-gemm-MEDIUM-s11-A+G:r11 | S3 / r10 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 23-gemm-MEDIUM-s11-A+G:r20 | S4 / r17 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 23-gemm-MEDIUM-s11-A+G:r28 | S4 / r17 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 23-gemm-MEDIUM-s11-A+G:r29 | S4 / r17 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 24-gemm-MEDIUM-s11-D+G:r8 | S2 / r7 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 24-gemm-MEDIUM-s11-D+G:r11 | S4 / r10 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 24-gemm-MEDIUM-s11-D+G:r20 | S6 / r19 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 26-gemm-MEDIUM-s37-A+G:r2 | S1 / r1 | PASS | PASS | DUPLICATE | — |
| 26-gemm-MEDIUM-s37-A+G:r8 | S1 / r1 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 27-gemm-MEDIUM-s37-D+G:r2 | S1 / r1 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 27-gemm-MEDIUM-s37-D+G:r7 | S3 / r5 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 27-gemm-MEDIUM-s37-D+G:r12 | S4 / r10 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 27-gemm-MEDIUM-s37-D+G:r14 | S3 / r5 | SCOPE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 27-gemm-MEDIUM-s37-D+G:r16 | S5 / r15 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 27-gemm-MEDIUM-s37-D+G:r17 | S5 / r15 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 27-gemm-MEDIUM-s37-D+G:r19 | S2 / r4 | PASS | BATCH_NOT_INDEPENDENT | NOT_REACHED | — |
| 27-gemm-MEDIUM-s37-D+G:r23 | S4 / r10 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 27-gemm-MEDIUM-s37-D+G:r24 | S5 / r15 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 29-gemm-MEDIUM-s71-A+G:r4 | S3 / r3 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 29-gemm-MEDIUM-s71-A+G:r11 | S5 / r10 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 29-gemm-MEDIUM-s71-A+G:r21 | S4 / r5 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 29-gemm-MEDIUM-s71-A+G:r23 | S4 / r5 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 29-gemm-MEDIUM-s71-A+G:r29 | S4 / r5 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 30-gemm-MEDIUM-s71-D+G:r22 | S9 / r21 | PASS | PASS | HISTORICALLY_UNSEEN | — |
| 30-gemm-MEDIUM-s71-D+G:r26 | S10 / r24 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
| 30-gemm-MEDIUM-s71-D+G:r30 | S11 / r29 | STRUCTURE_CONFLICT | NOT_REACHED | NOT_REACHED | — |
