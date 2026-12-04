# R3.0A.1 offline evidence regression

Generation and proof replay only. All new native legality/performance results are UNKNOWN.
Original LLM parameters are preserved; automatic full-extent Unroll and all-full Tile corners are excluded.

| Run / cohort | Archived proposals | P v2 proposals | Source line |
|---|---|---|---|
| 01-gemm-MEDIUM-s17-C / c10 | comp00.Unroll(@S4.comp00.j,2); comp00.Unroll(@S4.comp00.j,220); comp00.Unroll(@S4.comp00.j,44); comp00.Unroll(@S4.comp00.j,10) | comp00.Unroll(@S4.comp00.j,2); comp00.Unroll(@S4.comp00.j,110); comp00.Unroll(@S4.comp00.j,20); comp00.Unroll(@S4.comp00.j,5) | runs/01-gemm-MEDIUM-s17-C/events.jsonl:64 |
| 08-gemm-MEDIUM-s89-C / c1 | comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,10,10); comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,240,220); comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,240,2); comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,2,220) | comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,10,10); comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,120,110); comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,120,2); comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,2,110) | runs/08-gemm-MEDIUM-s89-C/events.jsonl:7 |
| 08-gemm-MEDIUM-s89-C / c7 | comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,10,10,10); comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,2,2,2); comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,24,4,2); comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,4,22,2) | comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,10,10,10); comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,2,2,2); comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,8,11,2); comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,12,2,5) | runs/08-gemm-MEDIUM-s89-C/events.jsonl:31 |
| 08-gemm-MEDIUM-s89-C / c13 | comp01.Unroll(@S1.comp01.j_0.outer,10); comp01.Unroll(@S1.comp01.j_0.outer,2); comp01.Unroll(@S1.comp01.j_0.outer,22); comp01.Unroll(@S1.comp01.j_0.outer,4) | comp01.Unroll(@S1.comp01.j_0.outer,10); comp01.Unroll(@S1.comp01.j_0.outer,2); comp01.Unroll(@S1.comp01.j_0.outer,11); comp01.Unroll(@S1.comp01.j_0.outer,4) | runs/08-gemm-MEDIUM-s89-C/events.jsonl:52 |
| 24-3mm-MEDIUM-s17-C / c6 | comp01.Unroll(@S2.comp01.i,4); comp01.Unroll(@S2.comp01.i,180); comp01.Unroll(@S2.comp01.i,36); comp01.Unroll(@S2.comp01.i,9) | comp01.Unroll(@S2.comp01.i,4); comp01.Unroll(@S2.comp01.i,90); comp01.Unroll(@S2.comp01.i,18); comp01.Unroll(@S2.comp01.i,2) | runs/24-3mm-MEDIUM-s17-C/events.jsonl:34 |

| Arm | Executed attempts examined | Fully redundant (pure no-op) | Partially redundant batch | UNKNOWN (certify normally) | Filtered candidates charged |
|---|---:|---:|---:|---:|---:|
| B | 41 | 14 | 0 | 27 | 14 |
| C | 52 | 15 | 2 | 35 | 17 |

29 pure no-op proposals + 2 partial batches = 31 billed rejections. Partial batches are rejected whole without rewriting; UNKNOWN members are unproven, not proven novel.

| Partial batch | Proven indices (zero based) | Unproven indices | Evidence |
|---|---|---|---|
| 09-3mm-MEDIUM-s89-C candidate 4 | [2] | [0, 1] | runs/09-3mm-MEDIUM-s89-C/events.jsonl:26 |
| 09-3mm-MEDIUM-s89-C candidate 5 | [0] | [1] | runs/09-3mm-MEDIUM-s89-C/events.jsonl:32 |

ROOT state-management block added to the actual frozen request serialization: 6/6 paired B/C payloads remain byte-identical after sanitation. Original and augmented hashes are in JSON.

Archive SHA-256: `b160edae71c77948aa0985cb95fa07d025eca31d02781f776016ec7edbaef18f`; 1,928 files verified before and after.

Every hit and parent identity is indexed in the JSON by run and event line. Counts are conservative compiler-tree proofs, not all ELF duplicates; no performance benefit is inferred.
The preceding R2.3 audit is read by immutable Git blob; source SHA is recorded in JSON.
