# R3.1C-Audit：FDTD / Seidel 拒绝层级核查

仅本地读取指定归档的 MEDIUM 事件与历史 probe 结果；未运行编译、计时、网络或 LLM；未读取 LARGE/holdout payload；未修改仓库或已有归档。事件行号从 1 开始。

## 十个候选

|内核/候选|提案（绑定后）|事件行|拦截层|原始状态|历史精确参数|
|---|---|---|---|---|---|
|fdtd-2d C1|comp00.Parallelize(L0)|12|native legality|illegal|exact target parameters|
|seidel-2d C1|comp00.Parallelize(L0)|12|native legality|illegal|exact target parameters|
|seidel-2d C2|comp00.Interchange(L1,L2)|21|native legality|illegal|exact target parameters|
|seidel-2d C3|comp00.Unroll(L1,2)|30|post-legality coordinate witness / rebind|rebind_required|exact target parameters|
|seidel-2d C4|comp00.Unroll(L1,199)|35|post-legality coordinate witness / rebind|rebind_required|no matched params|
|seidel-2d C5|comp00.Unroll(L1,16)|40|post-legality coordinate witness / rebind|rebind_required|no matched params|
|seidel-2d C6|comp00.Unroll(L1,64)|45|post-legality coordinate witness / rebind|rebind_required|no matched params|
|seidel-2d C7|comp00.Reverse(L2)|54|native legality|illegal|exact target parameters|
|seidel-2d C8|Unroll(i,64) + Tile2D(i,j,64,64)|60|batch independence guard (before certify)|BATCH_NOT_INDEPENDENT|no matched params (batch)|
|seidel-2d C9|comp00.Parallelize(L0)|68|native legality|illegal|exact target parameters|

## Seidel Unroll 的根因边界

C3/C4/C5/C6 的 compiler_receipt.calls[1].legality 均为 true；根前缀 calls[0].legality 也为 true。随后坐标见证与预期变换不一致，返回 rebind_required，外层统一包装成 CERTIFICATION_REJECTED。不能据外层状态把这四个候选归为 native legality 拒绝。

由原生 map 的整数约束可推导，原生拆分使用 floor((i−1)/f)、(i−1) mod f，而 expected_change 使用 floor(i/f)、i mod f。i 从 1 起始；例如 i=1 时原生 inner=0，预期 inner=1。这是本次归档支持的坐标约定偏移解释，不代表已经实施或验证修复。

f=2、199：coordinate_proofs.comp_A_out.verified=false。f=16、64：full/tail partition_proofs 同时 disjoint=true、covers_previous_domain=true，但 full 分支坐标校验仍失败；两者 full 域为 i=1..384，tail=385..398。尾部覆盖证明通过不等于坐标证明通过。

C8 的双动作提案在批独立性检查被拦截，reason="batch needs proven native parallel scopes"；没有 PHASE_RECEIPT/certify，不可算作第九个 native legality 测试。全部十个候选 B/V/E 均为 0。

## 历史对照规则

历史归档 SHA256：`a347cd08063575cc4ef1d665617ab693b68ff591c3608856626e55977a761aaf`（与指定值相同）。比较 MEDIUM 的 receiver、operation、loop level、factor 完整目标；历史 state_id 与本次不同，因此“精确匹配”指目标参数相同，不表示整个状态标识相同。Seidel 历史 Unroll 仅有 L0/L1/L2 各 factor=2；199/16/64 无同参数记录，不能借 factor=2 记录宣称历史已测试这些因子。历史 Tile2D(i,j,2,2) 不能替代 C8 的 Tile2D(i,j,64,64) 或双动作批。

## fdtd-2d C1

来源：`r31c-remaining-s102-evidence.tar.gz::r31c-remaining-s102-20261205/fdtd-2d/events.jsonl`，行 12；certify receipt 行 [10, 11]。

字段路径：`$.result.callback_receipts.certify.transition.steps[0].compiler_receipt`。

原始提案：`{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Parallelize(@S0.comp00.t)"]}`。

```json
{
  "status": "illegal",
  "reason": "illegal at action 1 comp00.Parallelize(L0): ValueError: native legality rejected this prefix\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"ey_slice\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@j_f\"},\"uncertainty\":null}},\"comp01\":{\"ey_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j_f_0\"},\"uncertainty\":null}},\"comp02\":{\"ex_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i_f\",\"L2\":\"@j\"},\"uncertainty\":null}},\"comp03\":{\"hz_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i_m\",\"L2\":\"@j_m\"},\"uncertainty\":null}}}",
  "steps": [
    {
      "action": "comp00.Parallelize(L0)",
      "error": "ValueError: native legality rejected this prefix"
    }
  ],
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true,
      "additional_info": ""
    },
    {
      "operation": "legality",
      "schedule": "P(L0,comps=['ey_slice', 'ey_out', 'ex_out', 'hz_out'])",
      "legality": false,
      "additional_info": ""
    }
  ]
}
```

历史：`r3-evidence-77528c8-retry1-20261204/r3-0c/fdtd-2d-MEDIUM/probes/Parallelize/0/result.json`；字段 `$.target`、`$.raw.status`、`$.raw.reason`、`$.raw.calls`。

```json
{
  "target": {
    "op": "Parallelize",
    "receiver": "comp00",
    "levels": [
      0
    ],
    "other": null,
    "factors": [],
    "dsl": "comp00.Parallelize(L0)",
    "base_state_id": "state-c8eb80313e3a836e155c83a024c6a60e4592dbe936263c4c3eb56a9c364cb105"
  },
  "status": "illegal",
  "reason": "illegal at action 1 comp00.Parallelize(L0): ValueError: native legality rejected this prefix\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"ey_slice\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@j_f\"},\"uncertainty\":null}},\"comp01\":{\"ey_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j_f_0\"},\"uncertainty\":null}},\"comp02\":{\"ex_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i_f\",\"L2\":\"@j\"},\"uncertainty\":null}},\"comp03\":{\"hz_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i_m\",\"L2\":\"@j_m\"},\"uncertainty\":null}}}",
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true
    },
    {
      "operation": "legality",
      "schedule": "P(L0,comps=['ey_slice', 'ey_out', 'ex_out', 'hz_out'])",
      "legality": false
    }
  ]
}
```

## seidel-2d C1

来源：`r31c-last2-retry1-s102-evidence.tar.gz::r31c-last2-retry1-s102-20261205/seidel-2d/events.jsonl`，行 12；certify receipt 行 [10, 11]。

字段路径：`$.result.callback_receipts.certify.transition.steps[0].compiler_receipt`。

原始提案：`{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Parallelize(@S0.comp00.t)"]}`。

```json
{
  "status": "illegal",
  "reason": "illegal at action 1 comp00.Parallelize(L0): ValueError: native legality rejected this prefix\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"comp_A_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}}}",
  "steps": [
    {
      "action": "comp00.Parallelize(L0)",
      "error": "ValueError: native legality rejected this prefix"
    }
  ],
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true,
      "additional_info": ""
    },
    {
      "operation": "legality",
      "schedule": "P(L0,comps=['comp_A_out'])",
      "legality": false,
      "additional_info": ""
    }
  ]
}
```

历史：`r3-evidence-77528c8-retry1-20261204/r3-0c/seidel-2d-MEDIUM/probes/Parallelize/0/result.json`；字段 `$.target`、`$.raw.status`、`$.raw.reason`、`$.raw.calls`。

```json
{
  "target": {
    "op": "Parallelize",
    "receiver": "comp00",
    "levels": [
      0
    ],
    "other": null,
    "factors": [],
    "dsl": "comp00.Parallelize(L0)",
    "base_state_id": "state-1a85409c71953fd3e7f1b46178eed29ff6bbe81709b1c798dcb688069d661701"
  },
  "status": "illegal",
  "reason": "illegal at action 1 comp00.Parallelize(L0): ValueError: native legality rejected this prefix\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"comp_A_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}}}",
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true
    },
    {
      "operation": "legality",
      "schedule": "P(L0,comps=['comp_A_out'])",
      "legality": false
    }
  ]
}
```

## seidel-2d C2

来源：`r31c-last2-retry1-s102-evidence.tar.gz::r31c-last2-retry1-s102-20261205/seidel-2d/events.jsonl`，行 21；certify receipt 行 [19, 20]。

字段路径：`$.result.callback_receipts.certify.transition.steps[0].compiler_receipt`。

原始提案：`{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Interchange(@S0.comp00.i,@S0.comp00.j)"]}`。

```json
{
  "status": "illegal",
  "reason": "illegal at action 1 comp00.Interchange(L1,L2): ValueError: native legality rejected this prefix\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"comp_A_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}}}",
  "steps": [
    {
      "action": "comp00.Interchange(L1,L2)",
      "error": "ValueError: native legality rejected this prefix"
    }
  ],
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true,
      "additional_info": ""
    },
    {
      "operation": "legality",
      "schedule": "I(L1,L2,comps=['comp_A_out'])",
      "legality": false,
      "additional_info": ""
    }
  ]
}
```

历史：`r3-evidence-77528c8-retry1-20261204/r3-0c/seidel-2d-MEDIUM/probes/Interchange/2/result.json`；字段 `$.target`、`$.raw.status`、`$.raw.reason`、`$.raw.calls`。

```json
{
  "target": {
    "op": "Interchange",
    "receiver": "comp00",
    "levels": [
      1,
      2
    ],
    "other": null,
    "factors": [],
    "dsl": "comp00.Interchange(L1,L2)",
    "base_state_id": "state-1a85409c71953fd3e7f1b46178eed29ff6bbe81709b1c798dcb688069d661701"
  },
  "status": "illegal",
  "reason": "illegal at action 1 comp00.Interchange(L1,L2): ValueError: native legality rejected this prefix\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"comp_A_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}}}",
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true
    },
    {
      "operation": "legality",
      "schedule": "I(L1,L2,comps=['comp_A_out'])",
      "legality": false
    }
  ]
}
```

## seidel-2d C3

来源：`r31c-last2-retry1-s102-evidence.tar.gz::r31c-last2-retry1-s102-20261205/seidel-2d/events.jsonl`，行 30；certify receipt 行 [28, 29]。

字段路径：`$.result.callback_receipts.certify.transition.steps[0].compiler_receipt`。

原始提案：`{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Unroll(@S0.comp00.i,2)"]}`。

```json
{
  "status": "rebind_required",
  "reason": "rebind_required at action 1 comp00.Unroll(L1,2): ValueError: native schedule coordinates disagree with { [x0,x1,x2] -> [x0,floor((x1)/2),(x1 mod 2),x2] }:  ({ comp_A_out[t4, t5, t6] -> [t = t4, t22, t24, j = t6] : (1 + t5 + t24) mod 2 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 and -2 + t5 <= 2t22 < t5 and 0 <= t24 <= 1 })\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"comp_A_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}}}",
  "steps": [
    {
      "action": "comp00.Unroll(L1,2)",
      "native_maps": {
        "comp_A_out": "{ comp_A_out[t4, t5, t6] -> [t = t4, t22, t24, j = t6] : (1 + t5 + t24) mod 2 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 and -2 + t5 <= 2t22 < t5 and 0 <= t24 <= 1 }"
      },
      "coordinate_proofs": {
        "comp_A_out": {
          "previous": "{ comp_A_out[t4, t5, t6] -> [t = t4, i = t5, j = t6] : 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 }",
          "expected_change": "{ [x0,x1,x2] -> [x0,floor((x1)/2),(x1 mod 2),x2] }",
          "verified": false
        }
      },
      "error": "ValueError: native schedule coordinates disagree with { [x0,x1,x2] -> [x0,floor((x1)/2),(x1 mod 2),x2] }:  ({ comp_A_out[t4, t5, t6] -> [t = t4, t22, t24, j = t6] : (1 + t5 + t24) mod 2 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 and -2 + t5 <= 2t22 < t5 and 0 <= t24 <= 1 })"
    }
  ],
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true,
      "additional_info": ""
    },
    {
      "operation": "legality",
      "schedule": "U(L1,2,comps=['comp_A_out'])",
      "legality": true,
      "additional_info": ""
    }
  ]
}
```

历史：`r3-evidence-77528c8-retry1-20261204/r3-0c/seidel-2d-MEDIUM/probes/Unroll/1/result.json`；字段 `$.target`、`$.raw.status`、`$.raw.reason`、`$.raw.calls`。

```json
{
  "target": {
    "op": "Unroll",
    "receiver": "comp00",
    "levels": [
      1
    ],
    "other": null,
    "factors": [
      2
    ],
    "dsl": "comp00.Unroll(L1,2)",
    "base_state_id": "state-1a85409c71953fd3e7f1b46178eed29ff6bbe81709b1c798dcb688069d661701"
  },
  "status": "rebind_required",
  "reason": "rebind_required at action 1 comp00.Unroll(L1,2): ValueError: native schedule coordinates disagree with { [x0,x1,x2] -> [x0,floor((x1)/2),(x1 mod 2),x2] }:  ({ comp_A_out[t4, t5, t6] -> [t = t4, t22, t24, j = t6] : (1 + t5 + t24) mod 2 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 and -2 + t5 <= 2t22 < t5 and 0 <= t24 <= 1 })\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"comp_A_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}}}",
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true
    },
    {
      "operation": "legality",
      "schedule": "U(L1,2,comps=['comp_A_out'])",
      "legality": true
    }
  ]
}
```

## seidel-2d C4

来源：`r31c-last2-retry1-s102-evidence.tar.gz::r31c-last2-retry1-s102-20261205/seidel-2d/events.jsonl`，行 35；certify receipt 行 [33, 34]。

字段路径：`$.result.callback_receipts.certify.transition.steps[0].compiler_receipt`。

原始提案：`{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Unroll(@S0.comp00.i,199)"]}`。

```json
{
  "status": "rebind_required",
  "reason": "rebind_required at action 1 comp00.Unroll(L1,199): ValueError: native schedule coordinates disagree with { [x0,x1,x2] -> [x0,floor((x1)/199),(x1 mod 199),x2] }:  ({ comp_A_out[t4, t5, t6] -> [t = t4, t22, t24, j = t6] : (1 - t5 + t24) mod 199 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 and -199 + t5 <= 199t22 < t5 and 0 <= t24 <= 198 })\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"comp_A_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}}}",
  "steps": [
    {
      "action": "comp00.Unroll(L1,199)",
      "native_maps": {
        "comp_A_out": "{ comp_A_out[t4, t5, t6] -> [t = t4, t22, t24, j = t6] : (1 - t5 + t24) mod 199 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 and -199 + t5 <= 199t22 < t5 and 0 <= t24 <= 198 }"
      },
      "coordinate_proofs": {
        "comp_A_out": {
          "previous": "{ comp_A_out[t4, t5, t6] -> [t = t4, i = t5, j = t6] : 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 }",
          "expected_change": "{ [x0,x1,x2] -> [x0,floor((x1)/199),(x1 mod 199),x2] }",
          "verified": false
        }
      },
      "error": "ValueError: native schedule coordinates disagree with { [x0,x1,x2] -> [x0,floor((x1)/199),(x1 mod 199),x2] }:  ({ comp_A_out[t4, t5, t6] -> [t = t4, t22, t24, j = t6] : (1 - t5 + t24) mod 199 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 and -199 + t5 <= 199t22 < t5 and 0 <= t24 <= 198 })"
    }
  ],
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true,
      "additional_info": ""
    },
    {
      "operation": "legality",
      "schedule": "U(L1,199,comps=['comp_A_out'])",
      "legality": true,
      "additional_info": ""
    }
  ]
}
```

## seidel-2d C5

来源：`r31c-last2-retry1-s102-evidence.tar.gz::r31c-last2-retry1-s102-20261205/seidel-2d/events.jsonl`，行 40；certify receipt 行 [38, 39]。

字段路径：`$.result.callback_receipts.certify.transition.steps[0].compiler_receipt`。

原始提案：`{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Unroll(@S0.comp00.i,16)"]}`。

```json
{
  "status": "rebind_required",
  "reason": "rebind_required at action 1 comp00.Unroll(L1,16): ValueError: native schedule coordinates disagree with { [x0,x1,x2] -> [x0,floor((x1)/16),(x1 mod 16),x2] }:  ({ _comp_A_out_update_0[t4, t5, t6] -> [t = t4, t26, t28, j = t6] : (1 - t5 + t28) mod 16 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 384 and 0 < t6 <= 398 and -16 + t5 <= 16t26 < t5 and 0 <= t28 <= 15 })\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"comp_A_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}}}",
  "steps": [
    {
      "action": "comp00.Unroll(L1,16)",
      "native_maps": {
        "_comp_A_out_update_0": "{ _comp_A_out_update_0[t4, t5, t6] -> [t = t4, t26, t28, j = t6] : (1 - t5 + t28) mod 16 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 384 and 0 < t6 <= 398 and -16 + t5 <= 16t26 < t5 and 0 <= t28 <= 15 }",
        "_comp_A_out_update_1": "{ _comp_A_out_update_1[t4, t5, t6] -> [t = t4, i = t5, j = t6] : 0 <= t4 <= 99 and 385 <= t5 <= 398 and 0 < t6 <= 398 }"
      },
      "coordinate_proofs": {},
      "partition_proofs": {
        "comp_A_out": {
          "full": "_comp_A_out_update_0",
          "tail": "_comp_A_out_update_1",
          "disjoint": true,
          "covers_previous_domain": true
        }
      },
      "error": "ValueError: native schedule coordinates disagree with { [x0,x1,x2] -> [x0,floor((x1)/16),(x1 mod 16),x2] }:  ({ _comp_A_out_update_0[t4, t5, t6] -> [t = t4, t26, t28, j = t6] : (1 - t5 + t28) mod 16 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 384 and 0 < t6 <= 398 and -16 + t5 <= 16t26 < t5 and 0 <= t28 <= 15 })"
    }
  ],
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true,
      "additional_info": ""
    },
    {
      "operation": "legality",
      "schedule": "U(L1,16,comps=['comp_A_out'])",
      "legality": true,
      "additional_info": ""
    }
  ]
}
```

## seidel-2d C6

来源：`r31c-last2-retry1-s102-evidence.tar.gz::r31c-last2-retry1-s102-20261205/seidel-2d/events.jsonl`，行 45；certify receipt 行 [43, 44]。

字段路径：`$.result.callback_receipts.certify.transition.steps[0].compiler_receipt`。

原始提案：`{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Unroll(@S0.comp00.i,64)"]}`。

```json
{
  "status": "rebind_required",
  "reason": "rebind_required at action 1 comp00.Unroll(L1,64): ValueError: native schedule coordinates disagree with { [x0,x1,x2] -> [x0,floor((x1)/64),(x1 mod 64),x2] }:  ({ _comp_A_out_update_0[t4, t5, t6] -> [t = t4, t26, t28, j = t6] : (1 - t5 + t28) mod 64 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 384 and 0 < t6 <= 398 and -64 + t5 <= 64t26 < t5 and 0 <= t28 <= 63 })\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"comp_A_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}}}",
  "steps": [
    {
      "action": "comp00.Unroll(L1,64)",
      "native_maps": {
        "_comp_A_out_update_0": "{ _comp_A_out_update_0[t4, t5, t6] -> [t = t4, t26, t28, j = t6] : (1 - t5 + t28) mod 64 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 384 and 0 < t6 <= 398 and -64 + t5 <= 64t26 < t5 and 0 <= t28 <= 63 }",
        "_comp_A_out_update_1": "{ _comp_A_out_update_1[t4, t5, t6] -> [t = t4, i = t5, j = t6] : 0 <= t4 <= 99 and 385 <= t5 <= 398 and 0 < t6 <= 398 }"
      },
      "coordinate_proofs": {},
      "partition_proofs": {
        "comp_A_out": {
          "full": "_comp_A_out_update_0",
          "tail": "_comp_A_out_update_1",
          "disjoint": true,
          "covers_previous_domain": true
        }
      },
      "error": "ValueError: native schedule coordinates disagree with { [x0,x1,x2] -> [x0,floor((x1)/64),(x1 mod 64),x2] }:  ({ _comp_A_out_update_0[t4, t5, t6] -> [t = t4, t26, t28, j = t6] : (1 - t5 + t28) mod 64 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 384 and 0 < t6 <= 398 and -64 + t5 <= 64t26 < t5 and 0 <= t28 <= 63 })"
    }
  ],
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true,
      "additional_info": ""
    },
    {
      "operation": "legality",
      "schedule": "U(L1,64,comps=['comp_A_out'])",
      "legality": true,
      "additional_info": ""
    }
  ]
}
```

## seidel-2d C7

来源：`r31c-last2-retry1-s102-evidence.tar.gz::r31c-last2-retry1-s102-20261205/seidel-2d/events.jsonl`，行 54；certify receipt 行 [52, 53]。

字段路径：`$.result.callback_receipts.certify.transition.steps[0].compiler_receipt`。

原始提案：`{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Reverse(@S0.comp00.j)"]}`。

```json
{
  "status": "illegal",
  "reason": "illegal at action 1 comp00.Reverse(L2): ValueError: native legality rejected this prefix\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"comp_A_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}}}",
  "steps": [
    {
      "action": "comp00.Reverse(L2)",
      "error": "ValueError: native legality rejected this prefix"
    }
  ],
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true,
      "additional_info": ""
    },
    {
      "operation": "legality",
      "schedule": "R(L2,comps=['comp_A_out'])",
      "legality": false,
      "additional_info": ""
    }
  ]
}
```

历史：`r3-evidence-77528c8-retry1-20261204/r3-0c/seidel-2d-MEDIUM/probes/Reverse/2/result.json`；字段 `$.target`、`$.raw.status`、`$.raw.reason`、`$.raw.calls`。

```json
{
  "target": {
    "op": "Reverse",
    "receiver": "comp00",
    "levels": [
      2
    ],
    "other": null,
    "factors": [],
    "dsl": "comp00.Reverse(L2)",
    "base_state_id": "state-1a85409c71953fd3e7f1b46178eed29ff6bbe81709b1c798dcb688069d661701"
  },
  "status": "illegal",
  "reason": "illegal at action 1 comp00.Reverse(L2): ValueError: native legality rejected this prefix\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"comp_A_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}}}",
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true
    },
    {
      "operation": "legality",
      "schedule": "R(L2,comps=['comp_A_out'])",
      "legality": false
    }
  ]
}
```

## seidel-2d C8

来源：`r31c-last2-retry1-s102-evidence.tar.gz::r31c-last2-retry1-s102-20261205/seidel-2d/events.jsonl`，行 60；certify receipt 行 []。

字段路径：`$.results[0]`。

原始提案：`{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Unroll(@S0.comp00.i,64)", "comp00.Tile2D(@S0.comp00.i,@S0.comp00.j,64,64)"]}`。

```json
{
  "status": "BATCH_NOT_INDEPENDENT",
  "reason": "batch needs proven native parallel scopes",
  "candidate_ordinal": 8,
  "B": 0,
  "V": 0,
  "E": 0
}
```

## seidel-2d C9

来源：`r31c-last2-retry1-s102-evidence.tar.gz::r31c-last2-retry1-s102-20261205/seidel-2d/events.jsonl`，行 68；certify receipt 行 [66, 67]。

字段路径：`$.result.callback_receipts.certify.transition.steps[0].compiler_receipt`。

原始提案：`{"control": "APPLY_DELTA", "base_state_id": "S0", "state_version": 0, "deltas": ["comp00.Parallelize(@S0.comp00.t)"]}`。

```json
{
  "status": "illegal",
  "reason": "illegal at action 1 comp00.Parallelize(L0): ValueError: native legality rejected this prefix\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"comp_A_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}}}",
  "steps": [
    {
      "action": "comp00.Parallelize(L0)",
      "error": "ValueError: native legality rejected this prefix"
    }
  ],
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true,
      "additional_info": ""
    },
    {
      "operation": "legality",
      "schedule": "P(L0,comps=['comp_A_out'])",
      "legality": false,
      "additional_info": ""
    }
  ]
}
```

历史：`r3-evidence-77528c8-retry1-20261204/r3-0c/seidel-2d-MEDIUM/probes/Parallelize/0/result.json`；字段 `$.target`、`$.raw.status`、`$.raw.reason`、`$.raw.calls`。

```json
{
  "target": {
    "op": "Parallelize",
    "receiver": "comp00",
    "levels": [
      0
    ],
    "other": null,
    "factors": [],
    "dsl": "comp00.Parallelize(L0)",
    "base_state_id": "state-1a85409c71953fd3e7f1b46178eed29ff6bbe81709b1c798dcb688069d661701"
  },
  "status": "illegal",
  "reason": "illegal at action 1 comp00.Parallelize(L0): ValueError: native legality rejected this prefix\nCurrent computation IDs and loop levels of last accepted prefix:\n{\"comp00\":{\"comp_A_out\":{\"levels\":{\"L0\":\"@t\",\"L1\":\"@i\",\"L2\":\"@j\"},\"uncertainty\":null}}}",
  "calls": [
    {
      "operation": "legality",
      "schedule": "",
      "legality": true
    },
    {
      "operation": "legality",
      "schedule": "P(L0,comps=['comp_A_out'])",
      "legality": false
    }
  ]
}
```
