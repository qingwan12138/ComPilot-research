# R3.1C 实际 wire 反馈与角色审计

仅依据归档 events.jsonl；行号从 1 起。POST_FINISHED.receipt.raw_request 是本审计的实际发送内容来源，并逐轮与 POST_STARTED.prepared.payload 比较。

## ATAX / Jacobi：反馈可见性及缺项

核心结论：模型重复请求发生时，先前回退/拒绝与严重退化反馈实际可见，不能归因为反馈完全未发送；但不能称“反馈全量完整”。duplicate_facts 始终为空；重复结果未携带原测量关联；confirmation/noise 为 UNKNOWN；保留状态只是摘要，未提供被拒候选的完整状态。

### atax

来源：`r31c-remaining-s102-20261205/atax/events.jsonl`。

- r2：实际 wire 第 25 行，prepared 第 24 行；内容一致=True。
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.feedback.retained_states` = `[{"state_id": "S0", "speedup": 1.0, "classification": "root"}, {"state_id": "S1", "speedup": 0.3806800240695395, "classification": "severe_degradation"}]`
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.history.recent_rejections` 按序状态/候选 = `[["CONFIRMED", [1]]]`。具体 response、reason、cohort_outcomes 全摘录见 JSON。
  - `$.receipt.raw_request.messages[1].content::JSON.last_outcome` = `{"base_state_id": "S0", "status": "CONFIRMED", "new_state_id": "S1", "transition_status": "CERTIFIED", "reason": "SEVERE_RETAINED", "rolled_back": false, "performance": {"status": "CONFIRMED", "baseline_ms": 0.066996, "candidate_ms": 0.167847, "speedup": 0.3806800240695395}}`
  - `$.receipt.response` = `{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Parallelize(@S0.comp00.j_0)"]}`

- r3：实际 wire 第 34 行，prepared 第 33 行；内容一致=True。
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.feedback.retained_states` = `[{"state_id": "S0", "speedup": 1.0, "classification": "root"}, {"state_id": "S1", "speedup": 0.3806800240695395, "classification": "severe_degradation"}]`
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.history.recent_rejections` 按序状态/候选 = `[["CONFIRMED", [1]], ["CERTIFIED_DUPLICATE", [2]]]`。具体 response、reason、cohort_outcomes 全摘录见 JSON。
  - `$.receipt.raw_request.messages[1].content::JSON.last_outcome` = `{"base_state_id": "S0", "status": "CERTIFIED_DUPLICATE", "new_state_id": "S2", "transition_status": "CERTIFIED", "rolled_back": false}`
  - `$.receipt.response` = `{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Parallelize(@S0.comp00.j_0)"]}`

- r4：实际 wire 第 43 行，prepared 第 42 行；内容一致=True。
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.feedback.retained_states` = `[{"state_id": "S0", "speedup": 1.0, "classification": "root"}, {"state_id": "S1", "speedup": 0.3806800240695395, "classification": "severe_degradation"}]`
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.history.recent_rejections` 按序状态/候选 = `[["CONFIRMED", [1]], ["CERTIFIED_DUPLICATE", [2]], ["CERTIFIED_DUPLICATE", [3]]]`。具体 response、reason、cohort_outcomes 全摘录见 JSON。
  - `$.receipt.raw_request.messages[1].content::JSON.last_outcome` = `{"base_state_id": "S0", "status": "CERTIFIED_DUPLICATE", "new_state_id": "S3", "transition_status": "CERTIFIED", "rolled_back": false}`
  - `$.receipt.response` = `{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Parallelize(@S0.comp00.j_0)"]}`

- r5：实际 wire 第 52 行，prepared 第 51 行；内容一致=True。
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.feedback.retained_states` = `[{"state_id": "S0", "speedup": 1.0, "classification": "root"}, {"state_id": "S1", "speedup": 0.3806800240695395, "classification": "severe_degradation"}]`
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.history.recent_rejections` 按序状态/候选 = `[["CONFIRMED", [1]], ["CERTIFIED_DUPLICATE", [2]], ["CERTIFIED_DUPLICATE", [3]], ["CERTIFIED_DUPLICATE", [4]]]`。具体 response、reason、cohort_outcomes 全摘录见 JSON。
  - `$.receipt.raw_request.messages[1].content::JSON.last_outcome` = `{"base_state_id": "S0", "status": "CERTIFIED_DUPLICATE", "new_state_id": "S4", "transition_status": "CERTIFIED", "rolled_back": false}`
  - `$.receipt.response` = `{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Parallelize(@S0.comp00.j_0)"]}`

- r6：实际 wire 第 61 行，prepared 第 60 行；内容一致=True。
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.feedback.retained_states` = `[{"state_id": "S0", "speedup": 1.0, "classification": "root"}, {"state_id": "S1", "speedup": 0.3806800240695395, "classification": "severe_degradation"}]`
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.history.recent_rejections` 按序状态/候选 = `[["CONFIRMED", [1]], ["CERTIFIED_DUPLICATE", [2]], ["CERTIFIED_DUPLICATE", [3]], ["CERTIFIED_DUPLICATE", [4]], ["CERTIFIED_DUPLICATE", [5]]]`。具体 response、reason、cohort_outcomes 全摘录见 JSON。
  - `$.receipt.raw_request.messages[1].content::JSON.last_outcome` = `{"base_state_id": "S0", "status": "CERTIFIED_DUPLICATE", "new_state_id": "S5", "transition_status": "CERTIFIED", "rolled_back": false}`
  - `$.receipt.response` = `{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Parallelize(@S0.comp00.j_0)"]}`

### jacobi-2d

来源：`r31c-remaining-s102-20261205/jacobi-2d/events.jsonl`。

- r2：实际 wire 第 16 行，prepared 第 15 行；内容一致=True。
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.feedback.retained_states` = `[{"state_id": "S0", "speedup": 1.0, "classification": "root"}]`
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.history.recent_rejections` 按序状态/候选 = `[["CERTIFICATION_REJECTED", [1]]]`。具体 response、reason、cohort_outcomes 全摘录见 JSON。
  - `$.receipt.raw_request.messages[1].content::JSON.last_outcome` = `{"base_state_id": "S0", "status": "CERTIFICATION_REJECTED", "transition_status": "CERTIFICATION_REJECTED", "reason": "illegal at action 1 comp00.Parallelize(L0): ValueError: native legality rejected this prefix\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"B_comp\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}…", "rolled_back": true, "rejected_deltas": ["comp00.Parallelize(@S0.comp00.t)"], "last_action": "comp00.Parallelize(L0)", "native_status": "illegal", "native_reason": "illegal at action 1 comp00.Parallelize(L0): ValueError: native legality rejected this prefix\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"B_comp\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}…"}`
  - `$.receipt.response` = `{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Interchange(@S0.comp00.i,@S0.comp00.j)"]}`

- r3：实际 wire 第 34 行，prepared 第 33 行；内容一致=True。
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.feedback.retained_states` = `[{"state_id": "S0", "speedup": 1.0, "classification": "root"}, {"state_id": "S1", "speedup": 0.6160661352314853, "classification": "severe_degradation"}]`
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.history.recent_rejections` 按序状态/候选 = `[["CERTIFICATION_REJECTED", [1]], ["CONFIRMED", [2]]]`。具体 response、reason、cohort_outcomes 全摘录见 JSON。
  - `$.receipt.raw_request.messages[1].content::JSON.last_outcome` = `{"base_state_id": "S0", "status": "CONFIRMED", "new_state_id": "S1", "transition_status": "CERTIFIED", "reason": "SEVERE_RETAINED", "rolled_back": false, "performance": {"status": "CONFIRMED", "baseline_ms": 6.446123, "candidate_ms": 10.443926, "speedup": 0.6160661352314853}}`
  - `$.receipt.response` = `{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Interchange(@S0.comp00.i,@S0.comp00.j)"]}`

- r4：实际 wire 第 43 行，prepared 第 42 行；内容一致=True。
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.feedback.retained_states` = `[{"state_id": "S0", "speedup": 1.0, "classification": "root"}, {"state_id": "S1", "speedup": 0.6160661352314853, "classification": "severe_degradation"}]`
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.history.recent_rejections` 按序状态/候选 = `[["CERTIFICATION_REJECTED", [1]], ["CONFIRMED", [2]], ["CERTIFIED_DUPLICATE", [3]]]`。具体 response、reason、cohort_outcomes 全摘录见 JSON。
  - `$.receipt.raw_request.messages[1].content::JSON.last_outcome` = `{"base_state_id": "S0", "status": "CERTIFIED_DUPLICATE", "new_state_id": "S2", "transition_status": "CERTIFIED", "rolled_back": false}`
  - `$.receipt.response` = `{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Interchange(@S0.comp00.i,@S0.comp00.j)"]}`

- r5：实际 wire 第 52 行，prepared 第 51 行；内容一致=True。
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.feedback.retained_states` = `[{"state_id": "S0", "speedup": 1.0, "classification": "root"}, {"state_id": "S1", "speedup": 0.6160661352314853, "classification": "severe_degradation"}]`
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.history.recent_rejections` 按序状态/候选 = `[["CERTIFICATION_REJECTED", [1]], ["CONFIRMED", [2]], ["CERTIFIED_DUPLICATE", [3]], ["CERTIFIED_DUPLICATE", [4]]]`。具体 response、reason、cohort_outcomes 全摘录见 JSON。
  - `$.receipt.raw_request.messages[1].content::JSON.last_outcome` = `{"base_state_id": "S0", "status": "CERTIFIED_DUPLICATE", "new_state_id": "S3", "transition_status": "CERTIFIED", "rolled_back": false}`
  - `$.receipt.response` = `{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Interchange(@S0.comp00.i,@S0.comp00.j)"]}`

- r6：实际 wire 第 61 行，prepared 第 60 行；内容一致=True。
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.feedback.retained_states` = `[{"state_id": "S0", "speedup": 1.0, "classification": "root"}, {"state_id": "S1", "speedup": 0.6160661352314853, "classification": "severe_degradation"}]`
  - `$.receipt.raw_request.messages[1].content::JSON.compiler_semantic_environment.history.recent_rejections` 按序状态/候选 = `[["CERTIFICATION_REJECTED", [1]], ["CONFIRMED", [2]], ["CERTIFIED_DUPLICATE", [3]], ["CERTIFIED_DUPLICATE", [4]], ["CERTIFIED_DUPLICATE", [5]]]`。具体 response、reason、cohort_outcomes 全摘录见 JSON。
  - `$.receipt.raw_request.messages[1].content::JSON.last_outcome` = `{"base_state_id": "S0", "status": "CERTIFIED_DUPLICATE", "new_state_id": "S4", "transition_status": "CERTIFIED", "rolled_back": false}`
  - `$.receipt.response` = `{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Parallelize(@S0.comp00.t)"]}`

## GEMM：r4c7 与 r6c12 角色审计

当前角色表与认证树一致；没有发现这两个请求上的角色映射偏差。模型使用了正确当前状态别名，但角色后缀属于变换前版本。提示开头仍显示原始 Annotated loop nest / Renamed loops，这构成旧名称并存的上下文风险，不能据此证明因果。

### r4c7

实际 wire 第 94 行；紧前认证 CSE 第 92 行；结果第 96 行。角色 receiver/computation/role/level/schedule_level/bounds 逐项一致=True。
- `$.receipt.response` = `{"control": "APPLY_DELTA", "base_state_id": "S3", "state_version": 3, "deltas": ["comp01.Tile2D(@S3.comp01.k,@S3.comp01.j_0,1,2)"]}`
- `$.receipt.raw_request.messages[1].content::JSON.SCOPE_GROUPS` = `[{"kind": "shared", "members": ["C_init", "C_out"], "roles": [{"id": "@S3.comp00.i", "receiver": "comp00", "computation": "C_init", "level": 0, "role": "i", "bounds": [0, 200], "schedule_level": 0}, {"id": "@S3.comp01.i", "receiver": "comp01", "computation": "C_out", "level": 0, "role": "i", "bounds": [0, 200], "schedule_level": 0}]}, {"kind": "private", "members": ["C_init"], "roles": [{"id": "@S3.comp00.j", "receiver": "comp00", "computation": "C_init", "level": 1, "role": "j", "bounds": [0, 220], "schedule_level": 1}]}, {"kind": "private", "members": ["C_out"], "roles": [{"id": "@S3.comp01.k", "receiver": "comp01", "computation": "C_out", "level": 1, "role": "k", "bounds": [0, 240], "schedule_level": 1}, {"id": "@S3.comp01.j_0.outer", "receiver": "comp01", "computation": "C_out", "level": 2, "role": "j_0.outer", "bounds": [0, 2], "schedule_level": 2}, {"id": "@S3.comp01.j_0.inner", "receiver": "comp01", "computation": "C_out", "level": 3, "role": "j_0.inner", "bounds": [0, 110], "schedule_level": 3}]}]`
- 第 92 行 `$.state.tree` 中角色 = `[["comp00", "C_init", "i", 0, 0, [0, 200]], ["comp00", "C_init", "j", 1, 1, [0, 220]], ["comp01", "C_out", "i", 0, 0, [0, 200]], ["comp01", "C_out", "k", 1, 1, [0, 240]], ["comp01", "C_out", "j_0.outer", 2, 2, [0, 2]], ["comp01", "C_out", "j_0.inner", 3, 3, [0, 110]]]`
- 第 96 行 `$.results` = `[{"status": "STALE_ROLE", "reason": "explicit role absent from current receiver/state", "candidate_ordinal": 7, "B": 0, "V": 0, "E": 0}]`

### r6c12

实际 wire 第 159 行；紧前认证 CSE 第 157 行；结果第 161 行。角色 receiver/computation/role/level/schedule_level/bounds 逐项一致=True。
- `$.receipt.response` = `{"control": "APPLY_DELTA", "base_state_id": "S9", "state_version": 9, "deltas": ["comp00.Unroll(@S9.comp00.j, 75)"]}`
- `$.receipt.raw_request.messages[1].content::JSON.SCOPE_GROUPS` = `[{"kind": "shared", "members": ["C_init", "C_out"], "roles": [{"id": "@S9.comp00.i", "receiver": "comp00", "computation": "C_init", "level": 0, "role": "i", "bounds": [0, 200], "schedule_level": 0}, {"id": "@S9.comp01.i", "receiver": "comp01", "computation": "C_out", "level": 0, "role": "i", "bounds": [0, 200], "schedule_level": 0}]}, {"kind": "private", "members": ["C_init"], "roles": [{"id": "@S9.comp00.j.outer", "receiver": "comp00", "computation": "C_init", "level": 1, "role": "j.outer", "bounds": [0, 5], "schedule_level": 1}, {"id": "@S9.comp00.j.inner", "receiver": "comp00", "computation": "C_init", "level": 2, "role": "j.inner", "bounds": [0, 44], "schedule_level": 2}]}, {"kind": "private", "members": ["C_out"], "roles": [{"id": "@S9.comp01.k", "receiver": "comp01", "computation": "C_out", "level": 1, "role": "k", "bounds": [0, 240], "schedule_level": 1}, {"id": "@S9.comp01.j_0.outer", "receiver": "comp01", "computation": "C_out", "level": 2, "role": "j_0.outer", "bounds": [0, 2], "schedule_level": 2}, {"id": "@S9.comp01.j_0.inner", "receiver": "comp01", "computation": "C_out", "level": 3, "role": "j_0.inner", "bounds": [0, 110], "schedule_level": 3}]}]`
- 第 157 行 `$.state.tree` 中角色 = `[["comp00", "C_init", "i", 0, 0, [0, 200]], ["comp00", "C_init", "j.outer", 1, 1, [0, 5]], ["comp00", "C_init", "j.inner", 2, 2, [0, 44]], ["comp01", "C_out", "i", 0, 0, [0, 200]], ["comp01", "C_out", "k", 1, 1, [0, 240]], ["comp01", "C_out", "j_0.outer", 2, 2, [0, 2]], ["comp01", "C_out", "j_0.inner", 3, 3, [0, 110]]]`
- 第 161 行 `$.results` = `[{"status": "STALE_ROLE", "reason": "explicit role absent from current receiver/state", "candidate_ordinal": 12, "B": 0, "V": 0, "E": 0}]`

## 解释边界

ATAX 首次退化是 r1c1，r2-r6均有该测量、严重退化分类及对应历史；r2又原样请求，r3-r6在前次 CERTIFIED_DUPLICATE 已可见时继续重复。Jacobi 首次退化是 r2c2，r2请求前不存在0.616066，不能把此时未发送视作缺陷；r3-r5重复 Interchange；r6重新请求 r1已拒的 Parallelize，且r1拒绝仍在历史中。

两者实际消息只有 system/user，没有逐条对话回放；历史是结构化摘要。history.prefix/executed_transforms 为空对应当前 active ROOT，不等于曾经没执行候选。recent_rejections 同时包含 CONFIRMED 和 DUPLICATE，字段名不能按字面理解为只含拒绝。原拒绝原因在 last_outcome 中存在截短（Jacobi r2末尾替换字符），所以不能承诺完整 native 诊断。retained_states 没有被拒状态/全部候选全文。

GEMM r4：当前 j_0.outer(L2)/j_0.inner(L3)，响应却用不存在的 @S3.comp01.j_0；r6：当前 j.outer(L1)/j.inner(L2)，响应却用不存在的 @S9.comp00.j。两次结果都 B=V=E=0；没有原生执行来证明其若换成有效角色后的合法性。原始循环前言中的 j/j_0 仍可见，但角色表和 CSE axes 都已更新；只能认定当前角色引用错误，不能从事件断言模型内部原因。
