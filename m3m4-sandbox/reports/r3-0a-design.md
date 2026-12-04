# R3.0A isolated foundation design and execution plan

Status: implementation specification; local offline only. Baseline is d77c013f4d8e69b1530ba4f210f6eb16a3cc57be. No online runner or experiment arm is introduced.

## Frozen decisions

- P v2: original first, then interior divisors, then interior powers of two, then mixed boundaries. Within each tier use deterministic greedy maximum minimum normalized log distance, numeric ascending tie break. At most four, truncated by remaining candidate budget. Original parameters are never silently repaired, including original full-extent parameters. P v2 is unchanged in R3.0A.1.
- Relative speedup ratio to parent: >1.02 improvement; [0.98,1.02] noise; [0.90,0.98) mild degradation; <0.90 severe. Maximum exploration depth two. Improvement must also exceed the exploration anchor by 2% to exit a branch successfully. Exhaustion returns to anchor. One explicit reference to a retained, validated severe state opens the same bounded branch, never an extra branch or free candidate.
- Only confirmed finite measurements and VALID numerical checks authorize advancement. R3.0A.1 separates incumbent refresh: fresh (not ELF-reused) VALID/CONFIRMED evidence must strictly exceed 1.02 times the incumbent, independently of the parent exploration decision. Certified but unvalidated states cannot be selected. Infrastructure or numerical failure follows frozen fail-stop safety.
- Parallel idempotence is proven through compiler tree ownership/path and uninterrupted certified receipts; structural transformations on the affected region invalidate this proof. Unknown equivalence is allowed through existing certification, never guessed. Repeated Tile/Interchange/Unroll are not assumed idempotent merely by primitive name. All members proven: IDEMPOTENT_SCOPE; only some proven: PARTIAL_IDEMPOTENT; none proven: UNKNOWN. Both rejection classes preserve and reject the whole proposal; no member is removed or executed separately.
- ELF reuse requires a complete matching contract and a prior VALID/CONFIRMED result. It preserves each certified state's full identity and records reuse provenance. It avoids validation/measurement only, not compilation already needed to learn the ELF.
- Prompt sanitation wraps the frozen R2 formatter/payload, preserves semantic content, replaces registered state identities with issued short IDs, removes ELF metadata and redacts residual hashes. No new semantic fields. Canonical JSON serialization supplies reproducible request bytes.

## Files and test order

1. Add tests in tests/test_r3_foundations.py; observe missing implementation failure.
2. Implement r3/parameters.py, filters.py, state.py, prompt.py and callback-only pipeline.py. Test priority, unknown-bound fallback, ownership, budget, safety and state identity boundaries.
3. Add scripts/regress_r3_offline.py: restore archived parent states, replay five C cohorts and provable B/C parallel no-ops without native calls; verify all 1,928 archived file hashes and tar SHA before/after. New performance remains UNKNOWN.
4. Run full sandbox pytest, frozen R2 checker in separate d77c013 worktree, plus byte/blob comparison of every baseline tracked file in this branch. Original checker whitelists additions and cannot truthfully accept new tracked R3 files; do not change its whitelist or claim direct R3 HEAD acceptance.
5. Generate verification report/JSON, commit additions only on research/r3-0a-foundations, push for review. Execution branch remains d77c013.
