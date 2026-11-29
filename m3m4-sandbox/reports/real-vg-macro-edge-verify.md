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
- 3mm-MEDIUM-s11/3mm/opt/20 (proposal_binding): rebind_required at action 6 comp01.Reverse(L3): ValueError: comp01/AB: L3 resolves to materialized L3 (c11, native schedule L5); the current TiraLib action would address a different coordinate
- combined-independent-branches (proposal_binding): rebind_required at action 2 comp03.Skew(L1,L2): ValueError: Skew: CD_init has no L2 in affected native subtree
- delete (parent_binding): illegal at action 2 comp01.Reverse(L2): ValueError: native legality rejected this prefix
- native-illegal (proposal_binding): illegal at action 1 comp01.Parallelize(L1): ValueError: native legality rejected this prefix

## Reproduction

```bash
cd /root/ComPilot-research/m3m4-sandbox
source ../feasibility-v1.1/observed/p0env.sh
TMPDIR=/tmp/m3m4-vg-verify "$P0_PY" -B scripts/verify_real_vg_macro_edge.py
```

The frozen environment supplies the native compiler dependencies and interpreter. Temporary server files, configuration, coordinate-witness compilation, and caches use /tmp/m3m4-vg-verify. JSON includes generator digests, historical receipt digests, full DSL, positional native rows, solved parameters, per-call legality and aligned edit evidence.
