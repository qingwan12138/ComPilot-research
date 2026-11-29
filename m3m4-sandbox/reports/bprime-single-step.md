# Frozen Bprime single-step compatibility

Each optimization logical ID with a raw HTTP receipt counts once, including uncommitted responses. Initialization, length retries and unresolved intent-only calls have separate counts. Comparable means two recoverable parsed DSL states. Rates measure syntax, independent of binding and verification.

| Cohort | Logical | Comparable | Single | Single / logical | Single / comparable | Multi | No change | STOP | Parse failure | Unknown parent | Truncated | Unusable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all | 390 | 327 | 93 | 23.8% | 28.4% | 224 | 10 | 5 | 56 | 0 | 2 | 0 |
| sealed | 262 | 229 | 76 | 29.0% | 33.2% | 149 | 4 | 3 | 29 | 0 | 1 | 0 |
| interrupted | 128 | 98 | 17 | 13.3% | 17.3% | 75 | 6 | 2 | 27 | 0 | 1 | 0 |
| committed | 387 | 325 | 93 | 24.0% | 28.6% | 222 | 10 | 5 | 56 | 0 | 1 | 0 |
| pending | 3 | 2 | 0 | 0.0% | 0.0% | 2 | 0 | 0 | 0 | 0 | 1 | 0 |

| Run | Cohort | Init HTTP | Opt HTTP | Logical opt | Pending logical | Intent only | Single | Comparable |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2mm-MEDIUM-s23 | interrupted | 1 | 19 | 19 | 1 | 0 | 4 | 18 |
| 3mm-MEDIUM-s11 | sealed | 1 | 45 | 44 | 0 | 0 | 6 | 34 |
| 3mm-MEDIUM-s23 | interrupted | 1 | 14 | 14 | 0 | 1 | 0 | 11 |
| cholesky-LARGE-s11 | sealed | 1 | 44 | 44 | 0 | 0 | 21 | 41 |
| durbin-LARGE-s23 | sealed | 1 | 46 | 46 | 0 | 0 | 21 | 40 |
| fdtd-2d-MEDIUM-s23 | sealed | 1 | 38 | 38 | 0 | 0 | 1 | 35 |
| gemm-LARGE-s11 | interrupted | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| gemm-MEDIUM-s23 | interrupted | 1 | 21 | 21 | 0 | 1 | 6 | 16 |
| jacobi-2d-LARGE-s11 | interrupted | 1 | 26 | 25 | 1 | 1 | 1 | 13 |
| jacobi-2d-LARGE-s23 | interrupted | 1 | 24 | 24 | 0 | 1 | 1 | 18 |
| ludcmp-LARGE-s11 | sealed | 1 | 43 | 42 | 0 | 0 | 1 | 34 |
| ludcmp-MEDIUM-s23 | sealed | 1 | 48 | 48 | 0 | 0 | 26 | 45 |
| mvt-MEDIUM-s11 | interrupted | 1 | 25 | 25 | 1 | 0 | 5 | 22 |
| seidel-2d-LARGE-s11 | interrupted | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

Single edit counts across all receipted logical optimization proposals: ADD 81, DELETE 3, REPLACE 5, PARAMETERS 4.

Each JSON proposal references its compressed request/response, SHA-256, request ID and prior active-state transaction. A root compares against an empty schedule only when the frozen user prompt explicitly names None None. The audit reads the current bound schedule from prior planner transactions and checks its complete DSL and skeleton ID against the recorded user message. Multi-edit proposals remain indivisible. No model call, compiler or timing run is part of this audit.

## Interface decision

224/327 comparable proposals have multiple edits. Under design v0.9 section 5.3, pause formal M3 sampling and reevaluate the frozen interface. This assessment describes historical Bprime prompts; it does not measure a prospective M3 policy.

HTTP accounting: {"initialization": 12, "optimization": 393, "optimization_retries": 3, "unresolved_intent_files": 4}. A pending length-limited receipt whose retry has only an intent is classified by its observed truncation. It is not a completed two-attempt failure.

# Frozen Bprime macro compatibility

Replay verified 327/327 comparable proposals (100.0%) and 327/390 receipted optimization rounds (83.8%).
Accepted by the syntax gate: 317/327 comparable (96.9%), 317/390 all (81.3%), 317/317 changing (100.0%).
Single steps: 93. Macro steps: 224. Rejected unchanged proposals: 10. Only changed proposals are candidates for an edge after downstream gates.

Excluded outcomes: {"PARSE_FAILURE": 56, "STOP": 5, "TRUNCATED": 2}.

| Ordered edits | Proposals |
|---:|---:|
| 0 | 10 |
| 1 | 93 |
| 2 | 85 |
| 3 | 24 |
| 4 | 47 |
| 5 | 8 |
| 6 | 23 |
| 7 | 13 |
| 8 | 12 |
| 9 | 4 |
| 10 | 2 |
| 12 | 6 |

The accompanying JSON includes each logical ID, source receipt digest, original parent/proposal DSL, ordered edits and replay verification. This is syntactic compatibility.
