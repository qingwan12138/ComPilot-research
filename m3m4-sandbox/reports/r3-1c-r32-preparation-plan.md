# R3.2 Preparation implementation plan

Base: f29cca0173705559be4aa45954ee2e5095a4c8be. Local only; no native execution, inference or cloud. Exactly three ordered review commits requested. P v2, state thresholds and historical inputs remain unchanged.

- [ ] Commit 1: Add a shared feedback projection from the full state/candidate registry. Link duplicates only to their own original certified identity and measurement. Keep complete internal history; expose fixed state core, two detailed cohorts and a global parent/action ledger. Count final wire messages using the pinned local Qwen tokenizer; compress redundant serialization without deleting facts, stop before HTTP reservation if still over 7680. Exercise real historical records, 15-round/30-candidate traces and boundary counts.
- [ ] Commit 2: Add versioned copies of coordinates/binding/split_proof. Derive Unroll lower bounds from prior certified coordinate maps, retain native equality/partition checks and fail closed for unknown origin. Verify recorded four Seidel cases with offline polyhedral proofs and negative cases. Freeze a new fingerprint manifest and document a future zero-LLM native acceptance plan; do not execute it.
- [ ] Commit 3: Freeze the common neutral instruction verbatim and B/C parity. The received request ends after the instruction text; obtain missing 24-run operator/seed/budget/order requirements before freezing a manifest. Never infer an experimental schedule from earlier pilots.

Tests precede implementation. Run targeted regression and isolation checks before each commit, preserve the original baseline checkouts, review diff paths, push to research/r3-1-cse. No changes to the report branch or prior archives.
