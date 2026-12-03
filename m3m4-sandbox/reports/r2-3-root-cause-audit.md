# R2.3 Offline Root-Cause Audit

## Material Passport

Verification Status: ANALYZED. Local archived observations only; no cloud, LLM, native compilation or measurement. Source: d77c013 / report aa83f58. No causal counterfactual was executed.

Evidence references below are relative to the sealed experiment root; event lines are one-based. JSON contains complete candidate, request/reply and lineage records.

## 六项核心发现（观测与推断分离）

| 项目 | 结论 | 核心证据 |
|---|---|---|
| 骨架与零 P 分叉 | B 的 GEMM 高分含内层分块与外层并行组合；C 的三条冠军未达到同一组合。两组 B/C 首轮系统提示/采样配置相同，但完整状态 SHA 已不同；后续测量反馈也不同，不能唯一归因为随机性或 P。 | 下方冠军表、zero_p_pairs 全轮逐字段比较 |
| P 同父对照 | 1/5 组有非原参数严格胜过原参数；仅为搜索计时比较。非原参数被选中并刷新 incumbent 的组数为 0。 | p_cohorts，全部 20 个候选回执 |
| 状态/反馈 | 下一轮反馈只展示选中候选的 last_outcome，并未把整个四候选账本塞进 Prompt。慢但 VALID 的状态仍可能成为 active；后续冲突有时与已签发 Unroll 的结构约束对应，但 STOP 因果不可识别。 | p_cohorts.next_request、finish、later_rejections；r2/core.py:316 |
| STOP | B/C 的 12 个 STOP 全为裸控制指令，没有说明心理理由；其中 4 条到 HTTP 29 才停，不能统称“预算远未耗尽”。未发现统一历史窗口触发点。 | stops 的原文、最后三轮及剩余预算 |
| D 收益 | GEMM：并行约 1.3×，同父 Tile2D 原参数 (48,44) 已约 2.54–2.62×；非原参数仅在 seed17 的搜索值略胜。3mm：依次覆盖三个独立 L0，约 1.27→1.98→3.6×，未触发 P。 | D 逐候选表、deterministic_stops 静态边界证据 |
| ELF/UNKNOWN | 相同 ELF 的不同调度写法导致真实重复物理开销；UNKNOWN 来自拒收前无法构造完整身份，不等同于已验对调度无身份。 | identity 的逐候选与分组明细 |

### 关键反常轨迹

- `05-gemm-MEDIUM-s89-B`：Tile2D(10,22) → 再 Tile2D(10,10) → L0 Parallelize，冠军终验 2.649×。对应 C seed89 最终保留单次 Tile2D(10,10)，1.681×；没有认证成功的外层并行与之组合。完整增量链、canonical、ELF 见 runs[run_id].winner_lineage / selection。
- `13-gemm-MEDIUM-s41-B`：重复 L0 并行后 Reverse(L1) → Tile2D(8,11) 将搜索值从约 1.335× 提到 2.770×，后续 Reverse(L0) 到 2.867×；终验 2.857×。中间 Fuse 与前一步 ELF 相同，不能将它当成独立性能增益。C 同种子不触发 P，冠军只是重复并行，终验 1.306×。
- C 的 GEMM 失败路径不同：`01-gemm-MEDIUM-s17-C` HTTP8/11（回复行36/45）对 comp00 的 Tile2D 作用域冲突，HTTP15 原始 Unroll 后 HTTP16/17/19（行75/78/84）再 Tile 被结构约束拒绝；`16-gemm-MEDIUM-s41-C` HTTP5/9（行27/42）同样对 comp00 Tile 作用域冲突，HTTP10 STOP；`08-gemm-MEDIUM-s89-C` HTTP3/12（行18/63）试图并行分块后的内层角色，均 STRUCTURE_CONFLICT，没有提出成功的 L0 并行组合。
- `09-3mm-MEDIUM-s89-C`：首个成功动作是内层 L1 Parallelize，搜索值仅 0.512×；随后仍推进慢状态，所有已测候选均低于 baseline，最终选择 ROOT（1.000×）。这是原始提案与状态推进轨迹，不是 P 扩展引起，因为该 run P=0。
- `08-gemm-MEDIUM-s89-C` 的 c7：原始 Tile3D 候选 0.507×，三个非原候选全部原生非法；active 转到 0.507×，incumbent 留在 1.676×，下一轮结构冲突后 REVERT。c13 的非原 Unroll(2) 为 1.479×，胜过原 Unroll(10) 的 0.909×，但仍低于原父状态 1.676×。后续 L3 Parallelize 冲突、再 STOP；只能确认顺序，不能证明 P 导致 STOP。

## 1. Final champions and actual incumbent updates

| Run | Final speedup | Selected complete DSL | Updates |
|---|---:|---|---:|
| 01-gemm-MEDIUM-s17-C | 1.337136 | `comp00.Parallelize(L0); comp00.Parallelize(L0); comp00.Parallelize(L0); comp01.Parallelize(L0); comp00.Unroll(L1,2)` | 3 |
<!-- source: runs/01-gemm-MEDIUM-s17-C/finalization/selection.json -->
| 02-gemm-MEDIUM-s17-D | 2.538914 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,240,2)` | 2 |
<!-- source: runs/02-gemm-MEDIUM-s17-D/finalization/selection.json -->
| 03-gemm-MEDIUM-s17-B | 1.335430 | `comp00.Parallelize(L0); comp00.Unroll(L1,2)` | 2 |
<!-- source: runs/03-gemm-MEDIUM-s17-B/finalization/selection.json -->
| 04-gemm-MEDIUM-s17-A | 1.324338 | `comp01.Parallelize(L0)` | 1 |
<!-- source: runs/04-gemm-MEDIUM-s17-A/native/run/finalization/selection.json -->
| 05-gemm-MEDIUM-s89-B | 2.649314 | `comp01.Tile2D(L1,L2,10,22); comp01.Tile2D(L1,L2,10,10); comp01.Parallelize(L0)` | 2 |
<!-- source: runs/05-gemm-MEDIUM-s89-B/finalization/selection.json -->
| 06-gemm-MEDIUM-s89-A | 1.000000 | `ROOT` | 0 |
<!-- source: runs/06-gemm-MEDIUM-s89-A/native/run/finalization/selection.json -->
| 07-gemm-MEDIUM-s89-D | 2.583120 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,48,44)` | 2 |
<!-- source: runs/07-gemm-MEDIUM-s89-D/finalization/selection.json -->
| 08-gemm-MEDIUM-s89-C | 1.681135 | `comp01.Tile2D(L1,L2,10,10)` | 1 |
<!-- source: runs/08-gemm-MEDIUM-s89-C/finalization/selection.json -->
| 09-3mm-MEDIUM-s89-C | 1.000000 | `ROOT` | 0 |
<!-- source: runs/09-3mm-MEDIUM-s89-C/finalization/selection.json -->
| 10-3mm-MEDIUM-s89-A | 3.617489 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 2 |
<!-- source: runs/10-3mm-MEDIUM-s89-A/native/run/finalization/selection.json -->
| 11-3mm-MEDIUM-s89-D | 3.602887 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 3 |
<!-- source: runs/11-3mm-MEDIUM-s89-D/finalization/selection.json -->
| 12-3mm-MEDIUM-s89-B | 1.386593 | `comp01.Tile2D(L1,L2,4,8); comp05.Unroll(L2,8)` | 2 |
<!-- source: runs/12-3mm-MEDIUM-s89-B/finalization/selection.json -->
| 13-gemm-MEDIUM-s41-B | 2.856601 | `comp00.Parallelize(L0); comp00.Parallelize(L0); comp00.Parallelize(L0); comp01.Parallelize(L0); comp00.Reverse(L1); comp01.Tile2D(L1,L2,8,11); comp00.Fuse(comp01,L0); comp00.Reverse(L0)` | 5 |
<!-- source: runs/13-gemm-MEDIUM-s41-B/finalization/selection.json -->
| 14-gemm-MEDIUM-s41-D | 2.618396 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,48,44)` | 2 |
<!-- source: runs/14-gemm-MEDIUM-s41-D/finalization/selection.json -->
| 15-gemm-MEDIUM-s41-A | 1.309847 | `comp00.Parallelize(L0); comp01.Parallelize(L0)` | 1 |
<!-- source: runs/15-gemm-MEDIUM-s41-A/native/run/finalization/selection.json -->
| 16-gemm-MEDIUM-s41-C | 1.306189 | `comp00.Parallelize(L0); comp00.Parallelize(L0)` | 2 |
<!-- source: runs/16-gemm-MEDIUM-s41-C/finalization/selection.json -->
| 17-3mm-MEDIUM-s41-C | 3.623295 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0); comp01.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 3 |
<!-- source: runs/17-3mm-MEDIUM-s41-C/finalization/selection.json -->
| 18-3mm-MEDIUM-s41-A | 3.617060 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 1 |
<!-- source: runs/18-3mm-MEDIUM-s41-A/native/run/finalization/selection.json -->
| 19-3mm-MEDIUM-s41-B | 3.602332 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0); comp01.Parallelize(L0); comp01.Parallelize(L0); comp03.Parallelize(L0); comp05.Parallelize(L0)` | 2 |
<!-- source: runs/19-3mm-MEDIUM-s41-B/finalization/selection.json -->
| 20-3mm-MEDIUM-s41-D | 3.615183 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 3 |
<!-- source: runs/20-3mm-MEDIUM-s41-D/finalization/selection.json -->
| 21-3mm-MEDIUM-s17-A | 3.605784 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 1 |
<!-- source: runs/21-3mm-MEDIUM-s17-A/native/run/finalization/selection.json -->
| 22-3mm-MEDIUM-s17-B | 3.604942 | `comp01.Parallelize(L0); comp01.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0); comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 5 |
<!-- source: runs/22-3mm-MEDIUM-s17-B/finalization/selection.json -->
| 23-3mm-MEDIUM-s17-D | 3.625647 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 3 |
<!-- source: runs/23-3mm-MEDIUM-s17-D/finalization/selection.json -->
| 24-3mm-MEDIUM-s17-C | 3.547554 | `comp01.Parallelize(L0); comp01.Parallelize(L0); comp01.Unroll(L0,4); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 4 |
<!-- source: runs/24-3mm-MEDIUM-s17-C/finalization/selection.json -->

### 13-gemm-MEDIUM-s41-B vs 16-gemm-MEDIUM-s41-C
First exact request difference: HTTP 1; first parsed-response difference: HTTP 5; first raw-output difference: HTTP 5.
Run-local full state IDs are visible, despite identical system prompts and equivalent root state. State-ID masking is an analysis view only, not equality of actual prompts. Later measured feedback also differs. The archive cannot isolate pure sampling randomness from these input differences.

| HTTP | Same system | Same sampling | Same payload | Equal after ID masking | Same parsed action | B outcomes | C outcomes |
|---:|---|---|---|---|---|---|---|
| 1 | True | True | False | True | True | CONFIRMED | CONFIRMED |
| 2 | True | True | False | False | True | CONFIRMED | CONFIRMED |
| 3 | True | True | False | False | True | CONFIRMED | CONFIRMED |
| 4 | True | True | False | False | True | CONFIRMED | CONFIRMED |
| 5 | True | True | False | False | False | SCOPE_CONFLICT | SCOPE_CONFLICT |
| 6 | True | True | False | False | True | CONFIRMED | CONFIRMED |
| 7 | True | True | False | False | True | INVALID_SUBMISSION | INVALID_SUBMISSION |
| 8 | True | True | False | False | True | REVERT_INCUMBENT | REVERT_INCUMBENT |
| 9 | True | True | False | False | False | CONFIRMED | SCOPE_CONFLICT |
| 10 | True | True | False | False | False | CONFIRMED | STOP |

### 12-3mm-MEDIUM-s89-B vs 09-3mm-MEDIUM-s89-C
First exact request difference: HTTP 1; first parsed-response difference: HTTP 2; first raw-output difference: HTTP 1.
Run-local full state IDs are visible, despite identical system prompts and equivalent root state. State-ID masking is an analysis view only, not equality of actual prompts. Later measured feedback also differs. The archive cannot isolate pure sampling randomness from these input differences.

| HTTP | Same system | Same sampling | Same payload | Equal after ID masking | Same parsed action | B outcomes | C outcomes |
|---:|---|---|---|---|---|---|---|
| 1 | True | True | False | True | True | NO_PROPOSAL | NO_PROPOSAL |
| 2 | True | True | False | True | False | CONFIRMED | CONFIRMED |
| 3 | True | True | False | False | False | CONFIRMED | CONFIRMED |
| 4 | True | True | False | False | False | CONFIRMED | CONFIRMED |
| 5 | True | True | False | False | False | INVALID_SUBMISSION | CONFIRMED |
| 6 | True | True | False | False | False | CERTIFICATION_REJECTED | CONFIRMED |
| 7 | True | True | False | False | False | STRUCTURE_CONFLICT | CONFIRMED |
| 8 | True | True | False | False | False | STALE_ROLE | CERTIFICATION_REJECTED |
| 9 | True | True | False | False | True | REVERT_INCUMBENT | REVERT_INCUMBENT |
| 10 | True | True | False | False | False | CERTIFICATION_REJECTED | STALE_ROLE |
| 11 | True | True | False | False | False | CONFIRMED | REVERT_INCUMBENT |
| 12 | True | True | False | False | False | STRUCTURE_CONFLICT | CONFIRMED |
| 13 | True | True | False | False | True | STOP | STOP |

## 2–3. All five C parameter cohorts and subsequent feedback

| Run / cohort | HTTP | Parent prefix | Strictly faster non-original candidate ordinals | Comparison |
|---|---:|---|---|---|
| 01-gemm-MEDIUM-s17-C / c10 | 15 | `comp00.Parallelize(L0); comp00.Parallelize(L0); comp00.Parallelize(L0); comp01.Parallelize(L0)` | [] | COMPARABLE |
| 08-gemm-MEDIUM-s89-C / c1 | 2 | `ROOT` | [] | COMPARABLE |
| 08-gemm-MEDIUM-s89-C / c7 | 7 | `comp01.Tile2D(L1,L2,10,10)` | [] | UNKNOWN_NO_VALID_PAIR |
| 08-gemm-MEDIUM-s89-C / c13 | 11 | `comp01.Tile2D(L1,L2,10,10)` | [14, 16] | COMPARABLE |
| 24-3mm-MEDIUM-s17-C / c6 | 8 | `comp01.Parallelize(L0); comp01.Parallelize(L0)` | [] | COMPARABLE |

### 01-gemm-MEDIUM-s17-C / c10 — events line 64
Original Unroll(2) is fastest among measured choices; factor 220 fails native coordinate rebinding, factors 44/10 are slightly slower. Parent contains parallelization but no inner tile. No proof of parameter optimality.

| Candidate | Action | Status | VALID | Search speedup | ELF SHA-256 | Event line |
|---:|---|---|---|---:|---|---:|
| 10 | `comp00.Unroll(@S4.comp00.j,2)` | CONFIRMED | VALID | 1.3350652088369217 | 565e7c217762981ecfc7bd826accf572d22af7e27424e197d9fd1385d433bdf5 | 66 |
| 11 | `comp00.Unroll(@S4.comp00.j,220)` | CERTIFICATION_REJECTED | None | None | UNKNOWN | 68 |
| 12 | `comp00.Unroll(@S4.comp00.j,44)` | CONFIRMED | VALID | 1.3215770472265678 | c8e398f71955853cd98a70163019e2c8a315e1fa5f6ed0f44e9194fd7562d5ce | 70 |
| 13 | `comp00.Unroll(@S4.comp00.j,10)` | CONFIRMED | VALID | 1.3195131073736395 | 644a3753f2f6e18f0280b3b4a9b0787502b4b28b66c5dbbf3aeafd13b9745f4b | 72 |

Active/incumbent immediately after cohort:
```json
{
  "source": {
    "path": "runs/01-gemm-MEDIUM-s17-C/events.jsonl",
    "line": 73
  },
  "active": "state-be0f5c774de4731cab51e0a642bafff323640c0d44953a4abce77c6739dc4e3a",
  "incumbent": "state-be0f5c774de4731cab51e0a642bafff323640c0d44953a4abce77c6739dc4e3a"
}
```
Exact next semantic request (actual wire payload remains at next POST_RECEIPT /receipt/raw_request):
```json
{
  "state_id": "S5",
  "state_version": 5,
  "active_prefix": [
    "comp00.Parallelize(L0)",
    "comp00.Parallelize(L0)",
    "comp00.Parallelize(L0)",
    "comp01.Parallelize(L0)",
    "comp00.Unroll(L1,2)"
  ],
  "SCOPE_GROUPS": [
    {
      "kind": "shared",
      "members": [
        "C_init",
        "C_out"
      ],
      "roles": [
        {
          "id": "@S5.comp00.i",
          "receiver": "comp00",
          "computation": "C_init",
          "level": 0,
          "role": "i",
          "bounds": [
            0,
            200
          ],
          "schedule_level": 0
        },
        {
          "id": "@S5.comp01.i",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 0,
          "role": "i",
          "bounds": [
            0,
            200
          ],
          "schedule_level": 0
        }
      ]
    },
    {
      "kind": "private",
      "members": [
        "C_init"
      ],
      "roles": [
        {
          "id": "@S5.comp00.j.outer",
          "receiver": "comp00",
          "computation": "C_init",
          "level": 1,
          "role": "j.outer",
          "bounds": [
            0,
            110
          ],
          "schedule_level": 1
        },
        {
          "id": "@S5.comp00.j.inner",
          "receiver": "comp00",
          "computation": "C_init",
          "level": 2,
          "role": "j.inner",
          "bounds": [
            0,
            2
          ],
          "schedule_level": 2
        }
      ]
    },
    {
      "kind": "private",
      "members": [
        "C_out"
      ],
      "roles": [
        {
          "id": "@S5.comp01.k",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 1,
          "role": "k",
          "bounds": [
            0,
            240
          ],
          "schedule_level": 1
        },
        {
          "id": "@S5.comp01.j_0",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 2,
          "role": "j_0",
          "bounds": [
            0,
            220
          ],
          "schedule_level": 2
        }
      ]
    }
  ],
  "operations": [
    "Parallelize",
    "Reverse",
    "Interchange",
    "Skew",
    "Tile2D",
    "Tile3D",
    "Unroll",
    "Fuse"
  ],
  "grammar": "receiver.Op(@axis,...). Parallelize/Reverse: one axis (Parallelize L0/L1 only). Interchange: two distinct axes. Skew: two consecutive axes. Tile2D/Tile3D: two/three consecutive axes then one positive integer size per axis. Unroll: one axis then factor >=2 within static extent. Fuse(otherReceiver,@receiverAxis): same level in both. Copy role IDs from this state and receiver. All actions require native verification.",
  "response": {
    "control": "APPLY_DELTA",
    "base_state_id": "S5",
    "state_version": 5,
    "deltas": [
      "<one action string>"
    ]
  },
  "batch": "1 action or 2-3 independent Parallelize actions in order",
  "parent_id": "state-be0f5c774de4731cab51e0a642bafff323640c0d44953a4abce77c6739dc4e3a",
  "controls": [
    "APPLY_DELTA",
    "REVERT_INCUMBENT",
    "RESET_ROOT",
    "STOP"
  ],
  "active_state": {
    "node_id": "state-be0f5c774de4731cab51e0a642bafff323640c0d44953a4abce77c6739dc4e3a",
    "state_id": "S5",
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 1.914024,
      "candidate_ms": 1.42312,
      "speedup": 1.3350652088369217
    }
  },
  "incumbent_state": {
    "node_id": "state-be0f5c774de4731cab51e0a642bafff323640c0d44953a4abce77c6739dc4e3a",
    "state_id": "S5",
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 1.914024,
      "candidate_ms": 1.42312,
      "speedup": 1.3350652088369217
    }
  },
  "root_state": {
    "node_id": "state-fc094df6325ef6f29ff2ba9826345d76a880f22f0e94554ead9dd868f68fbf0d",
    "state_id": "S0"
  },
  "last_outcome": {
    "base_state_id": "S4",
    "status": "CONFIRMED",
    "new_state_id": "S5",
    "transition_status": "CERTIFIED",
    "rolled_back": false,
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 1.914024,
      "candidate_ms": 1.42312,
      "speedup": 1.3350652088369217
    }
  }
}
```
Later rejection rounds: HTTP 16 (STRUCTURE_CONFLICT), HTTP 17 (STRUCTURE_CONFLICT), HTTP 19 (STRUCTURE_CONFLICT), HTTP 21 (STRUCTURE_CONFLICT), HTTP 23 (STRUCTURE_CONFLICT), HTTP 25 (STRUCTURE_CONFLICT), HTTP 26 (STRUCTURE_CONFLICT), HTTP 28 (STRUCTURE_CONFLICT). Causation remains UNKNOWN.

### 08-gemm-MEDIUM-s89-C / c1 — events line 7
All certify. Original (10,10) is 1.676x; tested boundary-cover points are 0.766–0.998x. (240,220) is byte-identical to baseline. This is observed weakness of these specific points on this parent, not an illegal scope.

| Candidate | Action | Status | VALID | Search speedup | ELF SHA-256 | Event line |
|---:|---|---|---|---:|---|---:|
| 1 | `comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,10,10)` | CONFIRMED | VALID | 1.6757213179547987 | 3b7bed9b94f918aaf67ec7de0abdc870457ed9ba3cb65d0cebfadf9ad3cb9905 | 9 |
| 2 | `comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,240,220)` | UNCONFIRMED | VALID | 0.9978554920145781 | fb7cc6011f848cd894b6b67e1c209eb490a0cfc83919ab060f9c7ab9771cd5ed | 11 |
| 3 | `comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,240,2)` | CONFIRMED | VALID | 0.7659348237938183 | 239ee430eef502026643df3e6d44e3d2503efdd68f004215f0729c250d1b8255 | 13 |
| 4 | `comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,2,220)` | UNCONFIRMED | VALID | 0.979990061814287 | 6b593fe1536d3774032552cd13e80fffb82103f2c374485eaa77e7814f47e138 | 15 |

Active/incumbent immediately after cohort:
```json
{
  "source": {
    "path": "runs/08-gemm-MEDIUM-s89-C/events.jsonl",
    "line": 16
  },
  "active": "state-ac7defb92ffe42f929042e2d98a558c2429a5598c5d20a08fac6a1a6f105d23e",
  "incumbent": "state-ac7defb92ffe42f929042e2d98a558c2429a5598c5d20a08fac6a1a6f105d23e"
}
```
Exact next semantic request (actual wire payload remains at next POST_RECEIPT /receipt/raw_request):
```json
{
  "state_id": "S1",
  "state_version": 1,
  "active_prefix": [
    "comp01.Tile2D(L1,L2,10,10)"
  ],
  "SCOPE_GROUPS": [
    {
      "kind": "shared",
      "members": [
        "C_init",
        "C_out"
      ],
      "roles": [
        {
          "id": "@S1.comp00.i",
          "receiver": "comp00",
          "computation": "C_init",
          "level": 0,
          "role": "i",
          "bounds": [
            0,
            200
          ],
          "schedule_level": 0
        },
        {
          "id": "@S1.comp01.i",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 0,
          "role": "i",
          "bounds": [
            0,
            200
          ],
          "schedule_level": 0
        }
      ]
    },
    {
      "kind": "private",
      "members": [
        "C_init"
      ],
      "roles": [
        {
          "id": "@S1.comp00.j",
          "receiver": "comp00",
          "computation": "C_init",
          "level": 1,
          "role": "j",
          "bounds": [
            0,
            220
          ],
          "schedule_level": 1
        }
      ]
    },
    {
      "kind": "private",
      "members": [
        "C_out"
      ],
      "roles": [
        {
          "id": "@S1.comp01.k.outer",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 1,
          "role": "k.outer",
          "bounds": [
            0,
            24
          ],
          "schedule_level": 1
        },
        {
          "id": "@S1.comp01.j_0.outer",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 2,
          "role": "j_0.outer",
          "bounds": [
            0,
            22
          ],
          "schedule_level": 2
        },
        {
          "id": "@S1.comp01.k.inner",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 3,
          "role": "k.inner",
          "bounds": [
            0,
            10
          ],
          "schedule_level": 3
        },
        {
          "id": "@S1.comp01.j_0.inner",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 4,
          "role": "j_0.inner",
          "bounds": [
            0,
            10
          ],
          "schedule_level": 4
        }
      ]
    }
  ],
  "operations": [
    "Parallelize",
    "Reverse",
    "Interchange",
    "Skew",
    "Tile2D",
    "Tile3D",
    "Unroll",
    "Fuse"
  ],
  "grammar": "receiver.Op(@axis,...). Parallelize/Reverse: one axis (Parallelize L0/L1 only). Interchange: two distinct axes. Skew: two consecutive axes. Tile2D/Tile3D: two/three consecutive axes then one positive integer size per axis. Unroll: one axis then factor >=2 within static extent. Fuse(otherReceiver,@receiverAxis): same level in both. Copy role IDs from this state and receiver. All actions require native verification.",
  "response": {
    "control": "APPLY_DELTA",
    "base_state_id": "S1",
    "state_version": 1,
    "deltas": [
      "<one action string>"
    ]
  },
  "batch": "1 action or 2-3 independent Parallelize actions in order",
  "parent_id": "state-ac7defb92ffe42f929042e2d98a558c2429a5598c5d20a08fac6a1a6f105d23e",
  "controls": [
    "APPLY_DELTA",
    "REVERT_INCUMBENT",
    "RESET_ROOT",
    "STOP"
  ],
  "active_state": {
    "node_id": "state-ac7defb92ffe42f929042e2d98a558c2429a5598c5d20a08fac6a1a6f105d23e",
    "state_id": "S1",
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 1.912117,
      "candidate_ms": 1.141071,
      "speedup": 1.6757213179547987
    }
  },
  "incumbent_state": {
    "node_id": "state-ac7defb92ffe42f929042e2d98a558c2429a5598c5d20a08fac6a1a6f105d23e",
    "state_id": "S1",
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 1.912117,
      "candidate_ms": 1.141071,
      "speedup": 1.6757213179547987
    }
  },
  "root_state": {
    "node_id": "state-8c967df3dfdd4c248df93d78b9e308df6d6c38f23c9db9d9bd718e61b79c6f17",
    "state_id": "S0"
  },
  "last_outcome": {
    "base_state_id": "S0",
    "status": "CONFIRMED",
    "new_state_id": "S1",
    "transition_status": "CERTIFIED",
    "rolled_back": false,
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 1.912117,
      "candidate_ms": 1.141071,
      "speedup": 1.6757213179547987
    }
  }
}
```
Later rejection rounds: HTTP 3 (STRUCTURE_CONFLICT), HTTP 5 (STRUCTURE_CONFLICT), HTTP 7 (CONFIRMED/CERTIFICATION_REJECTED/CERTIFICATION_REJECTED/CERTIFICATION_REJECTED), HTTP 8 (STRUCTURE_CONFLICT), HTTP 10 (SCOPE_CONFLICT), HTTP 11 (CONFIRMED/CONFIRMED/CERTIFICATION_REJECTED/CONFIRMED), HTTP 12 (STRUCTURE_CONFLICT). Causation remains UNKNOWN.

### 08-gemm-MEDIUM-s89-C / c7 — events line 31
Original nested Tile3D is VALID but 0.507x. All three alternatives are native illegal and have UNKNOWN performance; they cannot be called slow.

| Candidate | Action | Status | VALID | Search speedup | ELF SHA-256 | Event line |
|---:|---|---|---|---:|---|---:|
| 7 | `comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,10,10,10)` | CONFIRMED | VALID | 0.5072314656946323 | afb394b29ea14aaf85fa0e0d5a884da3abc9e91f363bae3336680fa9b6bf2895 | 33 |
| 8 | `comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,2,2,2)` | CERTIFICATION_REJECTED | None | None | UNKNOWN | 35 |
| 9 | `comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,24,4,2)` | CERTIFICATION_REJECTED | None | None | UNKNOWN | 37 |
| 10 | `comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,4,22,2)` | CERTIFICATION_REJECTED | None | None | UNKNOWN | 39 |

Active/incumbent immediately after cohort:
```json
{
  "source": {
    "path": "runs/08-gemm-MEDIUM-s89-C/events.jsonl",
    "line": 40
  },
  "active": "state-ff2763bf4a93507de3e487d5fdd112dbfda3fef066f6adf7392a62240be51202",
  "incumbent": "state-ac7defb92ffe42f929042e2d98a558c2429a5598c5d20a08fac6a1a6f105d23e"
}
```
Exact next semantic request (actual wire payload remains at next POST_RECEIPT /receipt/raw_request):
```json
{
  "state_id": "S2",
  "state_version": 2,
  "active_prefix": [
    "comp01.Tile2D(L1,L2,10,10)",
    "comp01.Tile3D(L1,L2,L3,10,10,10)"
  ],
  "SCOPE_GROUPS": [
    {
      "kind": "shared",
      "members": [
        "C_init",
        "C_out"
      ],
      "roles": [
        {
          "id": "@S2.comp00.i",
          "receiver": "comp00",
          "computation": "C_init",
          "level": 0,
          "role": "i",
          "bounds": [
            0,
            200
          ],
          "schedule_level": 0
        },
        {
          "id": "@S2.comp01.i",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 0,
          "role": "i",
          "bounds": [
            0,
            200
          ],
          "schedule_level": 0
        }
      ]
    },
    {
      "kind": "private",
      "members": [
        "C_init"
      ],
      "roles": [
        {
          "id": "@S2.comp00.j",
          "receiver": "comp00",
          "computation": "C_init",
          "level": 1,
          "role": "j",
          "bounds": [
            0,
            220
          ],
          "schedule_level": 1
        }
      ]
    },
    {
      "kind": "private",
      "members": [
        "C_out"
      ],
      "roles": [
        {
          "id": "@S2.comp01.k.outer.outer",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 1,
          "role": "k.outer.outer",
          "bounds": [
            0,
            3
          ],
          "schedule_level": 1
        },
        {
          "id": "@S2.comp01.j_0.outer.outer",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 2,
          "role": "j_0.outer.outer",
          "bounds": [
            0,
            3
          ],
          "schedule_level": 2
        },
        {
          "id": "@S2.comp01.k.outer.inner",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 3,
          "role": "k.outer.inner",
          "bounds": [
            0,
            "min(9, -10 * c3 + 23)"
          ],
          "schedule_level": 4
        },
        {
          "id": "@S2.comp01.j_0.outer.inner",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 4,
          "role": "j_0.outer.inner",
          "bounds": [
            0,
            "min(9, -10 * c5 + 21)"
          ],
          "schedule_level": 5
        },
        {
          "id": "@S2.comp01.k.inner.inner",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 5,
          "role": "k.inner.inner",
          "bounds": [
            0,
            10
          ],
          "schedule_level": 6
        },
        {
          "id": "@S2.comp01.j_0.inner",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 6,
          "role": "j_0.inner",
          "bounds": [
            0,
            10
          ],
          "schedule_level": 7
        }
      ]
    }
  ],
  "operations": [
    "Parallelize",
    "Reverse",
    "Interchange",
    "Skew",
    "Tile2D",
    "Tile3D",
    "Unroll",
    "Fuse"
  ],
  "grammar": "receiver.Op(@axis,...). Parallelize/Reverse: one axis (Parallelize L0/L1 only). Interchange: two distinct axes. Skew: two consecutive axes. Tile2D/Tile3D: two/three consecutive axes then one positive integer size per axis. Unroll: one axis then factor >=2 within static extent. Fuse(otherReceiver,@receiverAxis): same level in both. Copy role IDs from this state and receiver. All actions require native verification.",
  "response": {
    "control": "APPLY_DELTA",
    "base_state_id": "S2",
    "state_version": 2,
    "deltas": [
      "<one action string>"
    ]
  },
  "batch": "1 action or 2-3 independent Parallelize actions in order",
  "parent_id": "state-ff2763bf4a93507de3e487d5fdd112dbfda3fef066f6adf7392a62240be51202",
  "controls": [
    "APPLY_DELTA",
    "REVERT_INCUMBENT",
    "RESET_ROOT",
    "STOP"
  ],
  "active_state": {
    "node_id": "state-ff2763bf4a93507de3e487d5fdd112dbfda3fef066f6adf7392a62240be51202",
    "state_id": "S2",
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 1.899004,
      "candidate_ms": 3.74198,
      "speedup": 0.5072314656946323
    }
  },
  "incumbent_state": {
    "node_id": "state-ac7defb92ffe42f929042e2d98a558c2429a5598c5d20a08fac6a1a6f105d23e",
    "state_id": "S1",
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 1.912117,
      "candidate_ms": 1.141071,
      "speedup": 1.6757213179547987
    }
  },
  "root_state": {
    "node_id": "state-8c967df3dfdd4c248df93d78b9e308df6d6c38f23c9db9d9bd718e61b79c6f17",
    "state_id": "S0"
  },
  "last_outcome": {
    "base_state_id": "S1",
    "status": "CONFIRMED",
    "new_state_id": "S2",
    "transition_status": "CERTIFIED",
    "rolled_back": false,
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 1.899004,
      "candidate_ms": 3.74198,
      "speedup": 0.5072314656946323
    }
  }
}
```
Later rejection rounds: HTTP 8 (STRUCTURE_CONFLICT), HTTP 10 (SCOPE_CONFLICT), HTTP 11 (CONFIRMED/CONFIRMED/CERTIFICATION_REJECTED/CONFIRMED), HTTP 12 (STRUCTURE_CONFLICT). Causation remains UNKNOWN.

### 08-gemm-MEDIUM-s89-C / c13 — events line 52
Unroll(2)/(4) beat original Unroll(10), but remain below the 1.676x parent/incumbent. Factor 22 fails coordinate witness. Selected non-original changes active, not incumbent.

| Candidate | Action | Status | VALID | Search speedup | ELF SHA-256 | Event line |
|---:|---|---|---|---:|---|---:|
| 13 | `comp01.Unroll(@S1.comp01.j_0.outer,10)` | CONFIRMED | VALID | 0.9094955347569007 | b7a3357444331a6d458013dd6482dfacc4f93fb6572248ddc65b6647ed0f52d8 | 54 |
| 14 | `comp01.Unroll(@S1.comp01.j_0.outer,2)` | CONFIRMED | VALID | 1.4794375683284082 | f6cdb535cbfaac03368398400373226601e87627374c37e669799f9e9c93ef85 | 56 |
| 15 | `comp01.Unroll(@S1.comp01.j_0.outer,22)` | CERTIFICATION_REJECTED | None | None | UNKNOWN | 58 |
| 16 | `comp01.Unroll(@S1.comp01.j_0.outer,4)` | CONFIRMED | VALID | 1.1527117696813183 | c7c67d83d344ba93d5d48158a8fec76fb34478cf98ab2907a023d6283023ef7b | 60 |

Active/incumbent immediately after cohort:
```json
{
  "source": {
    "path": "runs/08-gemm-MEDIUM-s89-C/events.jsonl",
    "line": 61
  },
  "active": "state-5d39988649c09ea89faabe706f9b691e75d67802631d1c20c42c154b3c87aecd",
  "incumbent": "state-ac7defb92ffe42f929042e2d98a558c2429a5598c5d20a08fac6a1a6f105d23e"
}
```
Exact next semantic request (actual wire payload remains at next POST_RECEIPT /receipt/raw_request):
```json
{
  "state_id": "S3",
  "state_version": 3,
  "active_prefix": [
    "comp01.Tile2D(L1,L2,10,10)",
    "comp01.Unroll(L2,2)"
  ],
  "SCOPE_GROUPS": [
    {
      "kind": "shared",
      "members": [
        "C_init",
        "C_out"
      ],
      "roles": [
        {
          "id": "@S3.comp00.i",
          "receiver": "comp00",
          "computation": "C_init",
          "level": 0,
          "role": "i",
          "bounds": [
            0,
            200
          ],
          "schedule_level": 0
        },
        {
          "id": "@S3.comp01.i",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 0,
          "role": "i",
          "bounds": [
            0,
            200
          ],
          "schedule_level": 0
        }
      ]
    },
    {
      "kind": "private",
      "members": [
        "C_init"
      ],
      "roles": [
        {
          "id": "@S3.comp00.j",
          "receiver": "comp00",
          "computation": "C_init",
          "level": 1,
          "role": "j",
          "bounds": [
            0,
            220
          ],
          "schedule_level": 1
        }
      ]
    },
    {
      "kind": "private",
      "members": [
        "C_out"
      ],
      "roles": [
        {
          "id": "@S3.comp01.k.outer",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 1,
          "role": "k.outer",
          "bounds": [
            0,
            24
          ],
          "schedule_level": 1
        },
        {
          "id": "@S3.comp01.j_0.outer.outer",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 2,
          "role": "j_0.outer.outer",
          "bounds": [
            0,
            11
          ],
          "schedule_level": 2
        },
        {
          "id": "@S3.comp01.j_0.outer.inner",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 3,
          "role": "j_0.outer.inner",
          "bounds": [
            0,
            2
          ],
          "schedule_level": 3
        },
        {
          "id": "@S3.comp01.k.inner",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 4,
          "role": "k.inner",
          "bounds": [
            0,
            10
          ],
          "schedule_level": 4
        },
        {
          "id": "@S3.comp01.j_0.inner",
          "receiver": "comp01",
          "computation": "C_out",
          "level": 5,
          "role": "j_0.inner",
          "bounds": [
            0,
            10
          ],
          "schedule_level": 5
        }
      ]
    }
  ],
  "operations": [
    "Parallelize",
    "Reverse",
    "Interchange",
    "Skew",
    "Tile2D",
    "Tile3D",
    "Unroll",
    "Fuse"
  ],
  "grammar": "receiver.Op(@axis,...). Parallelize/Reverse: one axis (Parallelize L0/L1 only). Interchange: two distinct axes. Skew: two consecutive axes. Tile2D/Tile3D: two/three consecutive axes then one positive integer size per axis. Unroll: one axis then factor >=2 within static extent. Fuse(otherReceiver,@receiverAxis): same level in both. Copy role IDs from this state and receiver. All actions require native verification.",
  "response": {
    "control": "APPLY_DELTA",
    "base_state_id": "S3",
    "state_version": 3,
    "deltas": [
      "<one action string>"
    ]
  },
  "batch": "1 action or 2-3 independent Parallelize actions in order",
  "parent_id": "state-5d39988649c09ea89faabe706f9b691e75d67802631d1c20c42c154b3c87aecd",
  "controls": [
    "APPLY_DELTA",
    "REVERT_INCUMBENT",
    "RESET_ROOT",
    "STOP"
  ],
  "active_state": {
    "node_id": "state-5d39988649c09ea89faabe706f9b691e75d67802631d1c20c42c154b3c87aecd",
    "state_id": "S3",
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 1.906157,
      "candidate_ms": 1.287937,
      "speedup": 1.4794375683284082
    }
  },
  "incumbent_state": {
    "node_id": "state-ac7defb92ffe42f929042e2d98a558c2429a5598c5d20a08fac6a1a6f105d23e",
    "state_id": "S1",
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 1.912117,
      "candidate_ms": 1.141071,
      "speedup": 1.6757213179547987
    }
  },
  "root_state": {
    "node_id": "state-8c967df3dfdd4c248df93d78b9e308df6d6c38f23c9db9d9bd718e61b79c6f17",
    "state_id": "S0"
  },
  "last_outcome": {
    "base_state_id": "S1",
    "status": "CONFIRMED",
    "new_state_id": "S3",
    "transition_status": "CERTIFIED",
    "rolled_back": false,
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 1.906157,
      "candidate_ms": 1.287937,
      "speedup": 1.4794375683284082
    }
  }
}
```
Later rejection rounds: HTTP 12 (STRUCTURE_CONFLICT). Causation remains UNKNOWN.

### 24-3mm-MEDIUM-s17-C / c6 — events line 34
Original outer Unroll(4) wins; 180 fails coordinate witness, 36/9 are slower. Factor 9 slightly exceeds prior incumbent but loses to original. Only first region is parallel in this parent.

| Candidate | Action | Status | VALID | Search speedup | ELF SHA-256 | Event line |
|---:|---|---|---|---:|---|---:|
| 6 | `comp01.Unroll(@S2.comp01.i,4)` | CONFIRMED | VALID | 1.28174349384092 | 42d3dc030106df3f2d1cc2264acbbb3006387e5b8d13c511b9265177a2b031d1 | 36 |
| 7 | `comp01.Unroll(@S2.comp01.i,180)` | CERTIFICATION_REJECTED | None | None | UNKNOWN | 38 |
| 8 | `comp01.Unroll(@S2.comp01.i,36)` | CONFIRMED | VALID | 1.2089505125711715 | 5d39d0783abeee223ec7d76b0f475e5f40f9b89d0fdba2562cf658e007d55b55 | 40 |
| 9 | `comp01.Unroll(@S2.comp01.i,9)` | CONFIRMED | VALID | 1.2775257176976176 | e8232dadb92d98bda32a6ac352268fcdfb71d8f515c05ed60a42014925bdcb69 | 42 |

Active/incumbent immediately after cohort:
```json
{
  "source": {
    "path": "runs/24-3mm-MEDIUM-s17-C/events.jsonl",
    "line": 43
  },
  "active": "state-8e6e5556c6a513ac0ebe70003094cb1eb6ba19837f805dc1d9bbfbe51fa2fc81",
  "incumbent": "state-8e6e5556c6a513ac0ebe70003094cb1eb6ba19837f805dc1d9bbfbe51fa2fc81"
}
```
Exact next semantic request (actual wire payload remains at next POST_RECEIPT /receipt/raw_request):
```json
{
  "state_id": "S3",
  "state_version": 3,
  "active_prefix": [
    "comp01.Parallelize(L0)",
    "comp01.Parallelize(L0)",
    "comp01.Unroll(L0,4)"
  ],
  "SCOPE_GROUPS": [
    {
      "kind": "shared",
      "members": [
        "AB",
        "AB_init"
      ],
      "roles": [
        {
          "id": "@S3.comp00.i.outer",
          "receiver": "comp00",
          "computation": "AB_init",
          "level": 0,
          "role": "i.outer",
          "bounds": [
            0,
            45
          ],
          "schedule_level": 0
        },
        {
          "id": "@S3.comp00.i.inner",
          "receiver": "comp00",
          "computation": "AB_init",
          "level": 1,
          "role": "i.inner",
          "bounds": [
            0,
            4
          ],
          "schedule_level": 1
        },
        {
          "id": "@S3.comp00.l",
          "receiver": "comp00",
          "computation": "AB_init",
          "level": 2,
          "role": "l",
          "bounds": [
            0,
            190
          ],
          "schedule_level": 2
        },
        {
          "id": "@S3.comp01.i.outer",
          "receiver": "comp01",
          "computation": "AB",
          "level": 0,
          "role": "i.outer",
          "bounds": [
            0,
            45
          ],
          "schedule_level": 0
        },
        {
          "id": "@S3.comp01.i.inner",
          "receiver": "comp01",
          "computation": "AB",
          "level": 1,
          "role": "i.inner",
          "bounds": [
            0,
            4
          ],
          "schedule_level": 1
        },
        {
          "id": "@S3.comp01.l",
          "receiver": "comp01",
          "computation": "AB",
          "level": 2,
          "role": "l",
          "bounds": [
            0,
            190
          ],
          "schedule_level": 2
        }
      ]
    },
    {
      "kind": "private",
      "members": [
        "AB"
      ],
      "roles": [
        {
          "id": "@S3.comp01.k",
          "receiver": "comp01",
          "computation": "AB",
          "level": 3,
          "role": "k",
          "bounds": [
            0,
            200
          ],
          "schedule_level": 3
        }
      ]
    },
    {
      "kind": "shared",
      "members": [
        "CD",
        "CD_init"
      ],
      "roles": [
        {
          "id": "@S3.comp02.l_1",
          "receiver": "comp02",
          "computation": "CD_init",
          "level": 0,
          "role": "l_1",
          "bounds": [
            0,
            190
          ],
          "schedule_level": 0
        },
        {
          "id": "@S3.comp02.m",
          "receiver": "comp02",
          "computation": "CD_init",
          "level": 1,
          "role": "m",
          "bounds": [
            0,
            210
          ],
          "schedule_level": 1
        },
        {
          "id": "@S3.comp03.l_1",
          "receiver": "comp03",
          "computation": "CD",
          "level": 0,
          "role": "l_1",
          "bounds": [
            0,
            190
          ],
          "schedule_level": 0
        },
        {
          "id": "@S3.comp03.m",
          "receiver": "comp03",
          "computation": "CD",
          "level": 1,
          "role": "m",
          "bounds": [
            0,
            210
          ],
          "schedule_level": 1
        }
      ]
    },
    {
      "kind": "private",
      "members": [
        "CD"
      ],
      "roles": [
        {
          "id": "@S3.comp03.j",
          "receiver": "comp03",
          "computation": "CD",
          "level": 2,
          "role": "j",
          "bounds": [
            0,
            220
          ],
          "schedule_level": 2
        }
      ]
    },
    {
      "kind": "shared",
      "members": [
        "E",
        "E_init"
      ],
      "roles": [
        {
          "id": "@S3.comp04.i_1",
          "receiver": "comp04",
          "computation": "E_init",
          "level": 0,
          "role": "i_1",
          "bounds": [
            0,
            180
          ],
          "schedule_level": 0
        },
        {
          "id": "@S3.comp04.m_1",
          "receiver": "comp04",
          "computation": "E_init",
          "level": 1,
          "role": "m_1",
          "bounds": [
            0,
            210
          ],
          "schedule_level": 1
        },
        {
          "id": "@S3.comp05.i_1",
          "receiver": "comp05",
          "computation": "E",
          "level": 0,
          "role": "i_1",
          "bounds": [
            0,
            180
          ],
          "schedule_level": 0
        },
        {
          "id": "@S3.comp05.m_1",
          "receiver": "comp05",
          "computation": "E",
          "level": 1,
          "role": "m_1",
          "bounds": [
            0,
            210
          ],
          "schedule_level": 1
        }
      ]
    },
    {
      "kind": "private",
      "members": [
        "E"
      ],
      "roles": [
        {
          "id": "@S3.comp05.l_3",
          "receiver": "comp05",
          "computation": "E",
          "level": 2,
          "role": "l_3",
          "bounds": [
            0,
            190
          ],
          "schedule_level": 2
        }
      ]
    }
  ],
  "operations": [
    "Parallelize",
    "Reverse",
    "Interchange",
    "Skew",
    "Tile2D",
    "Tile3D",
    "Unroll",
    "Fuse"
  ],
  "grammar": "receiver.Op(@axis,...). Parallelize/Reverse: one axis (Parallelize L0/L1 only). Interchange: two distinct axes. Skew: two consecutive axes. Tile2D/Tile3D: two/three consecutive axes then one positive integer size per axis. Unroll: one axis then factor >=2 within static extent. Fuse(otherReceiver,@receiverAxis): same level in both. Copy role IDs from this state and receiver. All actions require native verification.",
  "response": {
    "control": "APPLY_DELTA",
    "base_state_id": "S3",
    "state_version": 3,
    "deltas": [
      "<one action string>"
    ]
  },
  "batch": "1 action or 2-3 independent Parallelize actions in order",
  "parent_id": "state-8e6e5556c6a513ac0ebe70003094cb1eb6ba19837f805dc1d9bbfbe51fa2fc81",
  "controls": [
    "APPLY_DELTA",
    "REVERT_INCUMBENT",
    "RESET_ROOT",
    "STOP"
  ],
  "active_state": {
    "node_id": "state-8e6e5556c6a513ac0ebe70003094cb1eb6ba19837f805dc1d9bbfbe51fa2fc81",
    "state_id": "S3",
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 9.19199,
      "candidate_ms": 7.099152,
      "speedup": 1.28174349384092
    }
  },
  "incumbent_state": {
    "node_id": "state-8e6e5556c6a513ac0ebe70003094cb1eb6ba19837f805dc1d9bbfbe51fa2fc81",
    "state_id": "S3",
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 9.19199,
      "candidate_ms": 7.099152,
      "speedup": 1.28174349384092
    }
  },
  "root_state": {
    "node_id": "state-36ec131e21131237e4eb959157613b507017e0fd26d0ea9a405ce432cd402758",
    "state_id": "S0"
  },
  "last_outcome": {
    "base_state_id": "S2",
    "status": "CONFIRMED",
    "new_state_id": "S3",
    "transition_status": "CERTIFIED",
    "rolled_back": false,
    "performance": {
      "status": "CONFIRMED",
      "baseline_ms": 9.19199,
      "candidate_ms": 7.099152,
      "speedup": 1.28174349384092
    }
  }
}
```
Later rejection rounds: HTTP 13 (STRUCTURE_CONFLICT), HTTP 14 (STRUCTURE_CONFLICT), HTTP 17 (STRUCTURE_CONFLICT), HTTP 22 (STRUCTURE_CONFLICT), HTTP 23 (STRUCTURE_CONFLICT), HTTP 25 (STRUCTURE_CONFLICT), HTTP 28 (STRUCTURE_CONFLICT). Causation remains UNKNOWN.

## 4. Early STOP (raw reasons, not inferred motives)

| Run | HTTP | Remaining HTTP/candidates | Last-three statuses | Reason visibility |
|---|---:|---|---|---|
| 01-gemm-MEDIUM-s17-C | 29 | 1/9 | STRUCTURE_CONFLICT; REVERT_INCUMBENT; STRUCTURE_CONFLICT | BARE_STOP_NO_REASON |

STOP source: `runs/01-gemm-MEDIUM-s17-C/events.jsonl:114`
```text
```json
{
  "control":"STOP"
}
```
```
| 03-gemm-MEDIUM-s17-B | 29 | 1/12 | STRUCTURE_CONFLICT; REVERT_INCUMBENT; STRUCTURE_CONFLICT | BARE_STOP_NO_REASON |

STOP source: `runs/03-gemm-MEDIUM-s17-B/events.jsonl:108`
```text
```json
{
  "control":"STOP"
}
```
```
| 04-gemm-MEDIUM-s17-A | 6 | 24/25 | rebind_required; UNCONFIRMED; NOISY_RETRY_EXHAUSTED | BARE_STOP_NO_REASON |

STOP source: `runs/04-gemm-MEDIUM-s17-A/events.jsonl:23`
```text
<schedule>STOP</schedule>
```
| 05-gemm-MEDIUM-s89-B | 13 | 17/21 | SCOPE_CONFLICT; STRUCTURE_CONFLICT; STRUCTURE_CONFLICT | BARE_STOP_NO_REASON |

STOP source: `runs/05-gemm-MEDIUM-s89-B/events.jsonl:48`
```text
```json
{"control":"STOP"}
```
```
| 06-gemm-MEDIUM-s89-A | 2 | 28/29 | UNCONFIRMED | RAW_TEXT_AVAILABLE |

STOP source: `runs/06-gemm-MEDIUM-s89-A/events.jsonl:7`
```text
Reasoning: Confirm if fusion helps and explore further optimizations.
<Schedule>STOP</Schedule>
```
| 08-gemm-MEDIUM-s89-C | 13 | 17/13 | SCOPE_CONFLICT; CONFIRMED,CONFIRMED,CERTIFICATION_REJECTED,CONFIRMED; STRUCTURE_CONFLICT | BARE_STOP_NO_REASON |

STOP source: `runs/08-gemm-MEDIUM-s89-C/events.jsonl:66`
```text
```json
{"control":"STOP"}
```
```
| 09-3mm-MEDIUM-s89-C | 13 | 17/21 | STALE_ROLE; REVERT_INCUMBENT; CONFIRMED | BARE_STOP_NO_REASON |

STOP source: `runs/09-3mm-MEDIUM-s89-C/events.jsonl:63`
```text
```json
{"control":"STOP"}
```
```
| 12-3mm-MEDIUM-s89-B | 13 | 17/20 | CERTIFICATION_REJECTED; CONFIRMED; STRUCTURE_CONFLICT | BARE_STOP_NO_REASON |

STOP source: `runs/12-3mm-MEDIUM-s89-B/events.jsonl:57`
```text
```json
{"control":"STOP"}
```
```
| 13-gemm-MEDIUM-s41-B | 24 | 6/12 | REVERT_INCUMBENT; BATCH_NOT_INDEPENDENT; INVALID_SUBMISSION | BARE_STOP_NO_REASON |

STOP source: `runs/13-gemm-MEDIUM-s41-B/events.jsonl:99`
```text
```json
{"control":"STOP"}
```
```
| 16-gemm-MEDIUM-s41-C | 10 | 20/22 | INVALID_SUBMISSION; REVERT_INCUMBENT; SCOPE_CONFLICT | BARE_STOP_NO_REASON |

STOP source: `runs/16-gemm-MEDIUM-s41-C/events.jsonl:45`
```text
```json
{
  "control":"STOP"
}
```
```
| 17-3mm-MEDIUM-s41-C | 10 | 20/23 | INVALID_SUBMISSION; REVERT_INCUMBENT; CONFIRMED | BARE_STOP_NO_REASON |

STOP source: `runs/17-3mm-MEDIUM-s41-C/events.jsonl:45`
```text
```json
{
  "control":"STOP"
}
```
```
| 18-3mm-MEDIUM-s41-A | 30 | 0/4 | DECISION_REJECTED; CONFIRMED; CONFIRMED | RAW_TEXT_AVAILABLE |

STOP source: `runs/18-3mm-MEDIUM-s41-A/events.jsonl:116`
```text
Reasoning: Confirm that the best confirmed configurations have been reached by checking the "Confirmed" status. We should focus on optimizing further by reducing memory access conflicts and improving data locality.

Final configuration seems optimized based on confirmed runs. No further improvements observed.

<schedule>STOP</schedule>
```
| 19-3mm-MEDIUM-s41-B | 5 | 25/27 | CONFIRMED; CONFIRMED; CONFIRMED | BARE_STOP_NO_REASON |

STOP source: `runs/19-3mm-MEDIUM-s41-B/events.jsonl:24`
```text
```json
{
  "control":"STOP"
}
```
```
| 21-3mm-MEDIUM-s17-A | 5 | 25/26 | UNCONFIRMED; UNCONFIRMED; UNCONFIRMED | RAW_TEXT_AVAILABLE |

STOP source: `runs/21-3mm-MEDIUM-s17-A/events.jsonl:19`
```text
Reasoning: Confirm the current best configuration.

<schedule>STOP</schedule>
```
| 22-3mm-MEDIUM-s17-B | 29 | 1/12 | REVERT_INCUMBENT; CONFIRMED; STALE_ROLE | BARE_STOP_NO_REASON |

STOP source: `runs/22-3mm-MEDIUM-s17-B/events.jsonl:126`
```text
```json
{
  "control":"STOP"
}
```
```
| 24-3mm-MEDIUM-s17-C | 29 | 1/9 | REVERT_INCUMBENT; DUPLICATE; STRUCTURE_CONFLICT | BARE_STOP_NO_REASON |

STOP source: `runs/24-3mm-MEDIUM-s17-C/events.jsonl:120`
```text
```json
{
  "control":"STOP"
}
```
```

B/C maximum observed input is 3,645 tokens against the frozen 8,192 context. STOP locations vary (5, 10, 13, 24, 29 HTTP); grounded request construction exposes last_outcome, not a mandatory fixed-history STOP threshold. This rules out a logged context-cap failure, not unobservable model reasoning. A includes one STOP on HTTP30; it is recorded but not counted as early.

## 5. Deterministic D trajectories

D stops through the frozen deterministic proposal path, not an LLM motive. See r2/core.py deterministic_proposal: uncovered legal L0 regions first, then eligible Tile2D at positive levels; lack of eligible/static-bound tile falls back to STOP. For 3mm, shared L1 scope includes initialization computations without L2: G2 permits trailing padding, but P extents requires complete bounds for all affected computations. The deterministic path therefore returns STOP before a P cohort. This is a static source/tree inference, not a new native test.

| Run | Candidate | Complete schedule | Search speedup | Measured status | Event line |
|---|---:|---|---:|---|---:|
| 02-gemm-MEDIUM-s17-D | 1 | `comp00.Parallelize(L0)` | 1.3036092385656755 | CONFIRMED | 4 |
| 02-gemm-MEDIUM-s17-D | 2 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,48,44)` | 2.5355681038493993 | CONFIRMED | 8 |
| 02-gemm-MEDIUM-s17-D | 3 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,2,2)` | 1.543423733233372 | CONFIRMED | 10 |
| 02-gemm-MEDIUM-s17-D | 4 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,2,220)` | 1.317428661763122 | CONFIRMED | 12 |
| 02-gemm-MEDIUM-s17-D | 5 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,240,2)` | 2.562240791992033 | CONFIRMED | 14 |
| 07-gemm-MEDIUM-s89-D | 1 | `comp00.Parallelize(L0)` | 1.2918403667902365 | CONFIRMED | 4 |
| 07-gemm-MEDIUM-s89-D | 2 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,48,44)` | 2.624793974326615 | CONFIRMED | 8 |
| 07-gemm-MEDIUM-s89-D | 3 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,2,2)` | 1.5298708511820023 | CONFIRMED | 10 |
| 07-gemm-MEDIUM-s89-D | 4 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,2,220)` | 1.3208569241270283 | CONFIRMED | 12 |
| 07-gemm-MEDIUM-s89-D | 5 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,240,2)` | 2.54104914286619 | CONFIRMED | 14 |
| 11-3mm-MEDIUM-s89-D | 1 | `comp00.Parallelize(L0)` | 1.265247573580794 | CONFIRMED | 4 |
| 11-3mm-MEDIUM-s89-D | 2 | `comp00.Parallelize(L0); comp02.Parallelize(L0)` | 1.9868091401901986 | CONFIRMED | 8 |
| 11-3mm-MEDIUM-s89-D | 3 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 3.624021045108347 | CONFIRMED | 12 |
| 14-gemm-MEDIUM-s41-D | 1 | `comp00.Parallelize(L0)` | 1.318878374892549 | CONFIRMED | 4 |
| 14-gemm-MEDIUM-s41-D | 2 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,48,44)` | 2.599219987712695 | CONFIRMED | 8 |
| 14-gemm-MEDIUM-s41-D | 3 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,2,2)` | 1.5771368986654783 | CONFIRMED | 10 |
| 14-gemm-MEDIUM-s41-D | 4 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,2,220)` | 1.327202860130846 | CONFIRMED | 12 |
| 14-gemm-MEDIUM-s41-D | 5 | `comp00.Parallelize(L0); comp01.Tile2D(L1,L2,240,2)` | 2.52976370546607 | CONFIRMED | 14 |
| 20-3mm-MEDIUM-s41-D | 1 | `comp00.Parallelize(L0)` | 1.2667391249993265 | CONFIRMED | 4 |
| 20-3mm-MEDIUM-s41-D | 2 | `comp00.Parallelize(L0); comp02.Parallelize(L0)` | 1.9692204340472048 | CONFIRMED | 8 |
| 20-3mm-MEDIUM-s41-D | 3 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 3.6223033738142796 | CONFIRMED | 12 |
| 23-3mm-MEDIUM-s17-D | 1 | `comp00.Parallelize(L0)` | 1.2689498826475225 | CONFIRMED | 4 |
| 23-3mm-MEDIUM-s17-D | 2 | `comp00.Parallelize(L0); comp02.Parallelize(L0)` | 1.9859901829744753 | CONFIRMED | 8 |
| 23-3mm-MEDIUM-s17-D | 3 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 3.591369270054808 | CONFIRMED | 12 |

Static D STOP evidence:
```json
[
  {
    "run_id": "02-gemm-MEDIUM-s17-D",
    "source": {
      "path": "runs/02-gemm-MEDIUM-s17-D/events.jsonl",
      "line": 14,
      "pointer": "/certified_state/tree"
    },
    "stop_source": {
      "path": "runs/02-gemm-MEDIUM-s17-D/events.jsonl",
      "line": 16
    },
    "final_prefix": [
      "comp00.Parallelize(L0)",
      "comp01.Tile2D(L1,L2,240,2)"
    ],
    "inner_tiles_with_missing_affected_bounds": [],
    "verdict": "Existing Tile prefix triggers STOP",
    "code_sources": [
      "m3m4-sandbox/r2/core.py:238",
      "m3m4-sandbox/r2/core.py:143",
      "m3m4-sandbox/phase2_g/state.py:305",
      "P0.6-final/vg/binding.py:86"
    ]
  },
  {
    "run_id": "07-gemm-MEDIUM-s89-D",
    "source": {
      "path": "runs/07-gemm-MEDIUM-s89-D/events.jsonl",
      "line": 14,
      "pointer": "/certified_state/tree"
    },
    "stop_source": {
      "path": "runs/07-gemm-MEDIUM-s89-D/events.jsonl",
      "line": 16
    },
    "final_prefix": [
      "comp00.Parallelize(L0)",
      "comp01.Tile2D(L1,L2,240,2)"
    ],
    "inner_tiles_with_missing_affected_bounds": [],
    "verdict": "Existing Tile prefix triggers STOP",
    "code_sources": [
      "m3m4-sandbox/r2/core.py:238",
      "m3m4-sandbox/r2/core.py:143",
      "m3m4-sandbox/phase2_g/state.py:305",
      "P0.6-final/vg/binding.py:86"
    ]
  },
  {
    "run_id": "11-3mm-MEDIUM-s89-D",
    "source": {
      "path": "runs/11-3mm-MEDIUM-s89-D/events.jsonl",
      "line": 12,
      "pointer": "/certified_state/tree"
    },
    "stop_source": {
      "path": "runs/11-3mm-MEDIUM-s89-D/events.jsonl",
      "line": 14
    },
    "final_prefix": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ],
    "inner_tiles_with_missing_affected_bounds": [
      {
        "receiver": "comp01",
        "levels": [
          1,
          2
        ],
        "affected": [
          "AB_init",
          "AB"
        ],
        "missing_L2": [
          "AB_init"
        ]
      },
      {
        "receiver": "comp03",
        "levels": [
          1,
          2
        ],
        "affected": [
          "CD_init",
          "CD"
        ],
        "missing_L2": [
          "CD_init"
        ]
      },
      {
        "receiver": "comp05",
        "levels": [
          1,
          2
        ],
        "affected": [
          "E_init",
          "E"
        ],
        "missing_L2": [
          "E_init"
        ]
      }
    ],
    "verdict": "Static source+tree inference: first eligible inner Tile2D includes initialization computation without L2; extents raises missing affected level; deterministic_proposal catches ValueError and returns STOP. No P cohort is reached.",
    "code_sources": [
      "m3m4-sandbox/r2/core.py:238",
      "m3m4-sandbox/r2/core.py:143",
      "m3m4-sandbox/phase2_g/state.py:305",
      "P0.6-final/vg/binding.py:86"
    ]
  },
  {
    "run_id": "14-gemm-MEDIUM-s41-D",
    "source": {
      "path": "runs/14-gemm-MEDIUM-s41-D/events.jsonl",
      "line": 14,
      "pointer": "/certified_state/tree"
    },
    "stop_source": {
      "path": "runs/14-gemm-MEDIUM-s41-D/events.jsonl",
      "line": 16
    },
    "final_prefix": [
      "comp00.Parallelize(L0)",
      "comp01.Tile2D(L1,L2,240,2)"
    ],
    "inner_tiles_with_missing_affected_bounds": [],
    "verdict": "Existing Tile prefix triggers STOP",
    "code_sources": [
      "m3m4-sandbox/r2/core.py:238",
      "m3m4-sandbox/r2/core.py:143",
      "m3m4-sandbox/phase2_g/state.py:305",
      "P0.6-final/vg/binding.py:86"
    ]
  },
  {
    "run_id": "20-3mm-MEDIUM-s41-D",
    "source": {
      "path": "runs/20-3mm-MEDIUM-s41-D/events.jsonl",
      "line": 12,
      "pointer": "/certified_state/tree"
    },
    "stop_source": {
      "path": "runs/20-3mm-MEDIUM-s41-D/events.jsonl",
      "line": 14
    },
    "final_prefix": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ],
    "inner_tiles_with_missing_affected_bounds": [
      {
        "receiver": "comp01",
        "levels": [
          1,
          2
        ],
        "affected": [
          "AB_init",
          "AB"
        ],
        "missing_L2": [
          "AB_init"
        ]
      },
      {
        "receiver": "comp03",
        "levels": [
          1,
          2
        ],
        "affected": [
          "CD_init",
          "CD"
        ],
        "missing_L2": [
          "CD_init"
        ]
      },
      {
        "receiver": "comp05",
        "levels": [
          1,
          2
        ],
        "affected": [
          "E_init",
          "E"
        ],
        "missing_L2": [
          "E_init"
        ]
      }
    ],
    "verdict": "Static source+tree inference: first eligible inner Tile2D includes initialization computation without L2; extents raises missing affected level; deterministic_proposal catches ValueError and returns STOP. No P cohort is reached.",
    "code_sources": [
      "m3m4-sandbox/r2/core.py:238",
      "m3m4-sandbox/r2/core.py:143",
      "m3m4-sandbox/phase2_g/state.py:305",
      "P0.6-final/vg/binding.py:86"
    ]
  },
  {
    "run_id": "23-3mm-MEDIUM-s17-D",
    "source": {
      "path": "runs/23-3mm-MEDIUM-s17-D/events.jsonl",
      "line": 12,
      "pointer": "/certified_state/tree"
    },
    "stop_source": {
      "path": "runs/23-3mm-MEDIUM-s17-D/events.jsonl",
      "line": 14
    },
    "final_prefix": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ],
    "inner_tiles_with_missing_affected_bounds": [
      {
        "receiver": "comp01",
        "levels": [
          1,
          2
        ],
        "affected": [
          "AB_init",
          "AB"
        ],
        "missing_L2": [
          "AB_init"
        ]
      },
      {
        "receiver": "comp03",
        "levels": [
          1,
          2
        ],
        "affected": [
          "CD_init",
          "CD"
        ],
        "missing_L2": [
          "CD_init"
        ]
      },
      {
        "receiver": "comp05",
        "levels": [
          1,
          2
        ],
        "affected": [
          "E_init",
          "E"
        ],
        "missing_L2": [
          "E_init"
        ]
      }
    ],
    "verdict": "Static source+tree inference: first eligible inner Tile2D includes initialization computation without L2; extents raises missing affected level; deterministic_proposal catches ValueError and returns STOP. No P cohort is reached.",
    "code_sources": [
      "m3m4-sandbox/r2/core.py:238",
      "m3m4-sandbox/r2/core.py:143",
      "m3m4-sandbox/phase2_g/state.py:305",
      "P0.6-final/vg/binding.py:86"
    ]
  }
]
```

## 6. ELF equivalence and UNKNOWN identities

Later within-run attempt with same ELF as a prior different DSL/canonical (baseline included). Actual B/E counted; potential redundancy, not proof these checks were safely skippable. Cross-run replication is not charged as waste.

| Arm | Later equivalent attempts | Actual B | Actual E | Missing schedule identity | Failure classes |
|---|---:|---:|---:|---:|---|
| A | 22 | 8 | 3 | 4 | {'LEXICALLY_REJECTED': 4} |
| B | 13 | 13 | 13 | 35 | {'SCOPE_CONFLICT': 8, 'STRUCTURE_CONFLICT': 16, 'INVALID_SUBMISSION': 5, 'STALE_ROLE': 5, 'BATCH_NOT_INDEPENDENT': 1} |
| C | 15 | 15 | 15 | 31 | {'SCOPE_CONFLICT': 6, 'STRUCTURE_CONFLICT': 19, 'STALE_ROLE': 1, 'INVALID_SUBMISSION': 4, 'BATCH_NOT_INDEPENDENT': 1} |
| D | 0 | 0 | 0 | 0 | {} |

A single unknown schedule ID makes a run distinct-schedule curve None; aggregation propagates None. The affected run IDs and every missing-identity proposal are in JSON. Numerical-VALID identities remain separately traceable; malformed/rejected proposals must not be invented into canonical schedules.

## Integrity and inference limits

```json
{
  "archive_sha256": "b160edae71c77948aa0985cb95fa07d025eca31d02781f776016ec7edbaef18f",
  "verified_files": 1928,
  "source_commit": "d77c013f4d8e69b1530ba4f210f6eb16a3cc57be",
  "frozen_tracked_files_unchanged": true
}
```
No significance claim is made from three seeds. Numerical superiority within a search cohort is descriptive and is not a separately finalized superiority test. No unmeasured candidate receives an inferred performance. Equal ELF hashes prove identical artifact bytes, not that required protocol replication may be skipped.

Fallacy scan: 11/11 considered — Simpson, ecological, Berkson, collider, base-rate, regression-to-mean, survivorship, look-elsewhere, garden-of-forking-paths, correlation/causation, reverse-causality. This is a complete descriptive audit of the frozen sample, not a new hypothesis test. All failures and missing identities are retained; cross-arm differences and temporal ordering are not assigned causal interpretations.

## Appendix: complete canonical, champion lineage and incumbent replacements

### 01-gemm-MEDIUM-s17-C
Source: `runs/01-gemm-MEDIUM-s17-C/finalization/selection.json`
```text
P(L0,comps=['C_init', 'C_out'])|P(L0,comps=['C_init', 'C_out'])|P(L0,comps=['C_init', 'C_out'])|P(L0,comps=['C_init', 'C_out'])|U(L1,2,comps=['C_init'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 2 / 4 | `comp00.Parallelize(L0)` | 1.315224505372047 | 18 |
| 3 / 5 | `comp00.Parallelize(L0)` | 1.3315542193357222 | 24 |
| 8 / 13 | `comp00.Parallelize(L0)` | 1.3246016906548108 | 54 |
| 9 / 14 | `comp01.Parallelize(L0)` | 1.3213104492568366 | 60 |
| 10 / 15 | `comp00.Unroll(L1,2)` | 1.3350652088369217 | 66 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/01-gemm-MEDIUM-s17-C/events.jsonl",
      "line": 19
    },
    "http": 4,
    "previous": "state-fc094df6325ef6f29ff2ba9826345d76a880f22f0e94554ead9dd868f68fbf0d",
    "state_id": "state-d7fdafa2a4542c7e13558e1eaca33ff6b976b62384dcb5a36571d685a67cada8",
    "candidate_ordinal": 2,
    "search_speedup": 1.315224505372047,
    "full_schedule": [
      "comp00.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/01-gemm-MEDIUM-s17-C/events.jsonl",
      "line": 25
    },
    "http": 5,
    "previous": "state-d7fdafa2a4542c7e13558e1eaca33ff6b976b62384dcb5a36571d685a67cada8",
    "state_id": "state-84bf537389902082c658eaede124058351ea4c329829815454de6a902c3fa999",
    "candidate_ordinal": 3,
    "search_speedup": 1.3315542193357222,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp00.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/01-gemm-MEDIUM-s17-C/events.jsonl",
      "line": 73
    },
    "http": 15,
    "previous": "state-84bf537389902082c658eaede124058351ea4c329829815454de6a902c3fa999",
    "state_id": "state-be0f5c774de4731cab51e0a642bafff323640c0d44953a4abce77c6739dc4e3a",
    "candidate_ordinal": 10,
    "search_speedup": 1.3350652088369217,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp00.Parallelize(L0)",
      "comp00.Parallelize(L0)",
      "comp01.Parallelize(L0)",
      "comp00.Unroll(L1,2)"
    ]
  }
]
```

### 02-gemm-MEDIUM-s17-D
Source: `runs/02-gemm-MEDIUM-s17-D/finalization/selection.json`
```text
P(L0,comps=['C_init', 'C_out'])|T2(L1,L2,240,2,comps=['C_out'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 0 | `comp00.Parallelize(L0)` | 1.3036092385656755 | 4 |
| 5 / 0 | `comp01.Tile2D(L1,L2,240,2)` | 2.562240791992033 | 14 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/02-gemm-MEDIUM-s17-D/events.jsonl",
      "line": 5
    },
    "http": 0,
    "previous": "state-12d1c9b8a4f1995a5f565061ad98128b6d87fc3f07e3e49a88c4fc6858b398e1",
    "state_id": "state-c2503c76658ed2389af419513c9a77bac55546d2eb76a62c0e07ae68ef542c78",
    "candidate_ordinal": 1,
    "search_speedup": 1.3036092385656755,
    "full_schedule": [
      "comp00.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/02-gemm-MEDIUM-s17-D/events.jsonl",
      "line": 15
    },
    "http": 0,
    "previous": "state-c2503c76658ed2389af419513c9a77bac55546d2eb76a62c0e07ae68ef542c78",
    "state_id": "state-077aab24d3690ef3e4ecbdd1f8b8ede6ab8d7c7dd011f704176d95a8ab0c08bc",
    "candidate_ordinal": 5,
    "search_speedup": 2.562240791992033,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp01.Tile2D(L1,L2,240,2)"
    ]
  }
]
```

### 03-gemm-MEDIUM-s17-B
Source: `runs/03-gemm-MEDIUM-s17-B/finalization/selection.json`
```text
P(L0,comps=['C_init', 'C_out'])|U(L1,2,comps=['C_init'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 2 / 4 | `comp00.Parallelize(L0)` | 1.3379304145317104 | 18 |
| 10 / 15 | `comp00.Unroll(L1,2)` | 1.3434275760418064 | 66 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/03-gemm-MEDIUM-s17-B/events.jsonl",
      "line": 19
    },
    "http": 4,
    "previous": "state-0cffcf7e764c98bca517b3c87446757838b195af00afa422968b8b27da2303c4",
    "state_id": "state-9df90322cb49cf44bcb9c799a7304f930fc18d796adb5a12576eeafa183e2443",
    "candidate_ordinal": 2,
    "search_speedup": 1.3379304145317104,
    "full_schedule": [
      "comp00.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/03-gemm-MEDIUM-s17-B/events.jsonl",
      "line": 67
    },
    "http": 15,
    "previous": "state-9df90322cb49cf44bcb9c799a7304f930fc18d796adb5a12576eeafa183e2443",
    "state_id": "state-1c8f88827247c401f667a5d4c09e6052d6a0a4a7eb58205cf3334c2a045f13f2",
    "candidate_ordinal": 10,
    "search_speedup": 1.3434275760418064,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp00.Unroll(L1,2)"
    ]
  }
]
```

### 04-gemm-MEDIUM-s17-A
Source: `runs/04-gemm-MEDIUM-s17-A/native/run/finalization/selection.json`
```text
P(L0,comps=['C_init', 'C_out'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 2 / 2 | `comp01.Parallelize(L0)` | 1.3311257680299546 | 9 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/04-gemm-MEDIUM-s17-A/events.jsonl",
      "line": 8
    },
    "http": 2,
    "previous": "state-7120f8097366dc39462a48a727d8547336e0bfd723e4dfdceaa74d26372dd05a",
    "state_id": "state-ae4d5a802eda7bccee51bfa49f87b9f6592c26e3b693929d1fd2bea4daebb31d",
    "candidate_ordinal": 2,
    "search_speedup": 1.3311257680299546,
    "full_schedule": [
      "comp01.Parallelize(L0)"
    ]
  }
]
```

### 05-gemm-MEDIUM-s89-B
Source: `runs/05-gemm-MEDIUM-s89-B/finalization/selection.json`
```text
T2(L1,L2,10,22,comps=['C_out'])|T2(L1,L2,10,10,comps=['C_out'])|P(L0,comps=['C_init', 'C_out'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 2 | `comp01.Tile2D(L1,L2,10,22)` | 1.6759913311880212 | 9 |
| 5 / 8 | `comp01.Tile2D(L1,L2,10,10)` | 1.6595039975874089 | 30 |
| 6 / 9 | `comp01.Parallelize(L0)` | 2.5801754896073086 | 36 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/05-gemm-MEDIUM-s89-B/events.jsonl",
      "line": 10
    },
    "http": 2,
    "previous": "state-acf8eb7553fd77256ba438de42b6e1a3e520ab5ef38e6390bdea77c5469b27be",
    "state_id": "state-dcb1a2a8505ea14dbfe3cda003f27f28419bdccdaf571ce66ee13e4efa7d3804",
    "candidate_ordinal": 1,
    "search_speedup": 1.6759913311880212,
    "full_schedule": [
      "comp01.Tile2D(L1,L2,10,22)"
    ]
  },
  {
    "source": {
      "path": "runs/05-gemm-MEDIUM-s89-B/events.jsonl",
      "line": 37
    },
    "http": 9,
    "previous": "state-dcb1a2a8505ea14dbfe3cda003f27f28419bdccdaf571ce66ee13e4efa7d3804",
    "state_id": "state-f87ede914bad6c3f3196ce9724ed2dc04b4d8576b8cd5acb6d8c14ccf8df58d3",
    "candidate_ordinal": 6,
    "search_speedup": 2.5801754896073086,
    "full_schedule": [
      "comp01.Tile2D(L1,L2,10,22)",
      "comp01.Tile2D(L1,L2,10,10)",
      "comp01.Parallelize(L0)"
    ]
  }
]
```

### 06-gemm-MEDIUM-s89-A
Source: `runs/06-gemm-MEDIUM-s89-A/native/run/finalization/selection.json`
```text
ROOT
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|

Actual incumbent replacements (search values):
```json
[]
```

### 07-gemm-MEDIUM-s89-D
Source: `runs/07-gemm-MEDIUM-s89-D/finalization/selection.json`
```text
P(L0,comps=['C_init', 'C_out'])|T2(L1,L2,48,44,comps=['C_out'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 0 | `comp00.Parallelize(L0)` | 1.2918403667902365 | 4 |
| 2 / 0 | `comp01.Tile2D(L1,L2,48,44)` | 2.624793974326615 | 8 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/07-gemm-MEDIUM-s89-D/events.jsonl",
      "line": 5
    },
    "http": 0,
    "previous": "state-1dd9d4bb80802c105782717234f4c341fd1e23133b202c4b4a051f4bd6dca378",
    "state_id": "state-52ec71b9a00e12b1fb5dcbf0ff5202702b61be9f7b5fa45a2c80ac6c9e25aa0f",
    "candidate_ordinal": 1,
    "search_speedup": 1.2918403667902365,
    "full_schedule": [
      "comp00.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/07-gemm-MEDIUM-s89-D/events.jsonl",
      "line": 15
    },
    "http": 0,
    "previous": "state-52ec71b9a00e12b1fb5dcbf0ff5202702b61be9f7b5fa45a2c80ac6c9e25aa0f",
    "state_id": "state-1cbeaa54489ae0be4283c9c781da00fd2ab8e851ff3df4470d64979a61c5b17e",
    "candidate_ordinal": 2,
    "search_speedup": 2.624793974326615,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp01.Tile2D(L1,L2,48,44)"
    ]
  }
]
```

### 08-gemm-MEDIUM-s89-C
Source: `runs/08-gemm-MEDIUM-s89-C/finalization/selection.json`
```text
T2(L1,L2,10,10,comps=['C_out'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 2 | `comp01.Tile2D(L1,L2,10,10)` | 1.6757213179547987 | 9 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/08-gemm-MEDIUM-s89-C/events.jsonl",
      "line": 16
    },
    "http": 2,
    "previous": "state-8c967df3dfdd4c248df93d78b9e308df6d6c38f23c9db9d9bd718e61b79c6f17",
    "state_id": "state-ac7defb92ffe42f929042e2d98a558c2429a5598c5d20a08fac6a1a6f105d23e",
    "candidate_ordinal": 1,
    "search_speedup": 1.6757213179547987,
    "full_schedule": [
      "comp01.Tile2D(L1,L2,10,10)"
    ]
  }
]
```

### 09-3mm-MEDIUM-s89-C
Source: `runs/09-3mm-MEDIUM-s89-C/finalization/selection.json`
```text
ROOT
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|

Actual incumbent replacements (search values):
```json
[]
```

### 10-3mm-MEDIUM-s89-A
Source: `runs/10-3mm-MEDIUM-s89-A/native/run/finalization/selection.json`
```text
P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['CD_init', 'CD'])|P(L0,comps=['E_init', 'E'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 12 / 12 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 3.603309364577831 | 49 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/10-3mm-MEDIUM-s89-A/events.jsonl",
      "line": 4
    },
    "http": 1,
    "previous": "state-d52ff4323b38b2297d54a5ed54b0f2b6bbe72afd305266a819905a0c95f81389",
    "state_id": "state-9d427d2cd8bb7d195d6e3df1afab47b23eee4bf51091c6897e5d66e8e1d0c439",
    "candidate_ordinal": 1,
    "search_speedup": 1.7750066939452438,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/10-3mm-MEDIUM-s89-A/events.jsonl",
      "line": 20
    },
    "http": 5,
    "previous": "state-9d427d2cd8bb7d195d6e3df1afab47b23eee4bf51091c6897e5d66e8e1d0c439",
    "state_id": "state-d651be84e99241d4d5e42ca545b182a3a30ac9bc97bf24aa0f039760320cd454",
    "candidate_ordinal": 12,
    "search_speedup": 3.603309364577831,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ]
  }
]
```

### 11-3mm-MEDIUM-s89-D
Source: `runs/11-3mm-MEDIUM-s89-D/finalization/selection.json`
```text
P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['CD_init', 'CD'])|P(L0,comps=['E_init', 'E'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 0 | `comp00.Parallelize(L0)` | 1.265247573580794 | 4 |
| 2 / 0 | `comp02.Parallelize(L0)` | 1.9868091401901986 | 8 |
| 3 / 0 | `comp04.Parallelize(L0)` | 3.624021045108347 | 12 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/11-3mm-MEDIUM-s89-D/events.jsonl",
      "line": 5
    },
    "http": 0,
    "previous": "state-47419a9375fcd3abaffadf2b80f664f967b2d466446643cc8bc4efd5b7ee405a",
    "state_id": "state-0832142523c7de25c339c67ccffe4fae5e5e1469dbd06f42e3fb0e28907b7d42",
    "candidate_ordinal": 1,
    "search_speedup": 1.265247573580794,
    "full_schedule": [
      "comp00.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/11-3mm-MEDIUM-s89-D/events.jsonl",
      "line": 9
    },
    "http": 0,
    "previous": "state-0832142523c7de25c339c67ccffe4fae5e5e1469dbd06f42e3fb0e28907b7d42",
    "state_id": "state-b31e6c59894451d06e8dccc12b7c8a9c1c172648446a8e440dfed2cb79c28167",
    "candidate_ordinal": 2,
    "search_speedup": 1.9868091401901986,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/11-3mm-MEDIUM-s89-D/events.jsonl",
      "line": 13
    },
    "http": 0,
    "previous": "state-b31e6c59894451d06e8dccc12b7c8a9c1c172648446a8e440dfed2cb79c28167",
    "state_id": "state-17db3119c06e323123c11b375b7ad0528519f5409776c17178a642c481824b1f",
    "candidate_ordinal": 3,
    "search_speedup": 3.624021045108347,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ]
  }
]
```

### 12-3mm-MEDIUM-s89-B
Source: `runs/12-3mm-MEDIUM-s89-B/finalization/selection.json`
```text
T2(L1,L2,4,8,comps=['AB_init', 'AB'])|U(L2,8,comps=['E'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 2 | `comp01.Tile2D(L1,L2,4,8)` | 1.218421907004713 | 9 |
| 9 / 11 | `comp05.Unroll(L2,8)` | 1.3673397542066474 | 51 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/12-3mm-MEDIUM-s89-B/events.jsonl",
      "line": 10
    },
    "http": 2,
    "previous": "state-0296dc42555897136016e7b769e409d03c051a1e2c979cbcb1765881f573655f",
    "state_id": "state-2aa8f4f4999fdb507cced7cd1c76ad228ebe486ed865f3a604db9de37233659a",
    "candidate_ordinal": 1,
    "search_speedup": 1.218421907004713,
    "full_schedule": [
      "comp01.Tile2D(L1,L2,4,8)"
    ]
  },
  {
    "source": {
      "path": "runs/12-3mm-MEDIUM-s89-B/events.jsonl",
      "line": 52
    },
    "http": 11,
    "previous": "state-2aa8f4f4999fdb507cced7cd1c76ad228ebe486ed865f3a604db9de37233659a",
    "state_id": "state-bc01c563010dfb82c8613f5711319ba6a48d15d2bddf6c9f6d61b82db925d6a2",
    "candidate_ordinal": 9,
    "search_speedup": 1.3673397542066474,
    "full_schedule": [
      "comp01.Tile2D(L1,L2,4,8)",
      "comp05.Unroll(L2,8)"
    ]
  }
]
```

### 13-gemm-MEDIUM-s41-B
Source: `runs/13-gemm-MEDIUM-s41-B/finalization/selection.json`
```text
P(L0,comps=['C_init', 'C_out'])|P(L0,comps=['C_init', 'C_out'])|P(L0,comps=['C_init', 'C_out'])|P(L0,comps=['C_init', 'C_out'])|R(L1,comps=['C_init'])|T2(L1,L2,8,11,comps=['C_out'])|F(L0,comps=['C_init', 'C_out'])|R(L0,comps=['C_init', 'C_out'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 1 | `comp00.Parallelize(L0)` | 1.3090322995274644 | 6 |
| 2 / 2 | `comp00.Parallelize(L0)` | 1.3078809321069997 | 12 |
| 3 / 3 | `comp00.Parallelize(L0)` | 1.3017577298333474 | 18 |
| 4 / 4 | `comp01.Parallelize(L0)` | 1.3107135350082528 | 24 |
| 6 / 6 | `comp00.Reverse(L1)` | 1.3351463272705155 | 33 |
| 8 / 9 | `comp01.Tile2D(L1,L2,8,11)` | 2.7695776646515142 | 45 |
| 9 / 10 | `comp00.Fuse(comp01,L0)` | 2.7639919525315992 | 51 |
| 10 / 11 | `comp00.Reverse(L0)` | 2.8672129966283464 | 57 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/13-gemm-MEDIUM-s41-B/events.jsonl",
      "line": 7
    },
    "http": 1,
    "previous": "state-c42aca2262c4e03be5e08573fa0707d1a5db99c73a9b3c9507d0526fca0e776e",
    "state_id": "state-f6bd08ebb63c16fef0b39173c3e2c68209f1910104d275982f86d5bafdee4887",
    "candidate_ordinal": 1,
    "search_speedup": 1.3090322995274644,
    "full_schedule": [
      "comp00.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/13-gemm-MEDIUM-s41-B/events.jsonl",
      "line": 25
    },
    "http": 4,
    "previous": "state-f6bd08ebb63c16fef0b39173c3e2c68209f1910104d275982f86d5bafdee4887",
    "state_id": "state-32670c8f350c88117b773ef6c3b1e54a9b8980b071221480afbc2fe6c1394e49",
    "candidate_ordinal": 4,
    "search_speedup": 1.3107135350082528,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp00.Parallelize(L0)",
      "comp00.Parallelize(L0)",
      "comp01.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/13-gemm-MEDIUM-s41-B/events.jsonl",
      "line": 34
    },
    "http": 6,
    "previous": "state-32670c8f350c88117b773ef6c3b1e54a9b8980b071221480afbc2fe6c1394e49",
    "state_id": "state-9c0be9dbffc73e13eb4b45e8a472ffda793ea09bb960f02355b3dad4524f823f",
    "candidate_ordinal": 6,
    "search_speedup": 1.3351463272705155,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp00.Parallelize(L0)",
      "comp00.Parallelize(L0)",
      "comp01.Parallelize(L0)",
      "comp00.Reverse(L1)"
    ]
  },
  {
    "source": {
      "path": "runs/13-gemm-MEDIUM-s41-B/events.jsonl",
      "line": 46
    },
    "http": 9,
    "previous": "state-9c0be9dbffc73e13eb4b45e8a472ffda793ea09bb960f02355b3dad4524f823f",
    "state_id": "state-309aa6be95689df8d19ebeeed4ecb9ed9306972ec9c6bcfc9f7dbcf1cef72820",
    "candidate_ordinal": 8,
    "search_speedup": 2.7695776646515142,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp00.Parallelize(L0)",
      "comp00.Parallelize(L0)",
      "comp01.Parallelize(L0)",
      "comp00.Reverse(L1)",
      "comp01.Tile2D(L1,L2,8,11)"
    ]
  },
  {
    "source": {
      "path": "runs/13-gemm-MEDIUM-s41-B/events.jsonl",
      "line": 58
    },
    "http": 11,
    "previous": "state-309aa6be95689df8d19ebeeed4ecb9ed9306972ec9c6bcfc9f7dbcf1cef72820",
    "state_id": "state-90949b7597d9addaf5e56a0c32d8f3c96e48da18f5ec246991207f9bb9596de5",
    "candidate_ordinal": 10,
    "search_speedup": 2.8672129966283464,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp00.Parallelize(L0)",
      "comp00.Parallelize(L0)",
      "comp01.Parallelize(L0)",
      "comp00.Reverse(L1)",
      "comp01.Tile2D(L1,L2,8,11)",
      "comp00.Fuse(comp01,L0)",
      "comp00.Reverse(L0)"
    ]
  }
]
```

### 14-gemm-MEDIUM-s41-D
Source: `runs/14-gemm-MEDIUM-s41-D/finalization/selection.json`
```text
P(L0,comps=['C_init', 'C_out'])|T2(L1,L2,48,44,comps=['C_out'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 0 | `comp00.Parallelize(L0)` | 1.318878374892549 | 4 |
| 2 / 0 | `comp01.Tile2D(L1,L2,48,44)` | 2.599219987712695 | 8 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/14-gemm-MEDIUM-s41-D/events.jsonl",
      "line": 5
    },
    "http": 0,
    "previous": "state-e122aee363df0f0fe6eb07fbf8a655278b698879dbb4d7fdf48f5e329d6f4451",
    "state_id": "state-aaa2a1deef029c911e7a003985b8ad8a816fb787795898c6b12ce03b37cd8b9e",
    "candidate_ordinal": 1,
    "search_speedup": 1.318878374892549,
    "full_schedule": [
      "comp00.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/14-gemm-MEDIUM-s41-D/events.jsonl",
      "line": 15
    },
    "http": 0,
    "previous": "state-aaa2a1deef029c911e7a003985b8ad8a816fb787795898c6b12ce03b37cd8b9e",
    "state_id": "state-18e9f68d24c6d03061ce851ebbd1f1c1e488a9f815653aa14ccc6e93894ac31b",
    "candidate_ordinal": 2,
    "search_speedup": 2.599219987712695,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp01.Tile2D(L1,L2,48,44)"
    ]
  }
]
```

### 15-gemm-MEDIUM-s41-A
Source: `runs/15-gemm-MEDIUM-s41-A/native/run/finalization/selection.json`
```text
P(L0,comps=['C_init', 'C_out'])|P(L0,comps=['C_init', 'C_out'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 6 / 8 | `comp00.Parallelize(L0); comp01.Parallelize(L0)` | 1.3211266450569064 | 31 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/15-gemm-MEDIUM-s41-A/events.jsonl",
      "line": 23
    },
    "http": 6,
    "previous": "state-609c43bfd153d0f175029897fb9d75eb7ad2b8976994a661e7cdab32c8f1444e",
    "state_id": "state-dc08e383a8324e4981c68e7324fdab779a7d81d5250c462a15c877cab476e924",
    "candidate_ordinal": 6,
    "search_speedup": 1.3211266450569064,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp01.Parallelize(L0)"
    ]
  }
]
```

### 16-gemm-MEDIUM-s41-C
Source: `runs/16-gemm-MEDIUM-s41-C/finalization/selection.json`
```text
P(L0,comps=['C_init', 'C_out'])|P(L0,comps=['C_init', 'C_out'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 1 | `comp00.Parallelize(L0)` | 1.3195843756812025 | 6 |
| 2 / 2 | `comp00.Parallelize(L0)` | 1.3311711059670537 | 12 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/16-gemm-MEDIUM-s41-C/events.jsonl",
      "line": 7
    },
    "http": 1,
    "previous": "state-b83e062e9237fd95b923873ddd43ecc7027b0f4ec0c831e78bfef3611d3e9555",
    "state_id": "state-859d36ffab7520796ab5ce8fd12a40eb5ef75a24b0c5f5af6153a2bc7ba63bdb",
    "candidate_ordinal": 1,
    "search_speedup": 1.3195843756812025,
    "full_schedule": [
      "comp00.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/16-gemm-MEDIUM-s41-C/events.jsonl",
      "line": 13
    },
    "http": 2,
    "previous": "state-859d36ffab7520796ab5ce8fd12a40eb5ef75a24b0c5f5af6153a2bc7ba63bdb",
    "state_id": "state-dd356c1dfebe13cdf2e3d38819e05b5eaa382f144328dda2d85ffb6badfa10b8",
    "candidate_ordinal": 2,
    "search_speedup": 1.3311711059670537,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp00.Parallelize(L0)"
    ]
  }
]
```

### 17-3mm-MEDIUM-s41-C
Source: `runs/17-3mm-MEDIUM-s41-C/finalization/selection.json`
```text
P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['CD_init', 'CD'])|P(L0,comps=['E_init', 'E'])|P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['CD_init', 'CD'])|P(L0,comps=['E_init', 'E'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 2 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 3.5740704329633397 | 9 |
| 2 / 3 | `comp01.Parallelize(L0)` | 3.6167479294254257 | 15 |
| 7 / 9 | `comp02.Parallelize(L0); comp04.Parallelize(L0)` | 3.6327577996305895 | 42 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/17-3mm-MEDIUM-s41-C/events.jsonl",
      "line": 10
    },
    "http": 2,
    "previous": "state-5c041ba74f06c86c4613cab032ba820f61a900143c144441e6dff1c8537564e5",
    "state_id": "state-09fb0df9100bc8638b33a4a4f692c4d9087a3c65521e1bfa1ddba3d3834f5609",
    "candidate_ordinal": 1,
    "search_speedup": 3.5740704329633397,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/17-3mm-MEDIUM-s41-C/events.jsonl",
      "line": 16
    },
    "http": 3,
    "previous": "state-09fb0df9100bc8638b33a4a4f692c4d9087a3c65521e1bfa1ddba3d3834f5609",
    "state_id": "state-51f23bc64ba0277298efa829c6637bfc7b4fd609ee5f49e5866995c36e5b41b4",
    "candidate_ordinal": 2,
    "search_speedup": 3.6167479294254257,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)",
      "comp01.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/17-3mm-MEDIUM-s41-C/events.jsonl",
      "line": 43
    },
    "http": 9,
    "previous": "state-51f23bc64ba0277298efa829c6637bfc7b4fd609ee5f49e5866995c36e5b41b4",
    "state_id": "state-53240971b89961aea4c272e8374244adfb4dba1e02ce32ac970b2f5ac04433ed",
    "candidate_ordinal": 7,
    "search_speedup": 3.6327577996305895,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)",
      "comp01.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ]
  }
]
```

### 18-3mm-MEDIUM-s41-A
Source: `runs/18-3mm-MEDIUM-s41-A/native/run/finalization/selection.json`
```text
P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['CD_init', 'CD'])|P(L0,comps=['E_init', 'E'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 15 / 18 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 3.5921973129129228 | 70 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/18-3mm-MEDIUM-s41-A/events.jsonl",
      "line": 4
    },
    "http": 1,
    "previous": "state-b61f034eb403e13d5bb32c80dbfdcdee17d3c43f9d1fa65476ffb8d4490fe2c2",
    "state_id": "state-552c251ab2f20fa932ce64f5f01015fd935340d48113b517c17538bd913498b3",
    "candidate_ordinal": 15,
    "search_speedup": 3.5921973129129228,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ]
  }
]
```

### 19-3mm-MEDIUM-s41-B
Source: `runs/19-3mm-MEDIUM-s41-B/finalization/selection.json`
```text
P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['CD_init', 'CD'])|P(L0,comps=['E_init', 'E'])|P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['CD_init', 'CD'])|P(L0,comps=['E_init', 'E'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 2 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 3.6413831369817924 | 9 |
| 2 / 3 | `comp01.Parallelize(L0)` | 3.610457693431927 | 15 |
| 3 / 4 | `comp01.Parallelize(L0); comp03.Parallelize(L0); comp05.Parallelize(L0)` | 3.642293331947567 | 21 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/19-3mm-MEDIUM-s41-B/events.jsonl",
      "line": 10
    },
    "http": 2,
    "previous": "state-144701d930fd53b17ade516ca32ca25a04dfdf83b8422353e1c21a4cfd8f477d",
    "state_id": "state-7e58389406ac19ff816b32c1fba9a28a49ad988769407a6dd39d11b2f630932e",
    "candidate_ordinal": 1,
    "search_speedup": 3.6413831369817924,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/19-3mm-MEDIUM-s41-B/events.jsonl",
      "line": 22
    },
    "http": 4,
    "previous": "state-7e58389406ac19ff816b32c1fba9a28a49ad988769407a6dd39d11b2f630932e",
    "state_id": "state-40dfa91c04738c44c26e8c8d1233a3a4d43c7f9b556f08b4f532a512fbd4fd75",
    "candidate_ordinal": 3,
    "search_speedup": 3.642293331947567,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)",
      "comp01.Parallelize(L0)",
      "comp01.Parallelize(L0)",
      "comp03.Parallelize(L0)",
      "comp05.Parallelize(L0)"
    ]
  }
]
```

### 20-3mm-MEDIUM-s41-D
Source: `runs/20-3mm-MEDIUM-s41-D/finalization/selection.json`
```text
P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['CD_init', 'CD'])|P(L0,comps=['E_init', 'E'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 0 | `comp00.Parallelize(L0)` | 1.2667391249993265 | 4 |
| 2 / 0 | `comp02.Parallelize(L0)` | 1.9692204340472048 | 8 |
| 3 / 0 | `comp04.Parallelize(L0)` | 3.6223033738142796 | 12 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/20-3mm-MEDIUM-s41-D/events.jsonl",
      "line": 5
    },
    "http": 0,
    "previous": "state-12dc8f5238eacf3210d5021b80dddc33c934e34f2532cbb3e044762fc89044b1",
    "state_id": "state-1077a14460bdc48c12287cbd1d4a7b5daab3bd377d1f2f9992b0cfd32588f489",
    "candidate_ordinal": 1,
    "search_speedup": 1.2667391249993265,
    "full_schedule": [
      "comp00.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/20-3mm-MEDIUM-s41-D/events.jsonl",
      "line": 9
    },
    "http": 0,
    "previous": "state-1077a14460bdc48c12287cbd1d4a7b5daab3bd377d1f2f9992b0cfd32588f489",
    "state_id": "state-3b08f3b67d2b95a726cc48c66d2368df8044a57dcce44dd9d8dd9b6b24070321",
    "candidate_ordinal": 2,
    "search_speedup": 1.9692204340472048,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/20-3mm-MEDIUM-s41-D/events.jsonl",
      "line": 13
    },
    "http": 0,
    "previous": "state-3b08f3b67d2b95a726cc48c66d2368df8044a57dcce44dd9d8dd9b6b24070321",
    "state_id": "state-b6160fc31f32b6e7c95234270bc75135054af03315b118bf5bea61973ba3d13a",
    "candidate_ordinal": 3,
    "search_speedup": 3.6223033738142796,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ]
  }
]
```

### 21-3mm-MEDIUM-s17-A
Source: `runs/21-3mm-MEDIUM-s17-A/native/run/finalization/selection.json`
```text
P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['CD_init', 'CD'])|P(L0,comps=['E_init', 'E'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 1 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 3.592034256996166 | 5 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/21-3mm-MEDIUM-s17-A/events.jsonl",
      "line": 4
    },
    "http": 1,
    "previous": "state-2ecad609388a3f7061abeb21ba7f26257d1ad754584a29db011421b6b74b7236",
    "state_id": "state-4ba1be0791f342db1e67c5ff956bf5e5ed1bb6205c2367c5189cd3a3dd2fb897",
    "candidate_ordinal": 1,
    "search_speedup": 3.592034256996166,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ]
  }
]
```

### 22-3mm-MEDIUM-s17-B
Source: `runs/22-3mm-MEDIUM-s17-B/finalization/selection.json`
```text
P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['CD_init', 'CD'])|P(L0,comps=['E_init', 'E'])|P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['CD_init', 'CD'])|P(L0,comps=['E_init', 'E'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 2 | `comp01.Parallelize(L0)` | 1.2626331575675833 | 9 |
| 3 / 5 | `comp01.Parallelize(L0)` | 1.2660901164667673 | 24 |
| 6 / 10 | `comp02.Parallelize(L0)` | 1.9821658536164743 | 45 |
| 7 / 11 | `comp04.Parallelize(L0)` | 3.6225422242005307 | 51 |
| 12 / 19 | `comp00.Parallelize(L0); comp02.Parallelize(L0); comp04.Parallelize(L0)` | 3.656332284362107 | 87 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/22-3mm-MEDIUM-s17-B/events.jsonl",
      "line": 10
    },
    "http": 2,
    "previous": "state-5b693f80eaf4f1c9c494da4f93c8953d68c4d06588956cd8f51118046ff5d39f",
    "state_id": "state-0eb0694481c0f72c5861049941b7b9adfe9565cbb09adb1696603ecbe6f8c36c",
    "candidate_ordinal": 1,
    "search_speedup": 1.2626331575675833,
    "full_schedule": [
      "comp01.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/22-3mm-MEDIUM-s17-B/events.jsonl",
      "line": 25
    },
    "http": 5,
    "previous": "state-0eb0694481c0f72c5861049941b7b9adfe9565cbb09adb1696603ecbe6f8c36c",
    "state_id": "state-b9337021be77e0c438653b2c9d24fbf101e6c931fe5456fe627ec45642f91d96",
    "candidate_ordinal": 3,
    "search_speedup": 1.2660901164667673,
    "full_schedule": [
      "comp01.Parallelize(L0)",
      "comp01.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/22-3mm-MEDIUM-s17-B/events.jsonl",
      "line": 46
    },
    "http": 10,
    "previous": "state-b9337021be77e0c438653b2c9d24fbf101e6c931fe5456fe627ec45642f91d96",
    "state_id": "state-28e2ad1f186b52cb648490d70f72bcd28065d5e6087796faef7bf5355bcd5208",
    "candidate_ordinal": 6,
    "search_speedup": 1.9821658536164743,
    "full_schedule": [
      "comp01.Parallelize(L0)",
      "comp01.Parallelize(L0)",
      "comp02.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/22-3mm-MEDIUM-s17-B/events.jsonl",
      "line": 52
    },
    "http": 11,
    "previous": "state-28e2ad1f186b52cb648490d70f72bcd28065d5e6087796faef7bf5355bcd5208",
    "state_id": "state-024ab5ba433322d84d3ea1bfcd45fb5d1c23bf786d5c5a2e5af41c8495a44f6d",
    "candidate_ordinal": 7,
    "search_speedup": 3.6225422242005307,
    "full_schedule": [
      "comp01.Parallelize(L0)",
      "comp01.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/22-3mm-MEDIUM-s17-B/events.jsonl",
      "line": 88
    },
    "http": 19,
    "previous": "state-024ab5ba433322d84d3ea1bfcd45fb5d1c23bf786d5c5a2e5af41c8495a44f6d",
    "state_id": "state-47a5679c97bb563124870cb346ce7d1b80fee6230834b385217b749ef7cd366a",
    "candidate_ordinal": 12,
    "search_speedup": 3.656332284362107,
    "full_schedule": [
      "comp01.Parallelize(L0)",
      "comp01.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)",
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ]
  }
]
```

### 23-3mm-MEDIUM-s17-D
Source: `runs/23-3mm-MEDIUM-s17-D/finalization/selection.json`
```text
P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['CD_init', 'CD'])|P(L0,comps=['E_init', 'E'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 0 | `comp00.Parallelize(L0)` | 1.2689498826475225 | 4 |
| 2 / 0 | `comp02.Parallelize(L0)` | 1.9859901829744753 | 8 |
| 3 / 0 | `comp04.Parallelize(L0)` | 3.591369270054808 | 12 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/23-3mm-MEDIUM-s17-D/events.jsonl",
      "line": 5
    },
    "http": 0,
    "previous": "state-a9501d2284af1bc7c620c06a96d11f0033aeed9d923acbeba836b0f58f225dbf",
    "state_id": "state-2d9526785c556c2969b93e1c2d0069ff633329457c5b195b5f8c59e1341cfab3",
    "candidate_ordinal": 1,
    "search_speedup": 1.2689498826475225,
    "full_schedule": [
      "comp00.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/23-3mm-MEDIUM-s17-D/events.jsonl",
      "line": 9
    },
    "http": 0,
    "previous": "state-2d9526785c556c2969b93e1c2d0069ff633329457c5b195b5f8c59e1341cfab3",
    "state_id": "state-f185abdac81061ff89e2e200bb8dee706fa9406a988a22036791812c9b15de35",
    "candidate_ordinal": 2,
    "search_speedup": 1.9859901829744753,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/23-3mm-MEDIUM-s17-D/events.jsonl",
      "line": 13
    },
    "http": 0,
    "previous": "state-f185abdac81061ff89e2e200bb8dee706fa9406a988a22036791812c9b15de35",
    "state_id": "state-e3d964251d9d3e726aca5bc5dfb6fa7ee59213a4a0011da400e8c3c8c567bd07",
    "candidate_ordinal": 3,
    "search_speedup": 3.591369270054808,
    "full_schedule": [
      "comp00.Parallelize(L0)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ]
  }
]
```

### 24-3mm-MEDIUM-s17-C
Source: `runs/24-3mm-MEDIUM-s17-C/finalization/selection.json`
```text
P(L0,comps=['AB_init', 'AB'])|P(L0,comps=['AB_init', 'AB'])|U(L0,4,comps=['AB_init', 'AB'])|P(L0,comps=['CD_init', 'CD'])|P(L0,comps=['E_init', 'E'])
```
| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |
|---|---|---:|---:|
| 1 / 2 | `comp01.Parallelize(L0)` | 1.266819350673449 | 9 |
| 3 / 5 | `comp01.Parallelize(L0)` | 1.266792967408163 | 21 |
| 6 / 8 | `comp01.Unroll(L0,4)` | 1.28174349384092 | 36 |
| 10 / 10 | `comp02.Parallelize(L0)` | 2.0018201491933434 | 51 |
| 11 / 11 | `comp04.Parallelize(L0)` | 3.5317782218132625 | 57 |

Actual incumbent replacements (search values):
```json
[
  {
    "source": {
      "path": "runs/24-3mm-MEDIUM-s17-C/events.jsonl",
      "line": 10
    },
    "http": 2,
    "previous": "state-36ec131e21131237e4eb959157613b507017e0fd26d0ea9a405ce432cd402758",
    "state_id": "state-b03414bad48be51aab29b3429783d00263d71aad00fdb6ac45a8f591d8c8cf59",
    "candidate_ordinal": 1,
    "search_speedup": 1.266819350673449,
    "full_schedule": [
      "comp01.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/24-3mm-MEDIUM-s17-C/events.jsonl",
      "line": 43
    },
    "http": 8,
    "previous": "state-b03414bad48be51aab29b3429783d00263d71aad00fdb6ac45a8f591d8c8cf59",
    "state_id": "state-8e6e5556c6a513ac0ebe70003094cb1eb6ba19837f805dc1d9bbfbe51fa2fc81",
    "candidate_ordinal": 6,
    "search_speedup": 1.28174349384092,
    "full_schedule": [
      "comp01.Parallelize(L0)",
      "comp01.Parallelize(L0)",
      "comp01.Unroll(L0,4)"
    ]
  },
  {
    "source": {
      "path": "runs/24-3mm-MEDIUM-s17-C/events.jsonl",
      "line": 52
    },
    "http": 10,
    "previous": "state-8e6e5556c6a513ac0ebe70003094cb1eb6ba19837f805dc1d9bbfbe51fa2fc81",
    "state_id": "state-fef75078ad0a91918b17b3ab50fbd1da9865ac28c0a97192ba7f8f950a3d1a85",
    "candidate_ordinal": 10,
    "search_speedup": 2.0018201491933434,
    "full_schedule": [
      "comp01.Parallelize(L0)",
      "comp01.Parallelize(L0)",
      "comp01.Unroll(L0,4)",
      "comp02.Parallelize(L0)"
    ]
  },
  {
    "source": {
      "path": "runs/24-3mm-MEDIUM-s17-C/events.jsonl",
      "line": 58
    },
    "http": 11,
    "previous": "state-fef75078ad0a91918b17b3ab50fbd1da9865ac28c0a97192ba7f8f950a3d1a85",
    "state_id": "state-ad2ecbda8a6ed7fc1ca4a00018e4a5f072242525f1c12a32667b177832a7b07c",
    "candidate_ordinal": 11,
    "search_speedup": 3.5317782218132625,
    "full_schedule": [
      "comp01.Parallelize(L0)",
      "comp01.Parallelize(L0)",
      "comp01.Unroll(L0,4)",
      "comp02.Parallelize(L0)",
      "comp04.Parallelize(L0)"
    ]
  }
]
```
