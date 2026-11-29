# Frozen B′ front end and feedback slot

Paths below are relative to the read-only feasibility-v1.1 tree. The sandbox imports no frozen planner, server, compiler or inference modules.

| Frozen source | Observed contract |
|---|---|
| reference/src/compilot_utils.py lines 283, 681–708, 816–817 | LOCALIZE_ILLEGALITY defaults to "0". On an illegal compound schedule, the optional helper rebuilds each isolated action and calls is_legal(), skipping exceptions. It can identify individually illegal actions or a combination. It does not find a first illegal prefix. |
| P1-Batch1/freeze/policy.json and P1-Batch1/driver.py lines 160–172 | Frozen Bprime + V-G has no enabled experimental modules. Its bound-candidate path consumes bind() and BindingError rather than get_compiler_response(). The sandbox leaves the reference localizer disabled. No equivalence claim is made about enabling it. |
| P0.6-final/vg/binding.py lines 151–157, 190–213, 284–286, 389–396 | BindingError carries outcome, state, steps, calls and the native reason in str(error). A failed action carries its before-state and error. The receipt's confirmed negative legality result distinguishes native rejection from a binding failure. Matching loop numbers alone cannot prove shared iterators. |
| P1-Batch1/driver.py lines 83–86, 106–113, 163–169, 296–298 | planner.json stores the original feedback including the last accepted visible state, bindings and prefix_calls. The next prompt inserts state['feedback'] after Last compiler feedback. Append only at this slot. The frozen driver already charges len(prefix_calls) to S. |
| P1-Batch1/instrumentation/frozen/backend.py lines 216–222 | A terminal native rejection may only establish illegality of the full candidate. It supplies no independently localized first prefix. |

## Sandbox API

Pass a frozen planner transaction to the relevant adapter. A raw candidate.json can establish the original outcome but normally lacks per-action evidence. LegalityAdapter.from_error and VGScopeConflictAdapter.from_error also consume the real BindingError shape. A witnessed failed step is labelled FIRST_OBSERVED_ILLEGAL_PREFIX. The recorded native schedule string supplies the exact in-run prefix identity for IllegalPrefixMemory, keyed by run, workload, source, compiler, target, scope and failure category. Retry of the same occurrence preserves the first observation.

```python
from m4_static.frontend_diag import VGScopeConflictAdapter, LegalityAdapter
from m4_static.formatter import append_feedback, CodegenEvent

event = VGScopeConflictAdapter.from_receipt(row) or LegalityAdapter.from_receipt(row)
if row["record"]["outcome"] == "ran" and compared_record is not None:
    event = CodegenEvent.from_record(compared_record, remark=mapped_remark)
feedback = append_feedback(row["feedback"], event)
```

compared_record is binary_e1.compare(candidate, baseline) or its schema.serialize output. mapped_remark is one llvm_remarks_e4.map_remarks record, or None. append_feedback returns the original prefix verbatim, including reported speedup and uncertainty. It adds at most three complete groups within 120 tokens. The default uses a conservative UTF-8 byte bound for the frozen byte-BPE tokenizer. A caller may pass token_count for exact counts with special tokens disabled. Unassigned remarks, incomparable deltas and unsupported events add no such claims.

P1-Batch1/runs/fdtd-2d-MEDIUM-s23/p021/planner.json records that comp00/ey_slice could not bind L2 while L0 and L1 were visible. In p026/planner.json action 1 has a native negative result on the schedule following an accepted empty baseline. Both frozen receipts are read directly by the tests. Test fixtures also cover missing localization, run/scope isolation, repetition, token caps, preservation of existing feedback and optional independently recorded diagnostic cost.

Receipt reuse costs zero extra native S and solver H. with_extra_receipts counts each supplied additional native invocation and sums its recorded wall seconds. No new native invocations occur in these adapters. Static parsing, formatting and future context wall time belong in the caller’s H ledger. This offline audit verifies slot compatibility without an inference or execution run.

LegalityAdapter.from_localizer(hint) consumes the complete archived return string of the reference helper. A list of quoted actions preserves each confirmed illegal-in-isolation action, including commas inside action arguments. The all-actions-legal message records that each action passed alone. Empty or unrecognized text yields None. Neither accepted shape supplies a prefix index, canonical prefix or causal attribution. Additional solver calls and wall time require independent receipts.
