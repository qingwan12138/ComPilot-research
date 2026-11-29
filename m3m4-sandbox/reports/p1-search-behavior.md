# P1 offline search audit

Sealed runs: 6. Proposal transactions: 262. Frozen charged T: 173.

| Run | P/T | Best valid P/T | Search × | Confirmed artifact P/T | Confirmed × | Best overwritten at P | Later skeleton revisit |
|---|---:|---:|---:|---:|---:|---:|---|
| 3mm-MEDIUM-s11 | 44/30 | 17/12 | 3.0314 | 17/12 | 2.7058 | 26 | [] |
| cholesky-LARGE-s11 | 44/30 | 0/0 | 1.0008 | 0/0 | 1.0065 | None | [] |
| durbin-LARGE-s23 | 46/30 | 0/0 | 0.9963 | 0/0 | 0.9847 | None | [] |
| fdtd-2d-MEDIUM-s23 | 38/30 | 0/0 | 1.0113 | 0/0 | 1.0070 | None | [] |
| ludcmp-LARGE-s11 | 42/30 | 0/0 | 0.9649 | 0/0 | 1.0067 | None | [] |
| ludcmp-MEDIUM-s23 | 48/23 | 0/0 | 1.0008 | 0/0 | 0.9941 | None | [] |

3mm-MEDIUM-s11: best overwritten at P26. Later proposals with unknown skeleton: 6. No identified later proposal has the same skeleton.

## Phases by P

| Window | Legal / proposals | New skeletons / proposals | Repeated / known skeletons | New parameter instances on repeated skeletons | Unique states | Duplicate proposals | New .so | Improved best | Input/output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1-10 | 4/60 | 2/60 | 3/5 | 2 | 4 | 19/60 | 4/60 | 2/60 | 245834/5603 |
| 11-20 | 2/60 | 1/60 | 3/4 | 1 | 4 | 16/60 | 2/60 | 1/60 | 261969/5273 |
| 21-30 | 2/60 | 2/60 | 3/5 | 0 | 5 | 17/60 | 1/60 | 0/60 | 270355/7696 |
| 15-30 | 3/96 | 3/96 | 4/7 | 0 | 5 | 25/96 | 2/96 | 1/96 | 428029/11241 |
| 31-48 | 8/82 | 6/82 | 5/11 | 2 | 9 | 27/82 | 8/82 | 0/82 | 375458/10814 |

## Phases by T_after

| Window | Legal / proposals | New skeletons / proposals | Repeated / known skeletons | New parameter instances on repeated skeletons | Unique states | Duplicate proposals | New .so | Improved best | Input/output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1-10 | 5/60 | 2/60 | 3/5 | 3 | 5 | 0/60 | 5/60 | 2/60 | 249846/5485 |
| 11-20 | 3/60 | 3/60 | 0/3 | 0 | 3 | 0/60 | 2/60 | 1/60 | 264691/6503 |
| 21-30 | 8/53 | 6/53 | 2/8 | 2 | 8 | 0/53 | 8/53 | 0/53 | 240362/7041 |
| 15-30 | 10/89 | 8/89 | 2/10 | 2 | 10 | 0/89 | 9/89 | 0/89 | 399319/10942 |
| 31-48 | 0/0 | 0/0 | 0/0 | 0 | 0 | 0/0 | 0/0 | 0/0 | 0/0 |

## Redundant verification and timing

| Identity | Repeated / identifiable builds | Identity coverage | Repeat V seconds / all V seconds | Repeat E seconds / all E seconds |
|---|---:|---:|---:|---:|
| so | 1/16 | 16/16 | 0.3277/5.0796 | 0.5030/7.7700 |
| kernel | 1/5 | 5/16 | 0.3277/5.0796 | 0.5030/7.7700 |

## Frozen resource ledger

| Run | T | A | S | B | V | E | H seconds | Input / output tokens including init |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 3mm-MEDIUM-s11 | 30 | 40 | 137 | 15 | 15 | 15 | 438.614 | 228012/7427 |
| cholesky-LARGE-s11 | 30 | 42 | 38 | 0 | 0 | 0 | 144.173 | 153327/2979 |
| durbin-LARGE-s23 | 30 | 45 | 25 | 0 | 0 | 0 | 109.722 | 175523/3832 |
| fdtd-2d-MEDIUM-s23 | 30 | 38 | 51 | 1 | 1 | 1 | 146.585 | 171561/5725 |
| ludcmp-LARGE-s11 | 30 | 40 | 41 | 0 | 0 | 0 | 329.031 | 221474/7036 |
| ludcmp-MEDIUM-s23 | 23 | 47 | 31 | 0 | 0 | 0 | 141.554 | 223866/4211 |
| Total | 173 | 252 | 323 | 16 | 16 | 16 | 1309.680 | 1173763/31210 |

## Kernel coverage and cost bounds

- so V: 0.3277 s on observed repeats (6.45% of 5.0796 s); identity known for 5.0796 s. Measured 16/16 charged stages.
- so E: 0.5030 s on observed repeats (6.47% of 7.7700 s); identity known for 7.7700 s. Measured 16/16 charged stages.
- kernel V: 0.3277 s on observed repeats (6.45% of 5.0796 s); identity known for 1.5599 s. Measured 16/16 charged stages.
- kernel E: 0.5030 s on observed repeats (6.47% of 7.7700 s); identity known for 2.3885 s. Measured 16/16 charged stages.
- 12/16 proposal artifacts absent from the run's sealed object store. The JSON distinguishes retained bytes, identity availability, and complete logged .so hashes.

## Definitions and limits

- Only runs named by evidence/completed markers are included. All novelty and duplicate counters reset at each run. Artifact identity sets start with the verified unscheduled baseline.
- P counts every planner transaction. T phases include only transactions that charge the frozen T budget. T=0 attempts remain visible on the P axis. The 15–30 interval overlaps the three primary phases.
- The best valid search score is the maximum measured paired speedup over the unscheduled program (P0/T0) and verified proposals. Confirmation is a separate measurement of the frozen selected artifact. Its discovery coordinates refer to the first matching whole-file SHA.
- Consecutive proven equal-scope parallel actions collapse in the shared skeleton key. Parameter instances pair that key with concrete tile/unroll tuples. The native canonical schedule remains in the state identity. Recorded already-shared fusion retains its witness and statement order. Whole-schedule binding witnesses feed the shared M3 SkeletonKey. Equality of a previously bound complete DSL recovers a key for a pre-bind duplicate. Unknown rows remain outside the skeleton denominator. Concrete states are identified by skeleton plus native canonical schedule. Duplicate actions count witnessed completed primitive actions, including ones preceding a later binding failure.
- Legality is true or false only for an explicit final native result or an illegal prefix. Unassessed proposals are included in the per-P yield and excluded from the assessed-only denominator.
- Search V/E costs are observed verification/search_timing stage-wall seconds. KernelCodeKey includes symbol, machine, normalized and reachable-scope hashes from matching A1 entries or static analysis of available sealed files. GC or absent inventory leaves kernel identity unknown. Unknown earlier kernels can hide further duplicates. Matching code alone does not authorize V/E reuse.
- H_s is the frozen run wall time including setup and confirmation. Per-proposal exact H was not archived. H_interval_s measures adjacent optimization request starts, including intervening search work. Initialization, the last proposal and confirmation lack separable H in that proxy. Token counts include HTTP retries, initialization is reported separately.
- Backtracking flags an incumbent final-best optimized state replaced in the active ledger with no subsequent identifiable proposal to its skeleton. Revisit means a bound or exactly recovered proposal, not proof of expansion. The ledger identifies active parents and known bindings. Backend/sampler random state, exact online continuation and unseen successors are unavailable. These trajectories cannot establish context rot, UCB benefit, or equal-budget performance.
