# R2 Smoke minimal safety revision

Date: 2026-12-03. Base: `5ddb7d0d75e16fd9e84c9afec56ceeafaf7e0cee`.

## Changes

- A/B/C/D share an infrastructure, artifact and numerical-validation stop boundary. Fatal outcomes stop before another candidate/request or Finalizer; receipts and charged costs remain recorded. Ordinary search rejections still consume candidate budget and continue.
- The existing C-arm P coverage gate now requires an actually executed non-original parameter candidate from the same declared cohort, parent, HTTP request and candidate ordinal. Evidence must include whole-state certification, compilation, VALID numerical verification and paired timing. No performance improvement is required. Planning alone, original parameters, cached execution or mismatched receipts cannot pass.
- Schedule identity uses complete native canonical evidence or complete schedule DSL. A unique matching native identity within the run aligns DSL identities; missing or ambiguous identity remains UNKNOWN and is not an additional Smoke gate. No performance is inferred from identity matching.
- Four arms, parameter-generation policy, prompts, seeds, budgets and evaluation formulas are unchanged. No frozen A+, G v1.0, M3/M4, R1 or historical archive changes are included.

## Local verification

| Check | Observed result |
|---|---|
| New safety regressions plus R2 wiring tests | 75 passed |
| Full `pytest tests -q -rs --tb=short -p no:cacheprovider` | 745 passed, 4 skipped, 190 subtests passed; 133.15 seconds |
| `python -B scripts/check_r2_freeze.py` | PASS: frozen baseline unchanged; manifest and implementation hashes verified |

The four skips require provisioned Linux native compiler/binaries or Linux independent-process flock. They are not native validation results. Existing regression coverage also verifies the approved algorithm/evaluation ASTs remain unchanged.

New tests cover fatal outcomes across all four arms, ordinary charged rejection, nested native/validation failures, same-cohort P execution evidence and its rejection boundaries, full-schedule identity recovery and UNKNOWN identity without blocking P coverage.

Manifest SHA-256: `660f242b9a2f4e8eac83417de2bfa981464406fef82763bd73873f33f0dab63e`.

## Execution boundary

This revision performed local mock/regression tests only: no cloud connection, LLM request, GPU inference, native compilation or timing. The next experiment remains the frozen 8-run native Smoke with 3 HTTP / 4 candidate limits. Native Smoke results are pending; formal 24-run Pilot requires separate approval after Smoke passes.
