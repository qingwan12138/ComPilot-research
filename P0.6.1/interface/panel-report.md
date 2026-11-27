# Frozen interface panel

The four cells pair the same 24 historical contexts across seeds 11 and 23. A and B request a model decision. B and Bprime include the same seven DSL examples. A, B, and Rprime come from the original collected ledger. Bprime alone is newly sampled.

| Arm | Complete / logical | Parsed / complete | Bound / parsed | Native legal / bound | Native legal / logical | Novel native / logical | Effective / novel native | Effective / logical | Unique effective / logical |
|---|---|---|---|---|---|---|---|---|---|
| A | 39/48 | 19/39 | 10/19 | 9/10 | 9/48 | 8/48 | 0/8 | 0/48 | 0/48 |
| R' | 46/48 | 24/46 | 13/24 | 12/13 | 12/48 | 9/48 | 9/9 | 9/48 | 9/48 |
| B | 48/48 | 41/48 | 27/41 | 16/27 | 16/48 | 16/48 | 12/16 | 12/48 | 11/48 |
| Bprime | 44/48 | 41/44 | 28/41 | 16/28 | 16/48 | 15/48 | 15/15 | 15/48 | 13/48 |

Effective requires a complete, parsed, bound, native-legal, historically unseen proposal and the applicable decision rule. Novelty excludes matches by normalized DSL or canonical AST in the as-of historical context. The unique sensitivity counts the same qualifying canonical AST at most once across both seeds of a context and retains all 48 trials. Explicit STOP can satisfy the decision rule but never counts as a legal proposal. A final fully mapped native prefix can fail legality and count as bound even when no accepted canonical skeleton is returned.

| Contrast | Metric | Difference (pp) | Paired 95% CI (pp) | Context wins / losses | Exact McNemar p |
|---|---|---:|---|---:|---:|
| Bprime minus B | legal | +0.00 | [-12.50, +12.50] | 4/4 | 1.000 |
| Bprime minus B | novel_legal | -2.08 | [-14.58, +10.42] | 4/5 | 1.000 |
| Bprime minus B | effective | +6.25 | [-6.25, +20.83] | 6/3 | 0.508 |
| Bprime minus B | novel_legal_unique | -4.17 | [-16.67, +10.42] | 4/5 | 1.000 |
| Bprime minus R' | legal | +8.33 | [-6.25, +25.00] | 6/2 | 0.289 |
| Bprime minus R' | novel_legal | +12.50 | [-2.08, +27.08] | 7/2 | 0.180 |
| Bprime minus R' | effective | +12.50 | [-2.08, +27.08] | 7/2 | 0.180 |
| Bprime minus R' | novel_legal_unique | +8.33 | [-4.17, +18.75] | 7/2 | 0.180 |

CIs use 50,000 paired bootstrap resamples of contexts stratified by kernel, with both seeds retained, RNG seed 20261127. Context-level exact two-sided McNemar tests compare at least one success among both seeds. The paired-contrasts CSV additionally provides separate tests for each seed. Estimates are unadjusted exploratory contrasts.

Bprime produced 15 effective proposals under derived decisions and 0 under the historical mandatory B declaration rule (both denominators 48). Bprime and B each yielded 16 native-legal proposals. Historical success-context retention was 7/16 versus 8/16. One explicit stop had an unseen, historically verified continuation. Its logical ID is P0-gemm-MEDIUM-s23-p002-s11-Bprime and the witness is runs/P0-gemm-MEDIUM-s11/p004/candidate.json.

All 48 Bprime logical requests returned HTTP 200 and finish_reason stop on attempt one. A transport finish_reason of stop is distinct from an explicit search STOP. Original and current services ran vLLM 0.11.2 with identical launch argv and model snapshot. Every new HTTP payload matched the original paired B request after replacing its system message. Collection preserved the B marginal randomized dispatch order. Receipts show peak client concurrency of 12 historically across six interleaved arms versus 1 in this later Bprime panel. Server batching and calendar order limit causal isolation.

Exactly one frozen user context (P05-gemm-LARGE-s11-p005) mentions NEW_SKELETON as a prior format_invalid result. All user inputs remained verbatim. The Bprime system prompt retains the B phrase "exactly one complete"; historical Rprime says "one complete". Other than the decision-related deletion, all B DSL signatures, examples, and hardware and execution profile content match. Scope evidence and constrained decoding were absent from both B/Bprime requests.

The paired estimates support no clear improvement of Bprime over B in native or effective yields. In the no-declaration comparison the point estimates favor examples, with paired intervals spanning zero.
