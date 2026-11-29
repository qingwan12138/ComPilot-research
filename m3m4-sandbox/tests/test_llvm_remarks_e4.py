from m4_static.llvm_remarks_e4 import parse_yaml, parse_text, map_remarks, feedback


def test_yaml_filters_pass_and_preserves_reason() -> None:
    text = """--- !Missed
Pass: loop-vectorize
Name: CantVectorize
Function: kernel
DebugLoc: {File: a.cpp, Line: 4, Column: 1}
Args: [{String: 'unsafe '}, {String: dependence, DebugLoc: {Line: 5}}]
--- !Passed
Pass: inline
Function: kernel
"""
    rec, = parse_yaml(text)
    assert (rec["kind"], rec["reason"]) == ("MISSED", "unsafe dependence")
    assert map_remarks([rec], "kernel")[0]["scope"] == "KERNEL"
    for label, data in [("COMPUTATION", {"computation":"A"}), ("LOOP", {"loop":"i"})]:
        mapping = {("a.cpp", 4, 1): {"function":"kernel", **data}}
        assert map_remarks([rec], "kernel", mapping)[0]["scope"] == label
        assert map_remarks([{**rec, "function":"helper"}], "kernel", mapping)[0]["scope"] == "UNKNOWN"


def test_text_tags_and_unknown_halide() -> None:
    text = """a.c:3:1: remark: yes [-Rpass=loop-vectorize]
a.c:4:1: remark: no [-Rpass-missed=slp-vectorizer]
a.c:5:1: remark: cost [-Rpass-analysis=loop-vectorize]
remark: <unknown>:0:0: loop not vectorized
a.c:1:1: remark: vector [-Rpass=inline]"""
    rows = parse_text(text)
    assert [x["kind"] for x in rows] == ["PASSED","MISSED","ANALYSIS","UNKNOWN"]
    assert rows[-1]["reason"] == "loop not vectorized"
    assert feedback(map_remarks(rows, "kernel")) == {"LLVM_REMARKS":"UNAVAILABLE","unassigned_count":4}
    scoped = map_remarks(rows, "kernel", {("a.c",3,1):{"function":"kernel","loop":"j"}})
    assert len(feedback(scoped)["LLVM_REMARKS"]) == 1

def test_malformed_documents_and_optional_fields() -> None:
    rows = parse_yaml("""--- !Missed
Pass: [broken
--- !Passed
Pass: loop-vectorize
Function: [bad]
DebugLoc: {File: [bad], Line: 1}
Args: [1, null, {String: ok}]
--- !Missed
Pass: loop-vectorize
Args: broken
""")
    assert len(rows) == 2
    assert [r["reason"] for r in rows] == ["ok", ""]
    assert feedback(map_remarks(rows, "a"))["LLVM_REMARKS"] == "UNAVAILABLE"
