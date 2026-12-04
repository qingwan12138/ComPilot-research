# R3.0C local implementation plan

Goal: census all 12 prescribed operators, without selecting on performance.
Architecture: standalone offline inventory and Linux-only explicit native entry;
one isolated worker per operator/size. Existing frozen adapters are called, never edited.
Tech stack: Python stdlib plus frozen compiler adapters loaded only in native workers.

## Boundaries and procedure

- Development: gemm, 3mm, atax, covariance, jacobi-2d, fdtd-2d, seidel-2d, cholesky.
- Holdout: 2mm, mvt, durbin, ludcmp. Identical probe policy; no tuning use.
- MEDIUM: ROOT certification/build/VALID verification/basic paired timing; raw structure;
  bounded single-action certification; P v2 generation; interface diagnostics.
- LARGE: source/input inventory; optional ROOT certification/static tree only, no timing.
- Probe order: Parallelize, Tile2D, Tile3D, Unroll, Interchange, Reverse, Skew, Fuse.
  At most 8 targets per primitive per operator, deterministic receiver-round-robin,
  increasing axis order. Record all omitted targets; absence is not illegality.
  Fixed factor 2 for parameterized diagnostic proposals, never performance-selected.
  P v2 is inspected separately for every geometrically constructible target; no
  generated alternatives are benchmarked or searched.
- Native probes always start at the same ROOT. G1.1/G2 checks are recorded separately
  from frozen binder certification. Direct frozen binder diagnostics may establish
  interface rejection despite certification, but legality-only witnesses cannot prove
  a complete certified-state mismatch. No backend repair or silent acceptance.
- Root/open/probe exceptions preserve errors, traceback and raw output. Continue with
  the remaining operators rather than dropping them. Incomplete census exits nonzero.
- No model transport, cloud connections, historical timing reuse or speedup cutoff.
- Existing R3.0B script/specs, P v2, R2 and archives are frozen. Isolation whitelist
  is extended only for this new entry and r3-0c report files.

## Implementation and verification tasks

- [x] Add failing inventory, deterministic plan, symbolic-bound fallback, classification,
  native Mock and execution-isolation tests in tests/test_r3_0c_census.py.
- [x] Implement scripts/run_r3_0c_census.py: default inventory, optional sealed bundle
  cross-check, structural extraction, probes, P compatibility and isolated workers.
- [x] Generate r3-0c-resources.json/md with missing files explicitly distinguished
  from metadata availability and environment-bundle availability.
- [x] Run local Mock tests, full pytest, check_r3_isolation.py and protected-file diffs;
  verify historical R2.2 archive and 1,928-file inventory remain unchanged.
- [x] Stop locally awaiting CPU details. No --execute in this task.
