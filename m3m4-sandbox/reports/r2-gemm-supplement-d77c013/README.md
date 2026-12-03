# R2 GEMM A/C supplemental native functional acceptance

Date: 2026-12-04 (Asia/Shanghai). Code: `d77c013f4d8e69b1530ba4f210f6eb16a3cc57be`.

**PASS: both fixed-input checks passed. HTTP/LLM = 0. Pilot NOT started; manual approval required.**

Original Smoke 3663bcd / 0ade94b remains UNKNOWN and was not rerun or overwritten. These are functional checks only; all timings and speedups in raw receipts are excluded from formal performance statistics.

| Case | Candidates | Native certified | B/V/E | Numerical | Finalizer | Non-original P witnesses |
|---|---:|---:|---|---|---|---:|
| GEMM A | 1/4 | 1 | 1/1/1 | VALID | PASS | N/A |
| GEMM C | 4/4 | 4 | 4/4/4 | VALID | PASS | 2 |

A input: `<schedule>comp00.Parallelize(L0)</schedule>`, injected through frozen `CompleteController.step(http=0)`.
C inputs: `comp00.Parallelize(L0)` then `comp01.Tile2D(L1,L2,8,16)` through frozen G v1.1/P. The tile cohort used the same certified parent, with original (8,16), then (240,220), (240,2). Candidate limit 4 caused deterministic truncation to three tile members; no HTTP transport was constructed.

## Native non-original P evidence

- Candidate 3, cohort `c2`, parent `state-5671822c65fe423be4725ad7e27cc44fdb020bdd0f1eefbf3cc0687683139507`; ELF SHA-256 `cbcc60579986d5a3203cccfa1a540cb71ffbf4c353d258e6fcaf694682524103`; timing `C/native/run/paired-mkwfbxp7/times.jsonl`; timing SHA-256 `b52147aa305bb2dc8190b7c1c994b0e8e90a11770f284544bd44704b726ef7e9`.
- Candidate 4, cohort `c2`, parent `state-5671822c65fe423be4725ad7e27cc44fdb020bdd0f1eefbf3cc0687683139507`; ELF SHA-256 `4f9619ee688201edf2c5c1c597927e7f5d5260eeef6af658732d380c8bb45ed6`; timing `C/native/run/paired-ko9l9dwm/times.jsonl`; timing SHA-256 `5af273589a16260e367c6c0d156ec1c7cab4b1c7822d97c4126b37cf17fdfada`.

## Environment and integrity

CPU 8.136.215.49: same boot, Xeon 6982P-C, 8 vCPU / 4 physical cores / SMT2, control affinity 1,3,5,7. Shared-library fingerprints equal accepted Smoke; Linux flock passed. Reused the original same-boot 4/4 noise preflight; no new noise sweep was performed. Frozen timer/Finalizer protocols unchanged.

176 related local regression tests PASS; freeze check PASS locally and on CPU, including after execution. Frozen core/billing/evaluation/native/export bytes and AST match 3663bcd; frozen A+/G v1.0/R1 baseline unchanged. Original local Smoke tar.gz remains SHA-256 `38c62142af05f9c7442a4bcf7744a10104b44befbf6e7dcc0070198c38f46554`. Raw Smoke export was recomputed and sealed hashes matched during combined admission check.

The existing coverage flag cannot bypass acceptance: UNKNOWN requires an independently sealed supplemental PASS matching execution commit, hardware/boot and original gate SHA, and validates raw A/C and Finalizer receipts. Audit fields appear in experiment and summary outputs without changing evaluation formulas.

Evidence archive SHA-256: `8fb1c2492188297c28c050aca076560c75383b03e6226a14f18c70f0b4eb935f`. All 107 sealed files verified after local extraction, including raw case and Finalizer receipt equality.

## Status

Code pushed on phase2/stage1b-g-v1. Evidence/report stored on a separate reports branch so the execution checkout remains the exact native-tested commit. CPU is idle. No 24-run Pilot, new Smoke, LLM requests, or extra experiments were started.
