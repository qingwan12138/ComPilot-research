# R2.2 frozen 24-run Pilot report

**24/24 runs and Finalizers PASS; execution COMPLETE. Full local byte-reproduction NOT PASSED.**

Main observation: C did not improve typical cross-kernel performance over A (+0.061%) and trailed B (-29.50%) and D (-28.73%). D achieved near-B typical performance using zero LLM requests. This is a 3-seed pilot, not evidence of significance or a causal attribution of the performance gap to P.

Integrity: archive SHA-256 `b160edae71c77948aa0985cb95fa07d025eca31d02781f776016ec7edbaef18f`, 21,946,310 bytes; all 1,928 sealed files match. Local raw export --check PASS. Local summary --check FAIL: only `/aggregate_search_curves/C/candidate_attempts/1/geomean_median` differs (Linux 1.2929327213584199 vs Windows 1.29293272135842, 1 ULP). Direct math.log probes identify platform floating-point behavior. All final performance, costs and budgets match. Remote export and summary --check both PASS. Original summary and frozen code were not modified; no tolerance was substituted for the strict check. See verification.json.

The complete archive is safe locally. CPU is idle; GPU inference service remains up but has no further experiment scheduled. Await user release confirmation.

Execution commit: `d77c013f4d8e69b1530ba4f210f6eb16a3cc57be`. Date: 2026-12-04 (Asia/Shanghai).

Original Smoke UNKNOWN and GEMM A/C supplemental PASS remain separate, unchanged evidence. This Pilot was explicitly authorized after both. No code/strategy/budget changes or selective reruns.

| Arm | Completed | Finalizer PASS | HTTP | Candidates | Unique numerical-VALID schedules | Tokens | B / E | Search wall seconds |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| A | 6/6 | 6/6 | 103 | 89 | 30 | 264505 | 31 / 28 | 437.43 |
| B | 6/6 | 6/6 | 113 | 76 | 33 | 322680 | 33 / 33 | 235.23 |
| C | 6/6 | 6/6 | 104 | 83 | 41 | 300614 | 41 / 41 | 239.04 |
| D | 6/6 | 6/6 | 0 | 24 | 24 | 0 | 24 / 24 | 45.63 |

## Performance: independent Finalizer

| Arm | GEMM median | GEMM Best-of-3 | 3mm median | 3mm Best-of-3 | GM median | GM Best-of-3 |
|---|---:|---:|---:|---:|---:|---:|
| A | 1.309847x | 1.324338x | 3.617060x | 3.617489x | 2.176648x | 2.188784x |
| B | 2.649314x | 2.856601x | 3.602332x | 3.604942x | 3.089289x | 3.209031x |
| C | 1.337136x | 1.681135x | 3.547554x | 3.623295x | 2.177972x | 2.468046x |
| D | 2.583120x | 2.618396x | 3.615183x | 3.625647x | 3.055888x | 3.081133x |

Relative ratios (C / comparator, not percentage-point differences):

```json
{
  "C/B": {
    "median_at30": 0.7050074170324782,
    "best_of_3_at30": 0.7690937020920372,
    "per_kernel": {
      "gemm": {
        "median_at30": 0.5047102039055907,
        "best_of_3_at30": 0.5885089772367018
      },
      "3mm": {
        "median_at30": 0.9847937573375878,
        "best_of_3_at30": 1.0050910784318052
      }
    }
  },
  "C/A": {
    "median_at30": 1.0006083816356461,
    "best_of_3_at30": 1.1275873866906774,
    "per_kernel": {
      "gemm": {
        "median_at30": 1.0208334575987796,
        "best_of_3_at30": 1.269415721639941
      },
      "3mm": {
        "median_at30": 0.9807840112868017,
        "best_of_3_at30": 1.0016051423889236
      }
    }
  },
  "C/D": {
    "median_at30": 0.7127132922546262,
    "best_of_3_at30": 0.8010188916640556,
    "per_kernel": {
      "gemm": {
        "median_at30": 0.5176436632837198,
        "best_of_3_at30": 0.6420477060103787
      },
      "3mm": {
        "median_at30": 0.9812932582505429,
        "best_of_3_at30": 0.9993513858802572
      }
    }
  }
}
```

## Every run

| Run | Result | Finalizer speedup | HTTP | Candidates | Termination |
|---|---|---:|---:|---:|---|
| 01-gemm-MEDIUM-s17-C | PASS | 1.3371358071952264 | 29 | 21 | STOP |
| 02-gemm-MEDIUM-s17-D | PASS | 2.5389139105102467 | 0 | 5 | STOP |
| 03-gemm-MEDIUM-s17-B | PASS | 1.3354304856504784 | 29 | 18 | STOP |
| 04-gemm-MEDIUM-s17-A | PASS | 1.324337799851116 | 6 | 5 | STOP |
| 05-gemm-MEDIUM-s89-B | PASS | 2.649313996127065 | 13 | 9 | STOP |
| 06-gemm-MEDIUM-s89-A | PASS | 1.0 | 2 | 1 | STOP |
| 07-gemm-MEDIUM-s89-D | PASS | 2.583120208046175 | 0 | 5 | STOP |
| 08-gemm-MEDIUM-s89-C | PASS | 1.6811352238930564 | 13 | 17 | STOP |
| 09-3mm-MEDIUM-s89-C | PASS | 1.0 | 13 | 9 | STOP |
| 10-3mm-MEDIUM-s89-A | PASS | 3.6174887383095062 | 30 | 27 | BUDGET_EXHAUSTED |
| 11-3mm-MEDIUM-s89-D | PASS | 3.6028865721732304 | 0 | 3 | STOP |
| 12-3mm-MEDIUM-s89-B | PASS | 1.3865932969330699 | 13 | 10 | STOP |
| 13-gemm-MEDIUM-s41-B | PASS | 2.8566008148026834 | 24 | 18 | STOP |
| 14-gemm-MEDIUM-s41-D | PASS | 2.6183961225240804 | 0 | 5 | STOP |
| 15-gemm-MEDIUM-s41-A | PASS | 1.3098471618871683 | 30 | 26 | BUDGET_EXHAUSTED |
| 16-gemm-MEDIUM-s41-C | PASS | 1.3061889896098753 | 10 | 8 | STOP |
| 17-3mm-MEDIUM-s41-C | PASS | 3.6232953228248204 | 10 | 7 | STOP |
| 18-3mm-MEDIUM-s41-A | PASS | 3.61705966069391 | 30 | 26 | STOP |
| 19-3mm-MEDIUM-s41-B | PASS | 3.602332220981929 | 5 | 3 | STOP |
| 20-3mm-MEDIUM-s41-D | PASS | 3.615182569789237 | 0 | 3 | STOP |
| 21-3mm-MEDIUM-s17-A | PASS | 3.6057839142953396 | 5 | 4 | STOP |
| 22-3mm-MEDIUM-s17-B | PASS | 3.604942278940603 | 29 | 18 | STOP |
| 23-3mm-MEDIUM-s17-D | PASS | 3.625646968641884 | 0 | 3 | STOP |
| 24-3mm-MEDIUM-s17-C | PASS | 3.547554283079051 | 29 | 21 | STOP |

## Mapping, parameter expansion and rejection diagnostics

```json
{
  "A": {
    "http": 103,
    "candidates": 89,
    "unique_valid_schedules": 30,
    "unknown_valid_id_count": 0,
    "tokens": 264505,
    "mapping_hits": 0,
    "mapped_references": 0,
    "parameter_cohorts": 0,
    "parameter_planned": 0,
    "parameter_truncated_cohorts": 0,
    "nonoriginal_attempts": 0,
    "nonoriginal_valid_measured": 0,
    "completed": 6,
    "finalizer_pass": 6,
    "raw_status_counts": {
      "LEXICALLY_REJECTED": 4,
      "CONFIRMED": 35,
      "rebind_required": 28,
      "UNCONFIRMED": 10,
      "NOISY_RETRY_EXHAUSTED": 7,
      "illegal": 4,
      "DECISION_REJECTED": 1
    },
    "transition_rejected_receipt_nodes": 0,
    "infrastructure_fault_nodes": 0,
    "nonoriginal_candidate_budget_share": 0.0
  },
  "B": {
    "http": 113,
    "candidates": 76,
    "unique_valid_schedules": 33,
    "unknown_valid_id_count": 0,
    "tokens": 322680,
    "mapping_hits": 20,
    "mapped_references": 32,
    "parameter_cohorts": 0,
    "parameter_planned": 0,
    "parameter_truncated_cohorts": 0,
    "nonoriginal_attempts": 0,
    "nonoriginal_valid_measured": 0,
    "completed": 6,
    "finalizer_pass": 6,
    "raw_status_counts": {
      "CERTIFICATION_REJECTED": 6,
      "CONFIRMED": 33,
      "SCOPE_CONFLICT": 8,
      "DUPLICATE": 2,
      "STRUCTURE_CONFLICT": 16,
      "INVALID_SUBMISSION": 5,
      "STALE_ROLE": 5,
      "BATCH_NOT_INDEPENDENT": 1
    },
    "transition_rejected_receipt_nodes": 0,
    "infrastructure_fault_nodes": 0,
    "nonoriginal_candidate_budget_share": 0.0
  },
  "C": {
    "http": 104,
    "candidates": 83,
    "unique_valid_schedules": 41,
    "unknown_valid_id_count": 0,
    "tokens": 300614,
    "mapping_hits": 26,
    "mapped_references": 38,
    "parameter_cohorts": 5,
    "parameter_planned": 20,
    "parameter_truncated_cohorts": 0,
    "nonoriginal_attempts": 15,
    "nonoriginal_valid_measured": 9,
    "completed": 6,
    "finalizer_pass": 6,
    "raw_status_counts": {
      "CERTIFICATION_REJECTED": 10,
      "CONFIRMED": 39,
      "SCOPE_CONFLICT": 6,
      "STRUCTURE_CONFLICT": 19,
      "UNCONFIRMED": 2,
      "STALE_ROLE": 1,
      "INVALID_SUBMISSION": 4,
      "BATCH_NOT_INDEPENDENT": 1,
      "DUPLICATE": 1
    },
    "transition_rejected_receipt_nodes": 0,
    "infrastructure_fault_nodes": 0,
    "nonoriginal_candidate_budget_share": 0.18072289156626506
  },
  "D": {
    "http": 0,
    "candidates": 24,
    "unique_valid_schedules": 24,
    "unknown_valid_id_count": 0,
    "tokens": 0,
    "mapping_hits": 0,
    "mapped_references": 0,
    "parameter_cohorts": 3,
    "parameter_planned": 12,
    "parameter_truncated_cohorts": 0,
    "nonoriginal_attempts": 9,
    "nonoriginal_valid_measured": 9,
    "completed": 6,
    "finalizer_pass": 6,
    "raw_status_counts": {
      "CONFIRMED": 24
    },
    "transition_rejected_receipt_nodes": 0,
    "infrastructure_fault_nodes": 0,
    "nonoriginal_candidate_budget_share": 0.375
  }
}
```

P budget share is descriptive, not evidence of the causal effect of displaced requests. Different STOP behavior is retained. Full per-proposal event indexes and SHA-256 references are in audit.json.

## Separate budget curves

| Arm | Axis | Budget | GM median search incumbent |
|---|---|---:|---:|
| A | candidate_attempts | 0 | 1.0 |
| A | candidate_attempts | 5 | 2.1784736822810333 |
| A | candidate_attempts | 10 | 2.1784736822810333 |
| A | candidate_attempts | 15 | 2.1784736822810333 |
| A | candidate_attempts | 20 | 2.1784736822810333 |
| A | candidate_attempts | 30 | 2.1784736822810333 |
| A | http_requests | 0 | 1.0 |
| A | http_requests | 5 | 1.8953092921507355 |
| A | http_requests | 10 | 2.1784736822810333 |
| A | http_requests | 15 | 2.1784736822810333 |
| A | http_requests | 20 | 2.1784736822810333 |
| A | http_requests | 30 | 2.1784736822810333 |
| A | distinct_schedules | 0 | None |
| A | distinct_schedules | 5 | None |
| A | distinct_schedules | 10 | None |
| A | distinct_schedules | 15 | None |
| A | distinct_schedules | 20 | None |
| A | distinct_schedules | 30 | None |
| B | candidate_attempts | 0 | 1.0 |
| B | candidate_attempts | 5 | 1.301514684649729 |
| B | candidate_attempts | 10 | 3.0572527957219617 |
| B | candidate_attempts | 15 | 3.06557596236845 |
| B | candidate_attempts | 20 | 3.06557596236845 |
| B | candidate_attempts | 30 | 3.06557596236845 |
| B | http_requests | 0 | 1.0 |
| B | http_requests | 5 | 1.301514684649729 |
| B | http_requests | 10 | 2.261489719595863 |
| B | http_requests | 15 | 3.0572527957219617 |
| B | http_requests | 20 | 3.06557596236845 |
| B | http_requests | 30 | 3.06557596236845 |
| B | distinct_schedules | 0 | None |
| B | distinct_schedules | 5 | None |
| B | distinct_schedules | 10 | None |
| B | distinct_schedules | 15 | None |
| B | distinct_schedules | 20 | None |
| B | distinct_schedules | 30 | None |
| C | candidate_attempts | 0 | 1.0 |
| C | candidate_attempts | 5 | 1.2987835275847053 |
| C | candidate_attempts | 10 | 1.6347967566449257 |
| C | candidate_attempts | 15 | 2.1714405884736556 |
| C | candidate_attempts | 20 | 2.1714405884736556 |
| C | candidate_attempts | 30 | 2.1714405884736556 |
| C | http_requests | 0 | 1.0 |
| C | http_requests | 5 | 1.2987835275847053 |
| C | http_requests | 10 | 1.6326457258112248 |
| C | http_requests | 15 | 2.1714405884736556 |
| C | http_requests | 20 | 2.1714405884736556 |
| C | http_requests | 30 | 2.1714405884736556 |
| C | distinct_schedules | 0 | None |
| C | distinct_schedules | 5 | None |
| C | distinct_schedules | 10 | None |
| C | distinct_schedules | 15 | None |
| C | distinct_schedules | 20 | None |
| C | distinct_schedules | 30 | None |
| D | candidate_attempts | 0 | 1.0 |
| D | candidate_attempts | 5 | 3.0684138134836383 |
| D | candidate_attempts | 10 | 3.0684138134836383 |
| D | candidate_attempts | 15 | 3.0684138134836383 |
| D | candidate_attempts | 20 | 3.0684138134836383 |
| D | candidate_attempts | 30 | 3.0684138134836383 |
| D | distinct_schedules | 0 | 1.0 |
| D | distinct_schedules | 5 | 3.0684138134836383 |
| D | distinct_schedules | 10 | 3.0684138134836383 |
| D | distinct_schedules | 15 | 3.0684138134836383 |
| D | distinct_schedules | 20 | 3.0684138134836383 |
| D | distinct_schedules | 30 | 3.0684138134836383 |

D has no HTTP curve. Distinct-schedule curves retain UNKNOWN when identities are incomplete. Candidate-attempt curves count failed and duplicate proposals; they are not distinct-schedule curves. Curves show search incumbents, not retrospective Finalizer performance.

## Native legality and costs

```json
{
  "diagnostics": {
    "A": {
      "native_legality_rate": {
        "numerator": 52,
        "denominator": 56,
        "unknown": 0,
        "value": 0.9285714285714286
      },
      "native_legality_unknown": 33,
      "certification_rate": {
        "numerator": 52,
        "denominator": 89,
        "unknown": 0,
        "value": 0.5842696629213483
      },
      "numerical_valid_rate": {
        "numerator": 52,
        "denominator": 89,
        "unknown": 0,
        "value": 0.5842696629213483
      }
    },
    "B": {
      "native_legality_rate": {
        "numerator": 35,
        "denominator": 40,
        "unknown": 0,
        "value": 0.875
      },
      "native_legality_unknown": 36,
      "certification_rate": {
        "numerator": 35,
        "denominator": 76,
        "unknown": 0,
        "value": 0.4605263157894737
      },
      "numerical_valid_rate": {
        "numerator": 33,
        "denominator": 76,
        "unknown": 0,
        "value": 0.4342105263157895
      }
    },
    "C": {
      "native_legality_rate": {
        "numerator": 42,
        "denominator": 49,
        "unknown": 0,
        "value": 0.8571428571428571
      },
      "native_legality_unknown": 34,
      "certification_rate": {
        "numerator": 42,
        "denominator": 83,
        "unknown": 0,
        "value": 0.5060240963855421
      },
      "numerical_valid_rate": {
        "numerator": 41,
        "denominator": 83,
        "unknown": 0,
        "value": 0.4939759036144578
      }
    },
    "D": {
      "native_legality_rate": {
        "numerator": 24,
        "denominator": 24,
        "unknown": 0,
        "value": 1.0
      },
      "native_legality_unknown": 0,
      "certification_rate": {
        "numerator": 24,
        "denominator": 24,
        "unknown": 0,
        "value": 1.0
      },
      "numerical_valid_rate": {
        "numerator": 24,
        "denominator": 24,
        "unknown": 0,
        "value": 1.0
      }
    }
  },
  "costs": {
    "A": {
      "input_tokens": 255821,
      "output_tokens": 8684,
      "search_wall_seconds": 437.42696418299965,
      "http_requests": 103,
      "g3_binder_calls": 0,
      "native_legality_calls": 1878,
      "native_prefix_replay_steps": 173,
      "B": 31,
      "V": 23,
      "E": 28,
      "state_cert_seconds": 190.63683246600112,
      "candidate_attempts": 89,
      "total_tokens": 264505,
      "distinct_schedules": null
    },
    "B": {
      "input_tokens": 316218,
      "output_tokens": 6462,
      "search_wall_seconds": 235.22871786199994,
      "http_requests": 113,
      "g3_binder_calls": 51,
      "native_legality_calls": 1815,
      "native_prefix_replay_steps": 220,
      "B": 33,
      "V": 33,
      "E": 33,
      "state_cert_seconds": 51.74701073099868,
      "candidate_attempts": 76,
      "total_tokens": 322680,
      "distinct_schedules": null
    },
    "C": {
      "input_tokens": 294851,
      "output_tokens": 5763,
      "search_wall_seconds": 239.04147757300052,
      "http_requests": 104,
      "g3_binder_calls": 63,
      "native_legality_calls": 1924,
      "native_prefix_replay_steps": 229,
      "B": 41,
      "V": 41,
      "E": 41,
      "state_cert_seconds": 56.076139674997194,
      "candidate_attempts": 83,
      "total_tokens": 300614,
      "distinct_schedules": null
    },
    "D": {
      "input_tokens": 0,
      "output_tokens": 0,
      "search_wall_seconds": 45.63232524199884,
      "http_requests": 0,
      "g3_binder_calls": 24,
      "native_legality_calls": 390,
      "native_prefix_replay_steps": 45,
      "B": 24,
      "V": 24,
      "E": 24,
      "state_cert_seconds": 9.706337934999283,
      "candidate_attempts": 24,
      "total_tokens": 0,
      "distinct_schedules": 24
    }
  }
}
```

Search costs above exclude initialization and Finalizer, matching the frozen metric. Their complete physical receipts remain in the archive. Evidence verification and archive checksums are recorded separately. CPU/GPU remain idle awaiting release authorization; no subsequent experiment is started.
