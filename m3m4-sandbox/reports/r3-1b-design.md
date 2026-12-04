# R3.1B implementation plan

Approved specification: the user's nine CSE groups and G1–G9 gates, based on c2768a7.
No native execution, transport, model client, P v2 change, base-prompt change or holdout data in CSE.

1. `r3/cse.py`: immutable-by-copy canonical semantic object; native node identity and R3.1A axis proof; exact bounds and ancestor-variable dependencies; explicit unknown facts. Access metadata is never a dependence proof.
2. `r3/cse.py`: structural-order projections and local detail queries; no optimization ranking. Pure `augment_request` copies the already sanitized base request and optionally adds CSE. No Foundations/Controller edits.
3. `scripts/validate_r3_1b_cse.py`: verify sealed archive digest, read only exact development ROOT/result members, generate CSE/report and deterministic lexical token counts; check mode byte-compares reports. Source file hashes stay in audit output, outside model views.
4. Tests first: eight real development ROOT fixtures, aliases and bounds, unknown dependencies, forbidden decision fields/fingerprints, view consistency, non-ROOT input, switch isolation. Then isolation/historical checks and pytest, respecting the explicit holdout prohibition.

Token metric: exact count under Unicode regex `\w+|[^\w\s]` over canonical compact JSON. This is a reproducible lexical unit, not a claimed Qwen token count. Report every overrun; never truncate bounds or dependency qualifications.

Trust boundary: canonical objects accept certified State instances; archived probes and access metadata apply only when their exact state identity matches. A child without matching evidence receives UNKNOWN/NOT_PROBED, never inherited ROOT legality. Full state/ELF hashes remain internal and never enter projections.
