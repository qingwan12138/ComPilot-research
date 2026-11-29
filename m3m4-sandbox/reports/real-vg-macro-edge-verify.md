# Real frozen VG macro-edge verification

15/19 proposals from valid parents passed full native binding and M3 witness checks. 1 repair case(s) from invalid parents are listed separately. Ordered edit replay passed for 20/20 total pairs. E = 0 and model requests = 0.

The native server accepted annotations and legality calls only. Each schedule was bound from its original generator through all prefixes, or until its first rejection. Reused complete schedules share their in-process result. A negative native call establishes illegality. A VG rebind rejection retains its prefix and failure reason in JSON. Ambiguous sides retain the DSL and omit iterator attribution.

| Case | Origin | Edits | Parent VG | Proposal VG | Native negative on proposal | Ambiguous sides |
|---|---|---:|---|---|---|---:|
| 2mm-MEDIUM-s23/2mm/opt/2 | historical | 2 | accepted | accepted | False | 0 |
| combined | constructed | 3 | accepted | rebind_required | False | 0 |
| fuse | constructed | 1 | accepted | accepted | False | 0 |
| 3mm-MEDIUM-s11/3mm/opt/27 | historical | 3 | accepted | accepted | False | 0 |
| 3mm-MEDIUM-s11/3mm/opt/20 | historical | 6 | accepted | rebind_required | False | 0 |
| 3mm-MEDIUM-s11/3mm/opt/40 | historical | 12 | accepted | accepted | False | 0 |
| combined-independent-branches | constructed | 3 | accepted | rebind_required | False | 0 |
| replace | constructed | 1 | accepted | accepted | False | 0 |
| parameters | constructed | 1 | accepted | accepted | False | 0 |
| combined-solved | constructed | 3 | accepted | accepted | False | 0 |
| ambiguous-repeated | constructed | 2 | accepted | accepted | False | 2 |
| skew | constructed | 1 | accepted | accepted | False | 0 |
| interchange | constructed | 1 | accepted | accepted | False | 0 |
| repeated-delete | constructed | 1 | accepted | accepted | False | 0 |
| native-illegal | constructed | 1 | accepted | illegal | True | 0 |
| repeated-2 | constructed | 2 | accepted | accepted | False | 0 |
| repeated-3 | constructed | 3 | accepted | accepted | False | 0 |
| repeated-6 | constructed | 6 | accepted | accepted | False | 0 |
| repeated-12 | constructed | 12 | accepted | accepted | False | 0 |

## REPAIR_FROM_INVALID_PARENT

- delete: parent illegal, proposal accepted, 1 edit(s).

## Rejected full schedules

- combined (proposal_binding): rebind_required at action 2 comp01.Skew(L1,L2): ValueError: Skew: tmp_init has no L2 in affected native subtree
Current computation IDs and loop levels of last accepted prefix:
{"comp00":{"tmp_init":{"levels":{"L0":"@i","L1":"@l"},"uncertainty":null}},"comp01":{"tmp_prod":{"levels":{"L0":"@i","L1":"@l","L2":"@k"},"uncertainty":null}},"comp02":{"D_beta":{"levels":{"L0":"@i_1","L1":"@j"},"uncertainty":null}},"comp03":{"D_prod":{"levels":{"L0":"@i_1","L1":"@j","L2":"@l_1"},"uncertainty":null}}}
- 3mm-MEDIUM-s11/3mm/opt/20 (proposal_binding): rebind_required at action 6 comp01.Reverse(L3): ValueError: comp01/AB: L3 resolves to materialized L3 (c11, native schedule L5); the current TiraLib action would address a different coordinate
Current computation IDs and loop levels of last accepted prefix:
{"comp00":{"AB_init":{"levels":{"L0":"@i","L1":"@l.outer.inner","L2":"@k.outer.guard0.inner","L3":"@l.inner"},"uncertainty":null}},"comp01":{"AB":{"levels":{"L0":"@i","L1":"@l.outer.inner","L2":"@k.outer.inner","L3":"@l.inner","L4":"@k.inner"},"uncertainty":null}},"comp02":{"CD_init":{"levels":{"L0":"@l_1","L1":"@m"},"uncertainty":null}},"comp03":{"CD":{"levels":{"L0":"@l_1","L1":"@m","L2":"@j"},"uncertainty":null}},"comp04":{"E_init":{"levels":{"L0":"@i_1","L1":"@m_1"},"uncertainty":null}},"comp05":{"E":{"levels":{"L0":"@i_1","L1":"@m_1","L2":"@l_3"},"uncertainty":null}}}
- combined-independent-branches (proposal_binding): rebind_required at action 2 comp03.Skew(L1,L2): ValueError: Skew: CD_init has no L2 in affected native subtree
Current computation IDs and loop levels of last accepted prefix:
{"comp00":{"AB_init":{"levels":{"L0":"@i","L1":"@l"},"uncertainty":null}},"comp01":{"AB":{"levels":{"L0":"@i","L1":"@l","L2":"@k"},"uncertainty":null}},"comp02":{"CD_init":{"levels":{"L0":"@l_1","L1":"@m"},"uncertainty":null}},"comp03":{"CD":{"levels":{"L0":"@l_1","L1":"@m","L2":"@j"},"uncertainty":null}},"comp04":{"E_init":{"levels":{"L0":"@i_1","L1":"@m_1"},"uncertainty":null}},"comp05":{"E":{"levels":{"L0":"@i_1","L1":"@m_1","L2":"@l_3"},"uncertainty":null}}}
- delete (parent_binding): illegal at action 2 comp01.Reverse(L2): ValueError: native legality rejected this prefix
Current computation IDs and loop levels of last accepted prefix:
{"comp00":{"C_init":{"levels":{"L0":"@i","L1":"@j"},"uncertainty":null}},"comp01":{"C_out":{"levels":{"L0":"@i","L1":"@j_0","L2":"@k"},"uncertainty":null}}}
- native-illegal (proposal_binding): illegal at action 1 comp01.Parallelize(L1): ValueError: native legality rejected this prefix
Current computation IDs and loop levels of last accepted prefix:
{"comp00":{"C_init":{"levels":{"L0":"@i","L1":"@j"},"uncertainty":null}},"comp01":{"C_out":{"levels":{"L0":"@i","L1":"@k","L2":"@j_0"},"uncertainty":null}}}

## Prebuilt diagnostic provenance

| Workload | Diagnostic | Executable SHA-256 | C++ source SHA-256 |
|---|---|---|---|
| 2mm-MEDIUM | Native Server | `503bce2babcdbe5e393c58ed719c74a51b2af5cc8e36098be77b3351aa46c3b3` | `e5b9c3b5382709911a7568d98afaa97be49f4e8ad1bfc6356b0a8dd48efc2c88` |
| 2mm-MEDIUM | Coordinate Witness | `06d09741c89be6b577ee4db455b365a1c447014e5d556f891d46c288aa20e1e8` | `da5761314b8e562ce1603d08cbec927ee9b1b19fb3cd027b4c5734d0cf23870a` |
| 3mm-MEDIUM | Native Server | `751301b92c82e231284ceb893ef2f728c199b51c6295653bc47d19a05c363486` | `477e2f14b8b529c79529722d6386b0e4efa177418def9e8fb9aec470a6c86ae3` |
| 3mm-MEDIUM | Coordinate Witness | `7cc201c9451bea76b924e63675253ae2f6a1dc9c99d943a7a3b7b1c2469142e7` | `d3ac868d312c90f9b2ef2dc07fa877791590be6c18b6eba80dea9a385e6cf0cb` |
| gemm-MEDIUM | Native Server | `0d2437fc7b844ce7df5949799886067bd60293d4d5961bfcca50479e824a17a4` | `d065f08cfd7a969c914b7838bdc0befbf39abb788b8262065860b430cb624e02` |
| gemm-MEDIUM | Coordinate Witness | `7b45ed05e7450094a005291808f53b3338191b6f1a5688eca9c5d37e404826b5` | `a321d609d9c818de9988cc02732559751a2e619504437ccf897416d343b59d3d` |

## Reproduction

```bash
cd /root/ComPilot-research/m3m4-sandbox
source ../feasibility-v1.1/observed/p0env.sh
TMPDIR=/tmp/m3m4-vg-verify "$P0_PY" -B scripts/verify_real_vg_macro_edge.py
```

The frozen environment supplies the native compiler dependencies and interpreter. Prebuilt diagnostic binaries and their matching sources were read from /tmp/m3m4-vg-verify. No compiler fallback is enabled. JSON includes generator digests, historical receipt digests, full DSL, positional native rows, solved parameters, per-call legality and aligned edit evidence.
