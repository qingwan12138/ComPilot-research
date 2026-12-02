"""M3.0 deterministic controller fixtures; all receipts and durations are synthetic."""
import json
import math
from copy import deepcopy
from dataclasses import asdict, replace

import pytest
from m3_search.controller import Config, Controller
from m3_search.distiller import ContextOverflow, distill, scope_identity, top_two
from m3_search.keys import ArtifactCacheKey, KernelCodeKey, MeasurementCacheKey
from m3_search.selector import choose, paired_reward
from m3_search.state import SearchNode, checkpoint, recover


def root():
    return SearchNode("root", None, 0, "toy", [], [], {"C/i": "source/i"},
                      {"C": ["C/i"]}, {}, "unscheduled")


def contract():
    return MeasurementCacheKey(ArtifactCacheKey("a"*64), KernelCodeKey("kernel", "b"*64, "c"*64, "d"*64, "EM_X86_64", "sysv"),
                               "toy", "src", (4,), "fp32", "cc", "llvm", "halide", "tira", ("-O2",),
                               "cpu", "exec", 1, (0,), "paired", "baseline", "independent")


OP = "C.Unroll(L0,4)"


class Hooks:
    def __init__(self):
        self.schedule = [OP]
        self.key = contract()
        self.invalid = False
        self.confirmed = True
        self.stop = False
        self.illegal = False
        self.context = None
        self.nstatic = 0

    def request(self, context):
        self.context = context
        return {"content": context}, "request.json"

    def propose(self, request):
        return {"stop": self.stop, "full": list(self.schedule)}, "response.json"

    def parse(self, raw):
        return {"decision":"STOP"} if raw["stop"] else {"schedule": raw["full"]}

    def bind(self, parent, proposal):
        from m3_search.diff_step import action_parts, PARAMS
        actions = []
        computations = {"C"}
        for index, text in enumerate(proposal):
            target, op, args = action_parts(text)
            operands = [target, args[0]] if op == "Fuse" else [target]
            computations.update(operands)
            arity = PARAMS.get(op, 0)
            params = [int(v) for v in args[-arity:]] if arity else []
            if op == "Skew":
                params = list(self.skew)
            iterators = [name + "/i" for name in operands]
            extra = {}
            scope = "loop"
            if op == "Fuse":
                scope = json.dumps(sorted(operands), separators=(",", ":"))
                extra = dict(affected_computations=operands,
                             operand_bindings=[dict(target=name, computation=name, iterator=it, scope=[name])
                                               for name, it in zip(operands, iterators)])
            actions.append(dict(op=op, computations=operands, iterators=iterators, scope=scope,
                                index=index, dsl=f"{target}.{op}({','.join(args)})", **extra,
                                params=params, structure=[]))
        witness = dict(workload=parent.workload_key, source="fixture-source", shape=[4],
                       computations=sorted(computations), lineage=sorted(c+"/i" for c in computations), actions=actions)
        return dict(ok=True, active_schedule=proposal, iterator_lineage={"C/i":"source/i"},
                    computation_scope={c:["C/i"] for c in computations}, parameter_instance={"k":4},
                    preconditions={}, skeleton_witness=witness)

    def legal(self, bound):
        if not self.illegal:
            return {"ok": True}
        return {"ok": False, "planner_receipt": {
            "record": {"outcome": "illegal", "proposal": "+".join(bound["active_schedule"])},
            "bindings": [{"step": 1, "error": "native legality rejected"}],
            "prefix_calls": [{"operation": "legality", "legality": False, "schedule": OP}]}}

    def build(self, bound):
        return {"ok": True, "ref": "build", "measurement_key": self.key}

    def static(self, built):
        self.nstatic += 1
        return {"instructions": 2}

    def m4_event(self, parent, built, intrinsic):
        return {"IDENTITY_STATUS": "KERNEL_CODE_CHANGED", "COMPARABILITY":"COMPARABLE", "YMM_DELTA":1}

    def validate(self, built):
        return {"validation_status":"INVALID" if self.invalid else "VALID", "validation_ref":"fixture-check"}

    def measure(self, built):
        return {"measurement_status":"CONFIRMED" if self.confirmed else "UNCONFIRMED",
                "noise_flagged":False, "measurement_ref":"fixture-timing", "paired_blocks":[[4,1],[100,100],[2,1]]}


def engine(**kwargs):
    return Controller(root(), Config(**kwargs), clock=lambda: 0, baseline_key=contract())


@pytest.mark.parametrize("legacy_schema", [None, "v0.9"])
def test_checkpoint_rejects_incompatible_skeleton_schema(tmp_path, legacy_schema):
    engine().save(tmp_path)
    snapshot = recover(tmp_path)
    assert snapshot.pop("skeleton_key_schema_version") == "v1.0"
    if legacy_schema is not None:
        snapshot["skeleton_key_schema_version"] = legacy_schema
    checkpoint(tmp_path, snapshot)
    with pytest.raises(ValueError, match="incompatible skeleton_key_schema_version"):
        Controller.load(tmp_path)


def test_run_resume_cache_branching_and_reward(tmp_path):
    ctl, hooks = engine(max_expand=1), Hooks()
    a = ctl.step(hooks)
    assert a.status == "CONFIRMED" and a.raw_response["full"] == [OP]
    assert ctl.tree.global_best["reward"] == pytest.approx(math.log(2))
    assert ctl.tree.global_best["active_schedule"] == [OP]
    assert ctl.tree.edges[0].stable_iterators == ["C/i"]
    ctl.save(tmp_path)
    recovered = Controller.load(tmp_path, clock=lambda: 0)
    hooks.schedule += ["C.Parallelize(L0)"]
    second = recovered.step(hooks)
    assert second.cache_source == a.attempt_id and second.parent_id == a.child_id
    assert hooks.nstatic == 1 and "Static SIMD delta" in hooks.context
    assert recovered.ledger == dict(T=2,A=2,S=2,B=2,V=1,E=1,H=0)
    assert len(recovered.tree.nodes["root"].Q_stats) == 1
    assert len(recovered.tree.nodes[a.child_id].Q_stats) == 1
    assert len(recovered.tree.nodes) == 3
    assert recovered.tree.global_best["node_id"] == a.child_id
    assert asdict(second) == asdict(ctl.step(hooks))
    recovered.save(tmp_path)
    (tmp_path/"state.json").write_text("{}")
    with (tmp_path/"history.jsonl").open("ab") as out:
        out.write(b'{"torn"')
    again = Controller.load(tmp_path, clock=lambda: 0)
    assert asdict(again.tree) == asdict(recovered.tree)
    again.save(tmp_path)
    assert len([json.loads(line) for line in (tmp_path/"history.jsonl").read_text().splitlines()]) == 3


@pytest.mark.parametrize("kind,status,children,V,E", [
    ("bind","BIND_FAILED",0,0,0),("build","COMPILE_FAILED",0,0,0),
    ("invalid","VALIDATION_FAILED",0,1,0),("unconfirmed","UNCONFIRMED",1,1,1),
    ("parse","PARSE_FAILED",0,0,0),("noop","NO_OP",0,0,0),
    ("illegal","NATIVE_ILLEGAL",0,0,0),("stop","STOP",0,0,0)])
def test_failure_stop_unconfirmed(kind,status,children,V,E):
    ctl, h = engine(), Hooks()
    if kind in {"bind","build"}:
        setattr(h, kind, lambda *args: {"ok": False})
    elif kind == "parse":
        def fail(raw):
            raise ValueError("fixture malformed")
        h.parse = fail
    elif kind == "noop":
        h.schedule = []
    elif kind == "unconfirmed":
        h.confirmed = False
    else:
        setattr(h, kind, True)
    a = ctl.step(h)
    assert a.status == status and a.response_ref and a.request_ref
    assert (ctl.ledger["V"], ctl.ledger["E"]) == (V,E)
    assert len(ctl.tree.nodes) == 1 + children and len(ctl.tree.edges) == children
    assert ctl.tree.global_best is None and not ctl.memo.lookup(h.key)
    assert not ctl.tree.nodes["root"].Q_stats and ctl.tree.nodes["root"].N_expand == 1
    if kind == "stop":
        assert ctl.ledger["A"] == 0 and ctl.step(h).status == "STOP"


def test_context_scope_lineage_top2_and_overflow():
    ctl, h = engine(source="fixture-source", compiler="cc", target="cpu"), Hooks()
    h.illegal = True
    attempt = ctl.step(h)
    r = ctl.tree.nodes["root"]
    view = distill(ctl.tree,r,4096)
    assert OP in view and attempt.blacklist["scope"] == scope_identity(r)
    for field, value in [("node_id","other"),("workload_key","other"),("preconditions",{"bound":5}),
                         ("iterator_lineage",{"j":"i"}),("computation_scope",{"C":["j"]})]:
        assert OP not in distill(ctl.tree, replace(r, **{field:value}), 4096)
    with pytest.raises(ContextOverflow):
        distill(ctl.tree,r,10,required_input="mandatory")
    for i,(sk,score) in enumerate([("x",1),("x",3),("y",2),("z",0)]):
        n = replace(r, node_id=str(i), skeleton_key=sk, artifact_key=str(i), reward=score)
        ctl.tree.nodes[n.node_id] = n
    assert [n.reward for n in top_two(ctl.tree)] == [3,2]
    n = replace(r,active_schedule=[OP],m4_feedback="event detail",m4_evidence={"YMM_DELTA": 1})
    required = "Required B-prime input"
    view = distill(ctl.tree,n,4096,required_input=required)
    for value in [required,OP,"Global Top-2 skeletons","event detail"]:
        assert value in view
    n.m4_delivered = True
    assert "event detail" in distill(ctl.tree,n,4096)


def test_selector_rewards_and_budgets():
    ctl, h = engine(budget_axis="T", budget_limit=1), Hooks()
    ctl.step(h)
    assert ctl.step(h) is None
    ctl = engine(budget_axis="E",budget_limit=1)
    h.illegal = True
    ctl.step(h)
    h.illegal = False
    ctl.step(h)
    assert ctl.step(h) is None and ctl.ledger["T"] == 2
    ctl = engine(budget_axis="H",budget_limit=1)
    now = [0]
    ctl.clock = lambda: now[0]
    def propose(request):
        now[0] = 2
        return {}, "raw"
    h.propose = propose
    assert ctl.step(h).status == "PARSE_FAILED" and ctl.ledger["H"] == 2
    assert ctl.step(h) is None
    r = ctl.tree.nodes["root"]
    ctl.tree.nodes["alt"] = replace(r,node_id="alt",N_expand=0)
    assert choose(ctl.tree,1,10,42).node_id == "alt"
    r.Q_stats = {"real": 10}
    assert choose(ctl.tree,1,10,42).node_id == "root"
    valid = dict(validation_status="VALID",measurement_status="CONFIRMED",
                 validation_ref="v", measurement_ref="e", noise_flagged=False)
    for bad in ([],[[0,1]],[[1,float("nan")]],[[1]],None):
        assert paired_reward(dict(valid,paired_blocks=bad)) is None


def test_static_hit_only_preserves_full_ve():
    ctl, h = engine(max_expand=1), Hooks()
    ctl.step(h)
    h.schedule.append("C.Parallelize(L0)")
    h.key = replace(h.key,artifact=ArtifactCacheKey("e"*64))
    assert ctl.step(h).cache_source is None
    assert h.nstatic == 1 and ctl.ledger["V"] == ctl.ledger["E"] == 2

def test_confirmed_baseline_fallback_and_actual_native_checks():
    baseline = root()
    baseline.validation_status = "VALID"
    baseline.measurement_status = "CONFIRMED"
    baseline.measurement_ref = "baseline-time"
    baseline.validation_ref = "baseline-validation"
    base_key = replace(contract(), artifact=ArtifactCacheKey("e"*64))
    baseline.artifact_key = base_key.artifact.digest
    baseline.measurement_key = base_key.digest
    baseline.noise_flagged = False
    baseline.paired_blocks = [[10,10]]*3
    ctl = Controller(baseline,clock=lambda:0,baseline_key=base_key)
    assert ctl.tree.global_best["node_id"] == "root"
    h = Hooks()
    bind = h.bind
    h.bind = lambda *args: dict(bind(*args), native_checks=2)
    h.legal = lambda bound: {"ok":True,"native_checks":3}
    h.measure = lambda built: dict(measurement_status="CONFIRMED",measurement_ref="slow",
                                   noise_flagged=False, paired_blocks=[[1,2]]*3)
    child = ctl.tree.nodes[ctl.step(h).child_id]
    assert child.reward < 0 and ctl.tree.global_best["node_id"] == "root"
    assert child.canonical_skeleton[0][-1] == ["Unroll:slot0"]
    assert child.m4_evidence["YMM_DELTA"] == 1 and ctl.ledger["S"] == 5


def test_distinct_top_two_and_m4_survive_compaction():
    ctl = engine()
    r = ctl.tree.nodes["root"]
    for i in range(2):
        n = replace(r,node_id=str(i),skeleton_key=f"sk-{i}",artifact_key=str(i),active_schedule=["x"*400],reward=i)
        ctl.tree.nodes[n.node_id] = n
    r.m4_feedback = "Current event"
    view = distill(ctl.tree,r,350)
    assert len(view.encode()) <= 350 and "Current event" in view
    assert all(f"sk-{i}" in view for i in range(2))
    with pytest.raises(ContextOverflow):
        distill(ctl.tree,r,50)

def test_static_diagnostics_do_not_gate_independent_checks():
    ctl, hooks = engine(), Hooks()
    def fail(_):
        raise OSError("missing optional disassembly")
    hooks.static = fail
    a = ctl.step(hooks)
    assert a.status == "CONFIRMED" and a.stages["STATIC_DIAGNOSTIC"]["stage"] == "STATIC"
    assert a.ledger_delta == ctl.ledger and a.ledger_after["E"] == a.ledger_after["V"] == 1


def test_failed_timing_has_no_child():
    ctl, hooks = engine(), Hooks()
    hooks.measure = lambda built: {"measurement_status":"FAILED","measurement_ref":"timeout"}
    a = ctl.step(hooks)
    assert a.status == "MEASUREMENT_FAILED" and not a.child_id and not ctl.tree.edges
    assert a.ledger_delta["E"] == 1 and ctl.tree.global_best is None

@pytest.mark.parametrize("with_artifact",[False,True])
def test_incomplete_identity_runs_every_unique_ve_and_suppresses_q(with_artifact):
    ctl, h = engine(max_expand=1), Hooks()
    def build(bound):
        result = {"ok":True,"ref":"compiled"}
        if with_artifact:
            result["kernel_symbol"] = h.key.kernel.symbol
            result["artifact_key"] = h.key.artifact
        return result
    h.build = build
    for i in range(2):
        a = ctl.step(h)
        assert a.stages["REWARD"] == "MISSING_MEASUREMENT_KEY" and a.cache_source is None
        assert a.status == "MISSING_MEASUREMENT_KEY" and not a.stages.get("ERROR")
        n = ctl.tree.nodes[a.child_id]
        assert n.artifact_key == (h.key.artifact.digest if with_artifact else None)
        assert n.measurement_key is None and not ctl.tree.nodes[a.parent_id].Q_stats
        h.schedule.append("C.Parallelize(L0)")
    assert h.nstatic == (1 if with_artifact else 2) and ctl.ledger["V"] == ctl.ledger["E"] == 2


@pytest.mark.parametrize("directory,method,expected", [
    ("p021","bind","Visible levels"),("p026","legal","FIRST_OBSERVED_ILLEGAL_PREFIX")])
def test_archived_frontend_failure(directory,method,expected):
    from pathlib import Path
    archive = Path(__file__).resolve().parents[1]/"pilot-c9i-multiseed/runs/B/fdtd-2d-MEDIUM-s23"
    row = json.loads((archive/directory/"planner.json").read_text())
    h = Hooks()
    h.schedule = row["record"]["proposal"].split("+")
    # Synthetic parent differs by one edit. Only the frozen receipt itself is archival.
    r = root()
    r.active_schedule = h.schedule[:-1]
    ctl = Controller(r,clock=lambda:0)
    setattr(h,method,lambda *args: {"ok":False, "planner_receipt":row,"native_checks":0})
    a = ctl.step(h)
    parent = ctl.tree.nodes["root"]
    assert a.child_id is None and len(ctl.tree.nodes) == 1
    assert expected in parent.m4_feedback
    assert a.stages["M4_FRONTEND"]["attempt_id"] == a.attempt_id
    assert parent.m4_feedback in distill(ctl.tree,parent,4096)
    assert ctl.ledger["S"] == ctl.ledger["B"] == ctl.ledger["V"] == ctl.ledger["E"] == 0
    row["record"]["proposal"] = "wrong"
    before = deepcopy(parent.m4_evidence)
    bad = ctl.step(h)
    assert "STATIC_DIAGNOSTIC" in bad.stages and parent.m4_evidence == before


def test_mismatched_codegen_still_runs_ve():
    h, ctl = Hooks(),engine()
    h.m4_event = lambda *args: {"parent_id":"another","IDENTITY_STATUS":"KERNEL_CODE_CHANGED"}
    a = ctl.step(h)
    assert a.status == "CONFIRMED" and "STATIC_DIAGNOSTIC" in a.stages
    assert not ctl.tree.nodes[a.child_id].m4_evidence

@pytest.mark.parametrize("corruption",["missing","digest","target","opaque","skew"])
def test_reject_bad_witness_before_native_or_compilation(tmp_path,corruption):
    h, ctl = Hooks(),engine()
    bind = h.bind
    if corruption == "skew":
        h.schedule = ["C.Skew(L0,L1)"]
        h.skew = []
    def bad(*args):
        row = bind(*args)
        if corruption == "missing":
            del row["skeleton_witness"]
        elif corruption == "digest":
            row["skeleton_key"] = "invented"
        elif corruption == "target":
            row["skeleton_witness"]["actions"][0]["computations"] = ["wrong"]
        elif corruption == "opaque":
            row["foreign"] = object()
        return row
    h.bind = bad
    a = ctl.step(h)
    assert a.status == "BIND_FAILED" and ctl.ledger["S"] == ctl.ledger["B"] == ctl.ledger["V"] == 0
    assert len(ctl.tree.nodes) == 1
    ctl.save(tmp_path)


def test_derived_skeleton_uses_native_skew_and_parameter_slots():
    def sk(text,factors):
        h,ctl = Hooks(),engine()
        h.skew, h.schedule = factors,[text]
        a = ctl.step(h)
        assert a.status == "CONFIRMED"
        return ctl.tree.nodes[a.child_id].skeleton_key
    assert sk("C.Skew(L0,L1)",[1,2]) != sk("C.Skew(L0,L1)",[2,1])
    assert sk("C.Unroll(L0,4)",[]) == sk("C.Unroll(L0,8)",[])



def test_same_elf_and_exact_state_keep_one_frontier_node():
    ctl, h = engine(exploration=0), Hooks()
    first = ctl.step(h)
    alias = ctl.step(h)
    assert alias.status == "DUPLICATE_ARTIFACT" and alias.child_id is None
    assert alias.stages["COMPILE"]["representative_node"] == first.child_id
    assert len(ctl.tree.nodes) == 2 and len(ctl.tree.edges) == 1
    assert ctl.tree.nodes[alias.parent_id].duplicate_hits == 1
    assert alias.cache_source == first.attempt_id and alias.ledger_delta["E"] == 0


def test_top_two_skips_runner_up_with_the_same_elf():
    ctl = engine()
    r = ctl.tree.nodes["root"]
    for i, (sk, elf) in enumerate([("p", "a"), ("pp", "a"), ("p", "b"), ("tile", "c")]):
        key = ArtifactCacheKey(elf * 64)
        ctl.tree.nodes[str(i)] = replace(r, node_id=str(i), skeleton_key=sk,
                                         artifact_key=key.digest, reward=4-i)
    assert [n.node_id for n in top_two(ctl.tree)] == ["0", "3"]


def test_ancestor_path_exposes_only_public_levels():
    ctl = engine()
    r = ctl.tree.nodes["root"]
    r.iterator_lineage = {"source": ["i_f","i","j_f_0"]}
    r.computation_scope = {"comp01":["source"]}
    r.action_history = [{"stable_iterators":["source/i_f"], "transform":"Parallelize"}]
    path = distill(ctl.tree,r,4096).split("Ancestor path\n")[1].split("Global Top-2")[0]
    assert all(s in path for s in ["comp01","L0","L1","L2"])
    assert all(s not in path for s in ["i_f", '"i"', "j_f_0", "source"])


def test_alias_states_share_receipt_and_can_both_expand(monkeypatch):
    ctl, h = engine(), Hooks()
    parent_id = "root"
    monkeypatch.setattr("m3_search.controller.choose", lambda tree, *a, **kw: tree.nodes[parent_id])
    bind = h.bind
    def scoped(parent, schedule):
        bound = bind(parent, schedule)
        owner = schedule[0].split(".")[0]
        bound.update(iterator_lineage={owner: [owner + "/i"]}, computation_scope={owner:[owner]})
        return bound
    h.bind = scoped
    a = ctl.step(h)
    h.schedule = ["D.Parallelize(L0)"]
    b = ctl.step(h)
    assert b.child_id and b.cache_source == a.attempt_id
    left, right = [ctl.tree.nodes[x.child_id] for x in (a,b)]
    assert left.artifact_key == right.artifact_key
    assert left.skeleton_key != right.skeleton_key and left.iterator_lineage != right.iterator_lineage
    assert left.computation_scope != right.computation_scope and right.duplicate_artifact
    assert ctl.tree.artifact_hits[left.artifact_key] == 2
    assert b.ledger_delta["V"] == b.ledger_delta["E"] == 0
    # With equal Q, visits and caps, the novel ELF wins; the alias stays selectable.
    ctl.tree.nodes["root"].status = "TERMINAL"
    assert choose(ctl.tree, 1, 10, 11) is left
    left.status = "TERMINAL"
    assert choose(ctl.tree, 1, 10, 11) is right
    left.status = "EXPANDABLE"
    for parent, elf in [(left,"b"),(right,"c")]:
        parent_id = parent.node_id
        h.key = replace(h.key, artifact=ArtifactCacheKey(elf*64))
        h.schedule = parent.active_schedule + ["D.Reverse(L0)"]
        assert ctl.step(h).child_id in parent.children


@pytest.mark.parametrize("supply_key", [False, True])
def test_seed_confirmed_root_and_preserve_exact_contract(supply_key):
    h, r = Hooks(), root()
    for k,v in {**h.validate({}), **h.measure({})}.items():
        setattr(r,k,v)
    r.artifact_key, r.measurement_key = h.key.artifact.digest, h.key.digest
    ctl = Controller(r, baseline_key=h.key if supply_key else None)
    if supply_key:
        assert ctl.memo.lookup(h.key).source == r.node_id
    a = ctl.step(h)
    assert a.child_id and a.cache_source == r.node_id and a.ledger_delta["V"] == a.ledger_delta["E"] == 0


def test_duplicate_feedback_is_factual_and_levels_distinguish_unknown():
    from m3_search.distiller import public_levels
    ctl, h = engine(exploration=0), Hooks()
    first = ctl.step(h)
    h.schedule = ["D.Parallelize(L0)"]
    ctl.step(h)
    r = ctl.tree.nodes["root"]
    text = distill(ctl.tree,r,4096)
    fact = next(x for x in text.splitlines() if x.startswith("DUPLICATE_ARTIFACT:"))
    assert fact == f"DUPLICATE_ARTIFACT: Current candidate produced the same binary as node {first.child_id}. No new machine code was generated."
    r.computation_scope = {"comp00":["missing"], "comp01":["scalar"]}
    r.iterator_lineage = {"scalar":[]}
    assert json.loads(public_levels(r))["levels"] == {"comp00":"UNKNOWN", "comp01":[]}


def test_same_state_upgrade_retains_reward_on_resume(tmp_path, monkeypatch):
    ctl, h = engine(), Hooks()
    monkeypatch.setattr("m3_search.controller.choose", lambda tree, *a, **kw: tree.nodes["root"])
    h.confirmed = False
    first = ctl.step(h)
    h.confirmed = True
    upgrade = ctl.step(h)
    assert upgrade.child_id is None and upgrade.ledger_delta["E"] == 1
    n = ctl.tree.nodes[first.child_id]
    assert n.measurement_status == "CONFIRMED" and n.reward == pytest.approx(math.log(2))
    assert ctl.tree.global_best["node_id"] == n.node_id
    ctl.save(tmp_path)
    assert asdict(Controller.load(tmp_path).tree) == asdict(ctl.tree)


def test_same_state_via_two_parents_preserves_edges_and_reward_paths(monkeypatch, tmp_path):
    ctl, h = engine(), Hooks()
    parent = "root"
    monkeypatch.setattr("m3_search.controller.choose", lambda tree, *args, **kw: tree.nodes[parent])

    def step(action, elf):
        h.schedule = [action]
        h.key = replace(h.key, artifact=ArtifactCacheKey(elf * 64))
        return ctl.step(h)

    a = step("C.Reverse(L0)", "a").child_id
    b = step("C.Parallelize(L0)", "b").child_id
    parent = a
    left = step(OP, "c")
    key = h.key.digest
    assert key in ctl.tree.nodes[a].Q_stats and key not in ctl.tree.nodes[b].Q_stats
    parent = b
    right = step(OP, "c")
    assert right.child_id and right.child_id != left.child_id
    assert right.cache_source == left.attempt_id
    assert right.ledger_delta["V"] == right.ledger_delta["E"] == 0
    assert {(a,left.child_id),(b,right.child_id)} <= {(e.parent_id,e.child_id) for e in ctl.tree.edges}
    assert all(key in ctl.tree.nodes[n].Q_stats for n in ("root",a,b))
    assert not step(OP, "c").child_id
    ctl.save(tmp_path)
    assert asdict(Controller.load(tmp_path).tree) == asdict(ctl.tree)


def test_duplicate_fact_stays_at_parent_and_exact_scope(monkeypatch):
    ctl, h = engine(), Hooks()
    parent = "root"
    monkeypatch.setattr("m3_search.controller.choose", lambda tree, *args, **kw: tree.nodes[parent])
    a = ctl.step(h).child_id
    h.schedule = ["C.Reverse(L0)"]
    b = ctl.step(h).child_id
    parent = a
    h.schedule = ["C.Parallelize(L0)"]
    attempt = ctl.step(h)
    fact = "DUPLICATE_ARTIFACT:"
    assert fact in distill(ctl.tree,ctl.tree.nodes[a],4096)
    parent = b
    ctl.step(h)
    assert fact not in h.context
    del attempt.stages["PARENT_SCOPE"]
    assert fact not in distill(ctl.tree,ctl.tree.nodes[a],4096)


def test_run_contract_rejects_same_state_other_threads_before_reuse(tmp_path, monkeypatch):
    h, baseline = Hooks(), root()
    h.key = replace(h.key, threads=4, cpu_affinity=(4,6,8,10))
    base_key = replace(h.key, artifact=ArtifactCacheKey("e"*64))
    baseline.measurement_key, baseline.artifact_key = base_key.digest, base_key.artifact.digest
    ctl = Controller(baseline, baseline_key=base_key)
    monkeypatch.setattr("m3_search.controller.choose", lambda tree, *a, **kw: tree.nodes["root"])
    first = ctl.step(h)
    assert first.status == "CONFIRMED"
    ctl.save(tmp_path)
    ctl = Controller.load(tmp_path)
    node = ctl.tree.nodes[first.child_id]
    original = (asdict(node), deepcopy(ctl.tree.global_best), dict(ctl.tree.nodes["root"].Q_stats))
    h.key = replace(h.key, threads=1, cpu_affinity=(4,))
    # Even a qualified exact entry for the foreign contract must never be consumed.
    ctl.memo.remember(h.key, "foreign", {**h.validate({}), **h.measure({})})
    rejected = ctl.step(h)
    assert rejected.status == "EXECUTION_CONTRACT_MISMATCH"
    assert rejected.cache_source is None and not rejected.child_id
    assert rejected.ledger_delta["V"] == rejected.ledger_delta["E"] == 0
    assert original == (asdict(node), ctl.tree.global_best, ctl.tree.nodes["root"].Q_stats)
    assert base_key.execution_contract_fingerprint == node.execution_contract_fingerprint
    assert h.key.execution_contract_fingerprint != node.execution_contract_fingerprint


@pytest.mark.parametrize("field", ["artifact_key", "measurement_key"])
def test_partial_root_declares_contract_without_seeding(field):
    h, baseline = Hooks(), root()
    digest = h.key.artifact.digest if field == "artifact_key" else h.key.digest
    setattr(baseline, field, digest)
    ctl = Controller(baseline, baseline_key=h.key)
    stored = ctl.tree.nodes[baseline.node_id]
    assert stored.execution_contract_fingerprint == h.key.execution_contract_fingerprint
    assert (stored.artifact_key, stored.measurement_key) == (baseline.artifact_key, baseline.measurement_key)
    assert ctl.memo.lookup(h.key) is None and stored.reward is None
    attempt = ctl.step(h)
    assert attempt.cache_source is None and attempt.ledger_delta["V"] == attempt.ledger_delta["E"] == 1
    setattr(baseline, field, "f" * 64)
    with pytest.raises(ValueError, match="baseline"):
        Controller(baseline, baseline_key=h.key)


@pytest.mark.parametrize("change,value", [("symbol","other"), ("scope_sha256","e"*64),
                                         ("architecture","EM_RISCV"), ("abi","different-abi")])
def test_same_elf_other_kernel_cannot_replace_measurement(change, value, monkeypatch):
    ctl, h = engine(), Hooks()
    monkeypatch.setattr("m3_search.controller.choose", lambda tree, *a, **kw: tree.nodes["root"])
    first = ctl.step(h)
    node = ctl.tree.nodes[first.child_id]
    before = (asdict(node), deepcopy(ctl.tree.global_best), dict(ctl.tree.nodes["root"].Q_stats))
    h.key = replace(h.key, kernel=replace(h.key.kernel, **{change:value}))
    foreign = {**h.validate({}), **h.measure({}), "paired_blocks":[[100,1]]*3}
    ctl.memo.remember(h.key, "foreign", foreign)
    cross_arch = change in {"architecture","abi"}
    rejected = ctl.step(h)
    assert rejected.status == ("EXECUTION_CONTRACT_MISMATCH" if cross_arch else "MEASUREMENT_KEY_MISMATCH")
    assert (h.key.execution_contract_fingerprint != node.execution_contract_fingerprint) == cross_arch
    assert not rejected.cache_source and not rejected.child_id
    assert rejected.ledger_delta["V"] == rejected.ledger_delta["E"] == 0
    assert before == (asdict(node), ctl.tree.global_best, ctl.tree.nodes["root"].Q_stats)
    rejected.stages["RESULT"] = foreign
    with pytest.raises(ValueError, match="mismatch"):
        ctl._upgrade_measurement(node, rejected)
    assert before == (asdict(node), ctl.tree.global_best, ctl.tree.nodes["root"].Q_stats)
