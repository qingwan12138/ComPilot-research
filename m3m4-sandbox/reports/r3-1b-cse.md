# R3.1B Compiler Semantic Environment 本地验收

仅解析封存包中 8 个开发算子的 16 个精确成员（ROOT 与 result）。未读取其他算子成员内容；没有云连接、LLM、原生编译/测速或在线 Runner。

## G1–G9 门控

| 门控 | 结论与边界 |
|---|---|
| G1/G2 | 八个真实认证 ROOT 均生成九组字段；缺失依赖证明、target、pieces/uncertainty、性能与预算反馈明确 UNKNOWN，因此 analysis_status 为 PARTIAL。 |
| G3 | native_node_id 主键；调用 R3.1A axis_proof 核验完整 owners/祖先路径；别名仅作映射，不按 receiver/level 重建节点。 |
| G4 | 完整保留上下界与条件表达式及依赖祖先轴；访问元数据不推断无依赖。未将非矩形域转成数值矩形。 |
| G5 | ranking=null；原生树/固定字段顺序；禁止推荐/评分字段与完整状态/产物指纹；无优选参数输出。 |
| G6/G7 | 同源投影与本地 detail 查询；下表记录精确确定性词法 token 数和所有超额；不是模型 tokenizer 数。 |
| G8 | 独立纯函数 augment_request，关闭时深拷贝原请求；开启仅新增 compiler_semantic_environment。无基础 Prompt/执行器改动。 |
| G9 | 归档读前读后摘要一致；受保护 R2/P v2/状态/Prompt 文件相对 c2768a7 无改动；完整测试与隔离检查见本地验证附表。 |

## 八算子统计

| 算子 | 字段组 | 分析 | Compact | 完整 CSE | 超 1500 |
|---|---:|---|---:|---:|---:|
| gemm | 9/9 | PARTIAL | 1343 | 8157 | 0 |
| 3mm | 9/9 | PARTIAL | 2198 | 23572 | 698 |
| atax | 9/9 | PARTIAL | 1397 | 9187 | 0 |
| covariance | 9/9 | PARTIAL | 2023 | 16677 | 523 |
| jacobi-2d | 9/9 | PARTIAL | 1479 | 10594 | 0 |
| fdtd-2d | 9/9 | PARTIAL | 1931 | 18100 | 431 |
| seidel-2d | 9/9 | PARTIAL | 1180 | 5645 | 0 |
| cholesky | 9/9 | PARTIAL | 1564 | 12653 | 64 |

计数口径：Unicode 正则 `\w+|[^\w\s]` 对规范 JSON 的精确词法计数；不声称等于 Qwen tokenizer。目标 800–1500，超额来自原生 owner/alias、非矩形条件和完整参数回退事实；未截断。
Compact 将访问表达式、逐目标原生回执和原语详细前提移入同源 detail 查询；边界、依赖未知性及 native scope 映射仍默认可见。
原生可行性只对封存时被探测的完整具体 DSL 有效；当前 R3.1A/G2 解析状态独立列出，不能用解析通过替代原生通过。未探测目标逐项 NOT_PROBED。
参数域检查中具体值 2 沿用确定性几何探测输入，只是校验目标标识，既非搜索推荐，也未输出 P v2 排序后的候选参数。

## 紧凑与详查示例

### covariance Compact
```json
{"access":{"dependence_status":"ACCESS_METADATA_ONLY","detail_query":"access/<computation_id>; expressions are metadata, never a dependence proof","proven_dependences":"UNKNOWN"},"axes":{"alias_columns":["receiver","computation","role","level"],"columns":["axis_id","native_node_id","parent_axis_id","owners","ownership","aliases"],"rows":[["X0",["mean_init",0],null,["mean_div","mean_init","mean_sum"],"SHARED",[["comp00","mean_div","@S0.comp00.j",0],["comp00","mean_init","@S0.comp00.j~2",0],["comp01","mean_sum","@S0.comp01.j",0]]],["X1",["mean_sum",1],"X0",["mean_sum"],"PRIVATE",[["comp01","mean_sum","@S0.comp01.l",1]]],["X2",["data_sub",0],null,["data_sub"],"PRIVATE",[["comp02","data_sub","@S0.comp02.l_0",0]]],["X3",["data_sub",1],"X2",["data_sub"],"PRIVATE",[["comp02","data_sub","@S0.comp02.j_2",1]]],["X4",["cov_init",0],null,["cov_div","cov_init","cov_prod","cov_sym"],"SHARED",[["comp03","cov_div","@S0.comp03.i",0],["comp03","cov_init","@S0.comp03.i~2",0],["comp03","cov_sym","@S0.comp03.i~3",0],["comp04","cov_prod","@S0.comp04.i",0]]],["X5",["cov_init",1],"X4",["cov_div","cov_init","cov_prod","cov_sym"],"SHARED",[["comp03","cov_div","@S0.comp03.j_3",1],["comp03","cov_init","@S0.comp03.j_3~2",1],["comp03","cov_sym","@S0.comp03.j_3~3",1],["comp04","cov_prod","@S0.comp04.j_3",1]]],["X6",["cov_prod",2],"X5",["cov_prod"],"PRIVATE",[["comp04","cov_prod","@S0.comp04.k",2]]]]},"bounds":{"columns":["axis_id","lower","upper","condition","extent","classification","dependent_axes"],"rows":[["X0",0,240,"c1 <= 239",240,"STATIC_NUMERIC",[]],["X1",0,260,"c3 <= 259",260,"STATIC_NUMERIC",[]],["X2",0,260,"c1 <= 259",260,"STATIC_NUMERIC",[]],["X3",0,240,"c3 <= 239",240,"STATIC_NUMERIC",[]],["X4",0,240,"c1 <= 239",240,"STATIC_NUMERIC",[]],["X5","c1",240,"c3 <= 239","UNKNOWN","ITERATOR_DEPENDENT_NON_RECTANGULAR",["X4"]],["X6",0,260,"c5 <= 259",260,"STATIC_NUMERIC",[]]]},"feedback":{"active":{"measurement_status":"UNKNOWN","noise_flagged":"UNKNOWN","speedup":"UNKNOWN","state_id":"UNKNOWN"},"confirmation":"UNKNOWN","exploration":{"anchor":"UNKNOWN","remaining_depth":"UNKNOWN"},"incumbent":{"measurement_status":"UNKNOWN","noise_flagged":"UNKNOWN","speedup":"UNKNOWN","state_id":"UNKNOWN"},"noise":"UNKNOWN","parent":{"measurement_status":"UNKNOWN","noise_flagged":"UNKNOWN","speedup":"UNKNOWN","state_id":"UNKNOWN"},"remaining_budget":{"candidates":"UNKNOWN","http":"UNKNOWN"},"retained_states":"UNKNOWN"},"history":{"duplicate_facts":[],"executed_transforms":[],"parallel_nodes":[],"parent_state":"NONE","prefix":[],"recent_rejections":"UNKNOWN","unproven_duplicates":"UNKNOWN"},"identity":{"analysis_status":"PARTIAL","analysis_version":"r3.1b-cse-v1","program_id":"covariance","state_id":"S0","state_version":0,"target_profile":"UNKNOWN","unknown_facts":["certified dependence relations","performance/feedback unless supplied","pieces/uncertainty not recorded"],"workload_size":"MEDIUM"},"ordering":"native AST line; receiver/computation canonical order; fixed primitive enum, no optimization priority","parameters":{"bounds_source":"bounds","detail_query":["group","parameters"],"target_statuses":{"columns":["status","fallback_reason","targets"],"rows":[["INSTANTIATED",null,["comp00.Unroll(L0,2)","comp01.Unroll(L0,2)","comp01.Unroll(L1,2)","comp02.Tile2D(L0,L1,2,2)","comp02.Unroll(L0,2)","comp02.Unroll(L1,2)","comp03.Unroll(L0,2)","comp04.Unroll(L0,2)","comp04.Unroll(L2,2)"]],["FALLBACK_ORIGINAL","missing affected level",["comp01.Tile2D(L0,L1,2,2)"]],["FALLBACK_ORIGINAL","unknown/mixed static bounds",["comp03.Tile2D(L0,L1,2,2)","comp03.Unroll(L1,2)","comp04.Tile2D(L0,L1,2,2)","comp04.Tile2D(L1,L2,2,2)","comp04.Tile3D(L0,L1,L2,2,2,2)","comp04.Unroll(L1,2)"]]]},"unprobed_targets":"UNKNOWN"},"primitives":{"columns":["operation","tested","native_certified","native_illegal","omitted"],"detail_query":"primitive/<operation>: conditions and exact-target receipts; omitted targets NOT_PROBED; counts do not imply legality","rows":[["Parallelize",8,7,1,2],["Tile2D",5,3,2,0],["Tile3D",1,0,1,0],["Unroll",8,3,5,2],["Interchange",6,3,0,0],["Reverse",8,7,1,2],["Skew",5,0,3,0],["Fuse",8,0,2,24]]},"ranking":null,"receivers":{"columns":["receiver_id","computation_id","read_buffers","write_buffer","reduction","pieces","uncertainty"],"rows":[["comp00","mean_div",[1],1,false,"UNKNOWN","UNKNOWN"],["comp00","mean_init",[],1,false,"UNKNOWN","UNKNOWN"],["comp01","mean_sum",[1,0],1,true,"UNKNOWN","UNKNOWN"],["comp02","data_sub",[0,1],0,false,"UNKNOWN","UNKNOWN"],["comp03","cov_div",[2],2,false,"UNKNOWN","UNKNOWN"],["comp03","cov_init",[],2,false,"UNKNOWN","UNKNOWN"],["comp03","cov_sym",[2],2,false,"UNKNOWN","UNKNOWN"],["comp04","cov_prod",[2,0,0],2,true,"UNKNOWN","UNKNOWN"]]}}
```
详查原生节点（同一 canonical 对象，不重新分析）：
```json
{
  "axis_id": "X6",
  "native_node_id": [
    "cov_prod",
    2
  ],
  "parent_axis_id": "X5",
  "ancestor_path": [
    "X4",
    "X5"
  ],
  "owners": [
    "cov_prod"
  ],
  "ownership": "PRIVATE",
  "aliases": [
    {
      "receiver": "comp04",
      "computation": "cov_prod",
      "role": "@S0.comp04.k",
      "level": 2
    }
  ],
  "alias_proof": "NATIVE_NODE_OWNERS_ANCESTOR_PATH_EQUAL",
  "evidence_path": "state.tree/[\"cov_prod\",2]"
}
```
详查访问元数据（不是已证明依赖）：
```json
{
  "computation_id": "mean_div",
  "receiver_id": "comp00",
  "metadata": {
    "comp_is_reduction": false,
    "write_access_relation": "{ mean_div[j] -> b_mean[j] }",
    "write_buffer_id": 1,
    "accesses": [
      {
        "access_is_reduction": true,
        "buffer_id": 1,
        "access_str": "mean(j)",
        "access_matrix": [
          [
            1,
            0
          ]
        ]
      }
    ]
  },
  "evidence_grade": "ACCESS_METADATA_ONLY",
  "evidence_path": "result.semantics.dependence_information.data/mean_div"
}
```

### cholesky Compact
```json
{"access":{"dependence_status":"ACCESS_METADATA_ONLY","detail_query":"access/<computation_id>; expressions are metadata, never a dependence proof","proven_dependences":"UNKNOWN"},"axes":{"alias_columns":["receiver","computation","role","level"],"columns":["axis_id","native_node_id","parent_axis_id","owners","ownership","aliases"],"rows":[["X0",["A_sub",0],null,["A_diag","A_div","A_out","A_sub"],"SHARED",[["comp00","A_out","@S0.comp00.i",0],["comp01","A_div","@S0.comp01.i",0],["comp02","A_sub","@S0.comp02.i",0],["comp03","A_diag","@S0.comp03.i",0]]],["X1",["A_sub",1],"X0",["A_div","A_sub"],"SHARED",[["comp01","A_div","@S0.comp01.j",1],["comp02","A_sub","@S0.comp02.j",1]]],["X2",["A_sub",2],"X1",["A_sub"],"PRIVATE",[["comp02","A_sub","@S0.comp02.k",2]]],["X3",["A_diag",1],"X0",["A_diag"],"PRIVATE",[["comp03","A_diag","@S0.comp03.k_0",1]]]]},"bounds":{"columns":["axis_id","lower","upper","condition","extent","classification","dependent_axes"],"rows":[["X0",0,400,"c1 <= 399",400,"STATIC_NUMERIC",[]],["X1",0,"c3 < c1","c3 < c1","UNKNOWN","ITERATOR_DEPENDENT_NON_RECTANGULAR",["X0"]],["X2",0,"c5 < c3","c5 < c3","UNKNOWN","ITERATOR_DEPENDENT_NON_RECTANGULAR",["X1"]],["X3",0,"c3 < c1","c3 < c1","UNKNOWN","ITERATOR_DEPENDENT_NON_RECTANGULAR",["X0"]]]},"feedback":{"active":{"measurement_status":"UNKNOWN","noise_flagged":"UNKNOWN","speedup":"UNKNOWN","state_id":"UNKNOWN"},"confirmation":"UNKNOWN","exploration":{"anchor":"UNKNOWN","remaining_depth":"UNKNOWN"},"incumbent":{"measurement_status":"UNKNOWN","noise_flagged":"UNKNOWN","speedup":"UNKNOWN","state_id":"UNKNOWN"},"noise":"UNKNOWN","parent":{"measurement_status":"UNKNOWN","noise_flagged":"UNKNOWN","speedup":"UNKNOWN","state_id":"UNKNOWN"},"remaining_budget":{"candidates":"UNKNOWN","http":"UNKNOWN"},"retained_states":"UNKNOWN"},"history":{"duplicate_facts":[],"executed_transforms":[],"parallel_nodes":[],"parent_state":"NONE","prefix":[],"recent_rejections":"UNKNOWN","unproven_duplicates":"UNKNOWN"},"identity":{"analysis_status":"PARTIAL","analysis_version":"r3.1b-cse-v1","program_id":"cholesky","state_id":"S0","state_version":0,"target_profile":"UNKNOWN","unknown_facts":["certified dependence relations","performance/feedback unless supplied","pieces/uncertainty not recorded"],"workload_size":"MEDIUM"},"ordering":"native AST line; receiver/computation canonical order; fixed primitive enum, no optimization priority","parameters":{"bounds_source":"bounds","detail_query":["group","parameters"],"target_statuses":{"columns":["status","fallback_reason","targets"],"rows":[["INSTANTIATED",null,["comp00.Unroll(L0,2)","comp01.Unroll(L0,2)","comp02.Unroll(L0,2)","comp03.Unroll(L0,2)"]],["BINDING_REJECTED","SCOPE_CONFLICT",["comp01.Tile2D(L0,L1,2,2)","comp02.Tile2D(L0,L1,2,2)","comp02.Tile3D(L0,L1,L2,2,2,2)","comp03.Tile2D(L0,L1,2,2)"]],["FALLBACK_ORIGINAL","unknown/mixed static bounds",["comp01.Unroll(L1,2)","comp02.Tile2D(L1,L2,2,2)","comp02.Unroll(L1,2)","comp02.Unroll(L2,2)","comp03.Unroll(L1,2)"]]]},"unprobed_targets":"UNKNOWN"},"primitives":{"columns":["operation","tested","native_certified","native_illegal","omitted"],"detail_query":"primitive/<operation>: conditions and exact-target receipts; omitted targets NOT_PROBED; counts do not imply legality","rows":[["Parallelize",8,0,7,0],["Tile2D",4,0,1,0],["Tile3D",1,0,0,0],["Unroll",8,0,6,0],["Interchange",5,0,0,0],["Reverse",8,0,8,0],["Skew",4,0,0,0],["Fuse",8,2,6,10]]},"ranking":null,"receivers":{"columns":["receiver_id","computation_id","read_buffers","write_buffer","reduction","pieces","uncertainty"],"rows":[["comp00","A_out",[0],0,false,"UNKNOWN","UNKNOWN"],["comp01","A_div",[0,0],0,false,"UNKNOWN","UNKNOWN"],["comp02","A_sub",[0,0,0],0,true,"UNKNOWN","UNKNOWN"],["comp03","A_diag",[0,0,0],0,false,"UNKNOWN","UNKNOWN"]]}}
```
详查原生节点（同一 canonical 对象，不重新分析）：
```json
{
  "axis_id": "X3",
  "native_node_id": [
    "A_diag",
    1
  ],
  "parent_axis_id": "X0",
  "ancestor_path": [
    "X0"
  ],
  "owners": [
    "A_diag"
  ],
  "ownership": "PRIVATE",
  "aliases": [
    {
      "receiver": "comp03",
      "computation": "A_diag",
      "role": "@S0.comp03.k_0",
      "level": 1
    }
  ],
  "alias_proof": "NATIVE_NODE_OWNERS_ANCESTOR_PATH_EQUAL",
  "evidence_path": "state.tree/[\"A_diag\",1]"
}
```
详查访问元数据（不是已证明依赖）：
```json
{
  "computation_id": "A_out",
  "receiver_id": "comp00",
  "metadata": {
    "comp_is_reduction": false,
    "write_access_relation": "{ A_out[i] -> b_A[i, i] }",
    "write_buffer_id": 0,
    "accesses": [
      {
        "access_is_reduction": true,
        "buffer_id": 0,
        "access_str": "A(i, i)",
        "access_matrix": [
          [
            1,
            0
          ],
          [
            1,
            0
          ]
        ]
      }
    ]
  },
  "evidence_grade": "ACCESS_METADATA_ONLY",
  "evidence_path": "result.semantics.dependence_information.data/A_out"
}
```

### fdtd-2d Compact
```json
{"access":{"dependence_status":"ACCESS_METADATA_ONLY","detail_query":"access/<computation_id>; expressions are metadata, never a dependence proof","proven_dependences":"UNKNOWN"},"axes":{"alias_columns":["receiver","computation","role","level"],"columns":["axis_id","native_node_id","parent_axis_id","owners","ownership","aliases"],"rows":[["X0",["ey_slice",0],null,["ex_out","ey_out","ey_slice","hz_out"],"SHARED",[["comp00","ey_slice","@S0.comp00.t",0],["comp01","ey_out","@S0.comp01.t",0],["comp02","ex_out","@S0.comp02.t",0],["comp03","hz_out","@S0.comp03.t",0]]],["X1",["ey_slice",1],"X0",["ey_slice"],"PRIVATE",[["comp00","ey_slice","@S0.comp00.j_f",1]]],["X2",["ey_out",1],"X0",["ey_out"],"PRIVATE",[["comp01","ey_out","@S0.comp01.i",1]]],["X3",["ey_out",2],"X2",["ey_out"],"PRIVATE",[["comp01","ey_out","@S0.comp01.j_f_0",2]]],["X4",["ex_out",1],"X0",["ex_out"],"PRIVATE",[["comp02","ex_out","@S0.comp02.i_f",1]]],["X5",["ex_out",2],"X4",["ex_out"],"PRIVATE",[["comp02","ex_out","@S0.comp02.j",2]]],["X6",["hz_out",1],"X0",["hz_out"],"PRIVATE",[["comp03","hz_out","@S0.comp03.i_m",1]]],["X7",["hz_out",2],"X6",["hz_out"],"PRIVATE",[["comp03","hz_out","@S0.comp03.j_m",2]]]]},"bounds":{"columns":["axis_id","lower","upper","condition","extent","classification","dependent_axes"],"rows":[["X0",0,100,"c1 <= 99",100,"STATIC_NUMERIC",[]],["X1",0,240,"c3 <= 239",240,"STATIC_NUMERIC",[]],["X2",1,200,"c3 <= 199",199,"STATIC_NUMERIC",[]],["X3",0,240,"c5 <= 239",240,"STATIC_NUMERIC",[]],["X4",0,200,"c3 <= 199",200,"STATIC_NUMERIC",[]],["X5",1,240,"c5 <= 239",239,"STATIC_NUMERIC",[]],["X6",0,199,"c3 <= 198",199,"STATIC_NUMERIC",[]],["X7",0,239,"c5 <= 238",239,"STATIC_NUMERIC",[]]]},"feedback":{"active":{"measurement_status":"UNKNOWN","noise_flagged":"UNKNOWN","speedup":"UNKNOWN","state_id":"UNKNOWN"},"confirmation":"UNKNOWN","exploration":{"anchor":"UNKNOWN","remaining_depth":"UNKNOWN"},"incumbent":{"measurement_status":"UNKNOWN","noise_flagged":"UNKNOWN","speedup":"UNKNOWN","state_id":"UNKNOWN"},"noise":"UNKNOWN","parent":{"measurement_status":"UNKNOWN","noise_flagged":"UNKNOWN","speedup":"UNKNOWN","state_id":"UNKNOWN"},"remaining_budget":{"candidates":"UNKNOWN","http":"UNKNOWN"},"retained_states":"UNKNOWN"},"history":{"duplicate_facts":[],"executed_transforms":[],"parallel_nodes":[],"parent_state":"NONE","prefix":[],"recent_rejections":"UNKNOWN","unproven_duplicates":"UNKNOWN"},"identity":{"analysis_status":"PARTIAL","analysis_version":"r3.1b-cse-v1","program_id":"fdtd-2d","state_id":"S0","state_version":0,"target_profile":"UNKNOWN","unknown_facts":["certified dependence relations","performance/feedback unless supplied","pieces/uncertainty not recorded"],"workload_size":"MEDIUM"},"ordering":"native AST line; receiver/computation canonical order; fixed primitive enum, no optimization priority","parameters":{"bounds_source":"bounds","detail_query":["group","parameters"],"target_statuses":{"columns":["status","fallback_reason","targets"],"rows":[["BINDING_REJECTED","SCOPE_CONFLICT",["comp00.Tile2D(L0,L1,2,2)","comp01.Tile2D(L0,L1,2,2)","comp01.Tile3D(L0,L1,L2,2,2,2)","comp02.Tile2D(L0,L1,2,2)","comp02.Tile3D(L0,L1,L2,2,2,2)","comp03.Tile2D(L0,L1,2,2)","comp03.Tile3D(L0,L1,L2,2,2,2)"]],["INSTANTIATED",null,["comp00.Unroll(L0,2)","comp00.Unroll(L1,2)","comp01.Tile2D(L1,L2,2,2)","comp01.Unroll(L0,2)","comp01.Unroll(L1,2)","comp01.Unroll(L2,2)","comp02.Tile2D(L1,L2,2,2)","comp02.Unroll(L0,2)","comp02.Unroll(L1,2)","comp02.Unroll(L2,2)","comp03.Tile2D(L1,L2,2,2)","comp03.Unroll(L0,2)","comp03.Unroll(L1,2)","comp03.Unroll(L2,2)"]]]},"unprobed_targets":"UNKNOWN"},"primitives":{"columns":["operation","tested","native_certified","native_illegal","omitted"],"detail_query":"primitive/<operation>: conditions and exact-target receipts; omitted targets NOT_PROBED; counts do not imply legality","rows":[["Parallelize",8,4,4,3],["Tile2D",7,3,0,0],["Tile3D",3,0,0,0],["Unroll",8,2,4,3],["Interchange",8,1,0,2],["Reverse",8,4,4,3],["Skew",7,0,3,0],["Fuse",8,4,4,22]]},"ranking":null,"receivers":{"columns":["receiver_id","computation_id","read_buffers","write_buffer","reduction","pieces","uncertainty"],"rows":[["comp00","ey_slice",[0],1,false,"UNKNOWN","UNKNOWN"],["comp01","ey_out",[1,3,3],1,true,"UNKNOWN","UNKNOWN"],["comp02","ex_out",[2,3,3],2,true,"UNKNOWN","UNKNOWN"],["comp03","hz_out",[3,2,2,1,1],3,true,"UNKNOWN","UNKNOWN"]]}}
```
详查原生节点（同一 canonical 对象，不重新分析）：
```json
{
  "axis_id": "X7",
  "native_node_id": [
    "hz_out",
    2
  ],
  "parent_axis_id": "X6",
  "ancestor_path": [
    "X0",
    "X6"
  ],
  "owners": [
    "hz_out"
  ],
  "ownership": "PRIVATE",
  "aliases": [
    {
      "receiver": "comp03",
      "computation": "hz_out",
      "role": "@S0.comp03.j_m",
      "level": 2
    }
  ],
  "alias_proof": "NATIVE_NODE_OWNERS_ANCESTOR_PATH_EQUAL",
  "evidence_path": "state.tree/[\"hz_out\",2]"
}
```
详查访问元数据（不是已证明依赖）：
```json
{
  "computation_id": "ey_slice",
  "receiver_id": "comp00",
  "metadata": {
    "comp_is_reduction": false,
    "write_access_relation": "{ ey_slice[t, j_f] -> b_ey[0, j_f] }",
    "write_buffer_id": 1,
    "accesses": [
      {
        "access_is_reduction": false,
        "buffer_id": 0,
        "access_str": "fict(t)",
        "access_matrix": [
          [
            1,
            0,
            0
          ]
        ]
      }
    ]
  },
  "evidence_grade": "ACCESS_METADATA_ONLY",
  "evidence_path": "result.semantics.dependence_information.data/ey_slice"
}
```

## R3.1C 接入前登记（本轮不实现）
1. Separate baseline 1T and candidate thread/affinity evidence identities
2. Expose intermediate UNCONFIRMED candidates in multi-candidate cohort feedback
3. Bind verifier seed and input mode to the runtime contract

封存包 SHA-256：`a347cd08063575cc4ef1d665617ab693b68ff591c3608856626e55977a761aaf`。逐成员原始路径与摘要在同名 JSON 的 sources 中；这些审计指纹不进入模型视图。
未新增 CSE 推荐器、CSE 评分、在线调度或新的状态推进规则。等待 Review。
