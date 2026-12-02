from dataclasses import replace
from types import SimpleNamespace
import json
from pathlib import Path
import pytest
from m4_static.frontend_diag import (PrefixContext, IllegalPrefixMemory, LegalityAdapter,
                                     VGScopeConflictAdapter)
from m4_static.formatter import append_feedback, CodegenEvent

# The checked-in Pilot B receipts exercise the same native scope/legality
# outcomes without depending on an unavailable P1 host's absolute directory.
RUN = Path(__file__).resolve().parents[1] / "pilot-c9i-multiseed/runs/B/fdtd-2d-MEDIUM-s23"


def receipt(n):
    return json.loads((RUN / n / "planner.json").read_text())


def test_frozen_binding_receipt_and_error():
    row = receipt("p021")
    event = VGScopeConflictAdapter.from_receipt(row)
    assert (event.comp_id, event.computation, event.requested, event.valid_levels) == ("comp00","ey_slice","L2",(0,1))
    err = SimpleNamespace(steps=row["bindings"], calls=row["prefix_calls"], outcome="rebind_required",
                          state=row["bindings"][-1]["before"])
    assert VGScopeConflictAdapter.from_error(err) == event
    assert LegalityAdapter.from_receipt(row) is None
    full = append_feedback(row["feedback"],event)
    assert full.startswith(row["feedback"] + "\n")
    assert "Visible levels: L0, L1." in full[len(row["feedback"]):]


def test_frozen_negative_receipt_and_memory():
    row = receipt("p026")
    event = LegalityAdapter.from_receipt(row)
    assert event.step == 1 and event.canonical_prefix == row["prefix_calls"][-1]["schedule"]
    assert event.extra_s == 0 and event.extra_h == 0
    assert VGScopeConflictAdapter.from_receipt(row) is None
    ctx = PrefixContext("r", "w", "s", "cc", "t", "scope")
    memo = IllegalPrefixMemory()
    assert not memo.observe(ctx, event, "p026").repeat
    repeat = memo.observe(ctx,event,"p027")
    assert repeat.repeat and repeat.first_occurrence == "p026"
    assert "REPEAT_ILLEGAL_PREFIX" in append_feedback("",repeat)
    for field in vars(ctx):
        assert not memo.observe(replace(ctx, **{field:"different"}), event, "p027").repeat
    assert not memo.observe(ctx,event,"p027","other").repeat


def test_insufficient_receipt_does_not_invent_prefix():
    row = receipt("p026")
    row["prefix_calls"][-1]["legality"] = None
    assert LegalityAdapter.from_receipt(row).step is None
    assert LegalityAdapter.from_receipt(row["record"]).step is None


def test_event_filter_length_unknown_and_original_feedback():
    record = dict(COMPARABILITY="COMPARABLE", YMM_DELTA=24, STACK_FRAME_BYTES_DELTA=960,
                  IDENTITY_STATUS="KERNEL_CODE_CHANGED")
    original = "Verified, speedup 0.924x; noisy.  \n"
    event = CodegenEvent.from_record(record, dict(kind="MISSED",scope="UNKNOWN",reason="unassigned detail"))
    full = append_feedback(original,event)
    suffix = full[len(original):]
    assert full.startswith(original) and len(suffix.encode()) <= 120
    assert "YMM +24" in suffix and "frame bytes +960" in suffix and "unassigned" not in suffix
    assert append_feedback(original,None) == original
    mapped = dict(kind="MISSED",scope="KERNEL",reason="strided memory access")
    assert "strided memory access" in append_feedback("",CodegenEvent.from_record(record,mapped))
    assert "delta" not in append_feedback("",CodegenEvent.from_record(dict(record,COMPARABILITY="NOT_COMPARABLE")))
    assert full.count("Compiler observation:") == 1


def test_extra_checks_have_separate_budget():
    from m4_static.frontend_diag import DiagnosticCheck, LegalityFailure
    base = LegalityFailure()
    counted = LegalityAdapter.with_extra_receipts(base, [DiagnosticCheck(.25), DiagnosticCheck(.5)])
    assert (counted.extra_s, counted.extra_h, counted.step) == (2,.75,None)
    with pytest.raises(ValueError):
        DiagnosticCheck(float("nan"))


def test_exact_reference_localizer_return_forms():
    hint = ' Illegal on their own: "comp00.Tile2D(L0,L1,4,8)", "comp01.Parallelize(L0)".'
    failure = LegalityAdapter.from_localizer(hint)
    assert failure.illegal_in_isolation == ("comp00.Tile2D(L0,L1,4,8)", "comp01.Parallelize(L0)")
    assert failure.step is None and failure.canonical_prefix is None
    added = append_feedback("",failure)
    assert "Illegal in isolation" in added and "PREFIX" not in added and "cause" not in added
    all_legal = LegalityAdapter.from_localizer(" Each transformation is legal alone; the combination is the problem.")
    assert all_legal.all_legal_in_isolation and all_legal.step is None
    assert "Each action was legal in isolation." in append_feedback("",all_legal)
    assert LegalityAdapter.from_localizer("") is None
    assert LegalityAdapter.from_localizer(hint + " extra") is None


@pytest.mark.parametrize("identity", ["SO_IDENTICAL_TO_BASELINE", "KERNEL_IDENTICAL_TO_BASELINE",
                                      "IDENTICAL_TO_PRIOR_CANDIDATE"])
def test_duplicate_feedback_uses_unscheduled_reference(identity):
    event = CodegenEvent.from_record(dict(
        IDENTITY_STATUS=identity, COMPARABILITY="COMPARABLE",
        XMM_DELTA=7, YMM_DELTA=45, ZMM_DELTA=0,
        STACK_FRAME_BYTES_DELTA=80, STACK_MEMORY_OP_COUNT_DELTA=39,
        PARALLEL_CODEGEN="PARALLEL_REGION_GENERATED"))
    feedback = append_feedback("", event)
    assert len(feedback.encode()) <= 120
    if identity == "IDENTICAL_TO_PRIOR_CANDIDATE":
        assert all(s in feedback for s in ("prior", "XMM +7", "YMM +45",
                                           "frame B +80", "stack ops +39", "Parallel"))
    else:
        assert "baseline" in feedback
        assert all(s not in feedback for s in ("XMM", "frame", "Parallel"))


@pytest.mark.parametrize("damage", ["none", "native_false", "missing_after", "empty_after",
                                    "broken_chain", "wrong_state", "wrong_before"])
def test_rebind_receipt_consistency(damage):
    from m4_static.frontend_diag import binding_result_receipt

    report = json.loads((Path(__file__).resolve().parents[1] /
                         "reports/real-vg-macro-edge-verify.json").read_text())
    result = next(c["proposal_binding"] for c in report["cases"] if c["label"].endswith("/opt/20"))
    steps = result["steps"]
    if damage == "native_false":
        result["calls"][-1]["legality"] = result["native_results"][-1] = False
    elif damage == "missing_after":
        del steps[0]["after"]
    elif damage == "empty_after":
        steps[0]["after"] = {}
    elif damage == "broken_chain":
        steps[1]["before"] = {}
    elif damage == "wrong_state":
        result["state"] = {}
    elif damage == "wrong_before":
        steps[-1]["before"] = {}
    actions = result["proposal"].split("+")
    normalized = binding_result_receipt(result, actions, actions)
    assert (normalized is not None) == (damage == "none")


@pytest.mark.parametrize("error", [
    "ValueError: unknown computation ID comp99",
    "ValueError: unsupported transform parameter",
    "ValueError: reference structural precondition rejected action",
    "ValueError: native skew solver did not return usable factors",
])
def test_unlisted_rebind_failure_has_no_scope_diagnosis(error):
    row = receipt("p021")
    row["bindings"][-1]["error"] = error
    assert VGScopeConflictAdapter.from_receipt(row) == "UNKNOWN_BINDING_FAILURE"


@pytest.mark.parametrize("call", [{"legality": None}, {}, {"legality": 1}, {"legality": "true"}])
def test_scope_diagnosis_requires_explicit_native_success(call):
    row = receipt("p021")
    row["prefix_calls"] = [call]
    assert VGScopeConflictAdapter.from_receipt(row) == "RECEIPT_REJECTED"


def test_materialized_coordinate_conflict_matches_recorded_tree():
    report = json.loads((Path(__file__).resolve().parents[1] /
                         "reports/real-vg-macro-edge-verify.json").read_text())
    raw = next(c["proposal_binding"] for c in report["cases"] if c["label"].endswith("/opt/20"))
    row = dict(record=raw, bindings=raw["steps"], prefix_calls=raw["calls"])
    event = VGScopeConflictAdapter.from_receipt(row)
    assert (event.comp_id, event.computation, event.requested) == ("comp01", "AB", "L3")
    row["bindings"][-1]["error"] = row["bindings"][-1]["error"].replace("native schedule L5", "native schedule L3")
    assert VGScopeConflictAdapter.from_receipt(row) == "UNKNOWN_BINDING_FAILURE"


@pytest.mark.parametrize("with_steps,expected", [(True, "RECEIPT_REJECTED"),
                                                (False, "UNKNOWN_BINDING_FAILURE")])
def test_empty_prefix_calls(with_steps, expected):
    row = receipt("p021")
    row["prefix_calls"] = []
    if not with_steps:
        row["bindings"] = []
    assert VGScopeConflictAdapter.from_receipt(row) == expected
