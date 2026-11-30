from dataclasses import asdict, replace
from m3_search.keys import ArtifactCacheKey
from itertools import product

import pytest

from m3_search.diff_step import macro_diff, replay
from m3_search.distiller import distill
from test_m3_0 import engine, Hooks, OP


A = "C.Reverse(L0)"
B = "C.Parallelize(L1)"


def test_ordered_minimal_scripts():
    # Independent shortest-path oracle for all two-action sequences through length three.
    schedules = [s for n in range(4) for s in product((A, B), repeat=n)]
    for source in schedules:
        distances = {source: 0}
        frontier = [source]
        for s in frontier:
            for i in range(len(s) + 1):
                neighbors = [s[:i] + (op,) + s[i:] for op in (A, B)] if len(s) < 3 else []
                if i < len(s):
                    neighbors += [s[:i] + s[i+1:]] + [s[:i] + (op,) + s[i+1:] for op in (A, B)]
                for item in neighbors:
                    if item not in distances:
                        distances[item] = distances[s] + 1
                        frontier.append(item)
        for target in schedules:
            macro = macro_diff(source, target)
            assert list(target) == replay(source, [asdict(edit) for edit in macro.edits])
            assert len(macro.edits) == distances[target]
            assert macro == macro_diff(source, target)
    assert macro_diff([OP], ["C.Unroll(L0,8)"]).edits[0].kind == "PARAMETERS"
    assert macro_diff([OP], [OP]).kind == "NO_OP"
    assert macro_diff(None, []).reason == "UNKNOWN_PARENT"
    assert macro_diff([], ["bad"]).reason == "INVALID_ACTION"
    with pytest.raises(ValueError):
        replay([A], macro_diff([B], []).edits)


def test_one_macro_one_child_and_noop_attempt():
    ctl, hooks = engine(max_expand=1), Hooks()
    hooks.schedule = [A, OP, B]
    result = ctl.step(hooks)
    assert result.status == "CONFIRMED"
    edge, = ctl.tree.edges
    child = ctl.tree.nodes[result.child_id]
    assert child.depth == 1 and edge.edit_count == 3 and edge.edge_kind == "MACRO_STEP"
    assert child.raw_schedule == replay([], edge.edit_ops) == result.raw_response["full"]
    second = ctl.step(hooks)
    assert second.status == "NO_OP" and second.parent_id == child.node_id
    assert second.stages["MACRO_DIFF"] == {"edit_ops": [], "edit_count": 0, "edge_kind": "NO_OP",
                                          "reason": "UNCHANGED_PARSED_SCHEDULE"}
    assert len(ctl.tree.nodes) == 2 and len(ctl.tree.edges) == 1
    assert "NO_OP" in distill(ctl.tree, child, 4096)


def test_frozen_macro_acceptance():
    import json
    from pathlib import Path
    summary = json.loads((Path(__file__).resolve().parents[1] / "reports/bprime-single-step.json")
                         .read_text())["macro_summary"]
    assert summary["outcomes"] == {"SINGLE_STEP": 93, "MACRO_STEP": 224, "NO_OP": 10, "NOT_COMPARABLE": 63}
    assert summary["accepted"] == summary["changing"] == 317
    assert summary["accepted_over_all"] == 317/390
    assert summary["accepted_over_comparable"] == 317/327
    assert summary["accepted_over_changing"] == 1


def test_macro_witnesses_include_removed_and_added_targets_only():
    ctl, hooks = engine(max_expand=1), Hooks()
    keep = "C.Parallelize(L0)"
    hooks.schedule = ["D.Reverse(L0)", keep, "F.Unroll(L0,2)"]
    assert ctl.step(hooks).child_id
    hooks.key = replace(hooks.key, artifact=ArtifactCacheKey("e" * 64))
    hooks.schedule = [keep, "E.Unroll(L0,4)"]
    assert ctl.step(hooks).child_id
    edge = ctl.tree.edges[-1]
    assert edge.target_computations == ["D", "F", "E"]
    assert [op["kind"] for op in edge.edit_ops] == ["DELETE", "REPLACE"]
    assert edge.edit_witnesses[0]["before"]["computations"] == ["D"]
    assert edge.edit_witnesses[1]["after"]["params"] == [4]

@pytest.mark.parametrize("survivor,ambiguous", [("C/rebound", True), ("C/i", False)])
def test_duplicate_text_with_different_native_bindings(survivor, ambiguous):
    ctl, hooks = engine(max_expand=1), Hooks()
    bind = hooks.bind
    def stage_sensitive(parent, proposal):
        result = bind(parent, proposal)
        witness = result["skeleton_witness"]
        witness["lineage"].extend(["C/inner", "C/rebound"])
        if len(proposal) == 2:
            witness["actions"][1]["iterators"] = ["C/inner"]
        else:
            witness["actions"][0]["iterators"] = [survivor]
        return result
    hooks.bind = stage_sensitive
    hooks.schedule = [A, A]
    assert ctl.step(hooks).child_id
    hooks.key = replace(hooks.key, artifact=ArtifactCacheKey("e" * 64))
    hooks.schedule = [A]
    assert ctl.step(hooks).child_id
    edge = ctl.tree.edges[-1]
    if ambiguous:
        assert edge.edit_witnesses == [{"before": {"binding": "WITNESS_AMBIGUOUS", "dsl": A}, "after": None}]
        assert edge.stable_iterators == []
    else:
        assert edge.edit_witnesses[0]["before"]["iterators"] == edge.stable_iterators == ["C/inner"]


def test_ordered_fuse_rejects_reversed_native_operands():
    ctl, hooks = engine(), Hooks()
    hooks.schedule = ["C.Fuse(D,L0)"]
    bind = hooks.bind
    def reversed_bind(parent, proposal):
        result = bind(parent, proposal)
        result["skeleton_witness"]["actions"][0]["computations"].reverse()
        return result
    hooks.bind = reversed_bind
    attempt = ctl.step(hooks)
    assert attempt.status == "BIND_FAILED" and ctl.ledger["B"] == 0


@pytest.mark.parametrize("field,value", [("index", None), ("dsl", None), ("index", False), ("index", 1),
                                         ("dsl", "C.Reverse(L1)")])
def test_bound_row_requires_exact_action_and_index(field, value):
    ctl, hooks = engine(), Hooks()
    hooks.schedule = [A]
    bind = hooks.bind
    def altered(parent, proposal):
        result = bind(parent, proposal)
        row = result["skeleton_witness"]["actions"][0]
        if value is None:
            del row[field]
        else:
            row[field] = value
        return result
    hooks.bind = altered
    assert ctl.step(hooks).status == "BIND_FAILED"
    assert ctl.ledger["S"] == 0


@pytest.mark.parametrize("mutation", ["valid", "absent", "swapped", "concrete", "iterator", "scope", "affected"])
def test_fuse_bound_operand_evidence(mutation):
    ctl, hooks = engine(), Hooks()
    hooks.schedule = ["C.Fuse(D,L0)"]
    bind = hooks.bind
    def altered(parent, proposal):
        result = bind(parent, proposal)
        row = result["skeleton_witness"]["actions"][0]
        operands = row["operand_bindings"]
        if mutation == "absent":
            del row["operand_bindings"]
        elif mutation == "swapped":
            operands.reverse()
        elif mutation == "concrete":
            operands[0]["computation"] = "D"
        elif mutation == "iterator":
            operands[0]["iterator"] = operands[1]["iterator"]
        elif mutation == "scope":
            operands[0]["scope"] = ["D"]
        elif mutation == "affected":
            row["affected_computations"] = ["D"]
        return result
    hooks.bind = altered
    result = ctl.step(hooks)
    assert result.status == ("CONFIRMED" if mutation == "valid" else "BIND_FAILED")
    if mutation != "valid":
        assert ctl.ledger["S"] == 0


def test_duplicate_text_and_iterator_with_different_native_scope():
    ctl, hooks = engine(max_expand=1), Hooks()
    bind = hooks.bind
    def altered(parent, proposal):
        result = bind(parent, proposal)
        for index, row in enumerate(result["skeleton_witness"]["actions"]):
            row["scope"] = ["scope-one", "scope-two"][index] if len(proposal) == 2 else "new-scope"
        return result
    hooks.bind = altered
    hooks.schedule = [A, A]
    assert ctl.step(hooks).child_id
    hooks.key = replace(hooks.key, artifact=ArtifactCacheKey("e" * 64))
    hooks.schedule = [A]
    assert ctl.step(hooks).child_id
    edge = ctl.tree.edges[-1]
    assert edge.edit_witnesses == [{"before": {"binding": "WITNESS_AMBIGUOUS", "dsl": A}, "after": None}]
    assert edge.stable_iterators == []


@pytest.mark.parametrize("drop_binding", [False, True])
def test_grouped_target_records_concrete_iterator_owner(drop_binding):
    ctl, hooks = engine(), Hooks()
    hooks.schedule = [A]
    bind = hooks.bind
    def grouped(parent, proposal):
        result = bind(parent, proposal)
        witness = result["skeleton_witness"]
        witness.update(computations=["first", "second"], targets={"C": ["first", "second"]},
                       lineage=["first/i", "second/i"])
        row = witness["actions"][0]
        row.update(computations=["first", "second"], iterators=["first/i"], scope='["first","second"]',
                   affected_computations=["first", "second"])
        if not drop_binding:
            row["operand_bindings"] = [dict(target="C", computation="first", iterator="first/i",
                                            scope=["first", "second"])]
        return result
    hooks.bind = grouped
    assert ctl.step(hooks).status == ("BIND_FAILED" if drop_binding else "CONFIRMED")
