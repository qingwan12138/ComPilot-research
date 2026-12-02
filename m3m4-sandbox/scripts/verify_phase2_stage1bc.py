"""Replay structural menus against independently recorded, sealed VG prefix evidence."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
from statistics import median
import sys

SANDBOX = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SANDBOX))
from phase2_g.state import State
from phase2_g.transition import Engine, Rejection, native_submission, resolve_delta
from phase2_stage1a.evidence import ARCHIVE_SHA256, extracted_runs

ARCHIVE = SANDBOX / "phase1-45-20261202/phase1-45runs-evidence.tar"
AUDIT = SANDBOX / "phase1-45-20261202/reports/phase2-stage0-rootcause-audit.json"
OUTPUT = SANDBOX / "reports/phase2-route2-replay.json"
CASES = (
    ("gemm-MEDIUM-s53-A", "p027", "confirmed_winner"),
    ("3mm-MEDIUM-s11-D", "p015", "confirmed_winner"),
    ("3mm-MEDIUM-s11-D", "p009", "Fuse"),
    ("3mm-MEDIUM-s37-D", "p012", "Reverse"),
    ("fdtd-2d-MEDIUM-s23-E", "p021", "Unroll"),
    ("fdtd-2d-MEDIUM-s11-D", "p022", "FDTD_Fuse_Interchange"),
)


def read(path):
    return json.loads(path.read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def trace(folder):
    if (folder / "planner.json").is_file():
        path = folder / "planner.json"
        data = read(path)
        return path.name, data["bindings"], data["prefix_calls"]
    if (folder / "vg.json").is_file():
        path = folder / "vg.json"
        data = read(path)
    else:
        path = folder / "attempt.json"
        data = read(path)["stages"]["BIND"]
    return path.name, data["steps"], data["calls"]


def components(dsl):
    comp, op, body = re.fullmatch(r"(comp\d+)\.(\w+)\(([^()]*)\)", dsl).groups()
    operands = body.split(",")
    refs = tuple(v for v in operands if v.startswith(("L", "@")))
    other = next((v for v in operands if v.startswith("comp")), None)
    factors = tuple(int(v) for v in operands if v.lstrip("-").isdigit())
    return comp, op, refs, other, factors


def archived_wire_delta(view, step):
    comp, op, refs, other, factors = components(step["action"])
    public = {(row["receiver"], row["computation"], row["level"]): row["id"]
              for group in view["SCOPE_GROUPS"] for row in group["roles"]}
    args = [other] if other else []
    for node in step["bindings"][:len(refs)]:
        args.append(public[(comp, node["comp"], node["level"])])
    args.extend(map(str, factors))
    return f"{comp}.{op}({','.join(args)})"


def archived_delta(state, step):
    view = state.prompt_contract(state.version)
    wire = dict(base_state_id=view["state_id"], state_version=view["state_version"],
                deltas=[archived_wire_delta(view, step)])
    # Preserve the compiler-side replay log while testing the actual model-facing spelling.
    return native_submission(state, state.version, wire)["deltas"][0]


def issue(run, steps, calls, i):
    before = steps[i]["before"]
    previous = steps[:i]
    if previous:
        require(previous[-1]["after"] == before, "discontinuous prefix tree")
    index = previous[-1]["native_call_indices"][-1] if previous else 0
    call = calls[index]
    require(call["legality"] is True and call["isl_ast"] and
            call["schedule"] == (previous[-1]["canonical_prefix"] if previous else ""),
            "missing native prefix receipt")
    return State.issued(run, i, before, call, prefix=tuple(s["action"] for s in previous))


def prove_transition(step, calls):
    index = step["native_call_indices"][-1]
    native = calls[index]
    require(native["operation"] == "legality" and native["legality"] is True
            and native["schedule"] == step["canonical_prefix"] and native["isl_ast"],
            "wrong native legality receipt")
    for key in ("isl_c_ast", "witness_ast", "native_maps", "source_computations", "coordinate_proofs"):
        require(step.get(key), f"missing native field {key}")
    names = {name for group in step["after"].values() for name in group}
    require(names == set(step["native_maps"]) == set(step["coordinate_proofs"]), "missing native map")
    require(all(entry["verified"] for entry in step["coordinate_proofs"].values()), "unverified coordinate")
    return index


def describe(tree):
    leaf_fields, axes, roles, scopes = set(), set(), set(), set()
    for group in tree.values():
        for leaf in group.values():
            leaf_fields.update(leaf)
            for level in leaf["levels"]:
                axes.update(level)
                roles.add(level["role"])
                scopes.add(tuple(sorted(level["members"])))
    return dict(leaf_fields=sorted(leaf_fields), loop_fields=sorted(axes),
                roles=sorted(roles, key=str), ownership_scopes=[list(s) for s in sorted(scopes)])


def sequence(runs, run, pick, purpose):
    folder = runs / run / pick
    filename, steps, calls = trace(folder)
    state = State.issued(run, 0, steps[0]["before"], dict(status="CERTIFIED", steps=[], calls=calls[:1], canonical=""))
    def recorded_prefix(current, dsl):
        i = len(current.prefix)
        step = steps[i]
        require(current.tree == step["before"] and dsl == step["action"], "archive has no matching transition")
        index = prove_transition(step, calls)
        return dict(status="CERTIFIED", steps=steps[:i+1], calls=calls[:index+1], canonical=step["canonical_prefix"])

    engine = Engine(recorded_prefix)
    out = []
    for i, step in enumerate(steps):
        comp, op, refs, other, factors = components(step["action"])
        delta = archived_delta(state, step)
        action, resolved_factors = resolve_delta(state, delta)
        rendered = action.render(resolved_factors)
        _, _, rendered_refs, _, _ = components(rendered)
        require(tuple(int(r[1:]) for r in rendered_refs) == tuple(b["level"] for b in step["bindings"][:len(refs)]),
                "rendered levels disagree with archived operand bindings")
        require(set(action.affected) == set(step["affected_computations"]) and
                list(action.roles) == [b["role"] for b in step["bindings"]], "scope or role mismatch")
        index = prove_transition(step, calls)
        submission = {"base_state_id": state.state_id, "state_version": state.version, "deltas": [delta]}
        result = engine.apply(state, submission)
        require(result.status == "CERTIFIED", f"{run}/{pick}/{i+1}: {result.receipt}")
        child = result.state
        require(child.tree == step["after"] and child.base_state_id == state.state_id, "wrong child state")
        out.append(dict(step=i+1, action=step["action"], role_delta=delta, rendered=rendered, flags=list(action.flags),
                        recall="UNKNOWN_CERTIFIED" if "UNKNOWN" in action.flags else "DIRECT",
                        roles=list(action.roles), affected=list(action.affected),
                        native_call_index=index, transition_status=result.status, before=describe(state.tree), after=describe(child.tree)))
        state = child
    return dict(source=f"{run}/{pick}/{filename}", purpose=purpose, steps=out)


def ownership_conflict(runs, row):
    run, pick = row["run"], row["p"]
    filename, steps, calls = trace(runs / run / pick)
    i = row["index"] - 1
    step = steps[i]
    state = issue(run, steps, calls, i)
    comp, op, refs, other, _ = components(step["action"])
    nodes = step["bindings"]
    leaf_levels = {name: leaf["levels"] for group in state.tree.values() for name, leaf in group.items()}
    scope = sorted(min(nodes, key=lambda b: b["level"])["members"])
    differences = []
    for name in scope:
        for node in nodes:
            level = node["level"]
            if level < len(leaf_levels[name]) and leaf_levels[name][level]["node_id"] != node["node_id"]:
                differences.append([name, level, node["node_id"], leaf_levels[name][level]["node_id"]])
    require(differences, "missing independent ownership counterexample")
    delta = archived_delta(state, step)
    try:
        action, _ = resolve_delta(state, delta)
        outcome, flags = "ACCEPTED_FOR_NATIVE", list(action.flags)
    except Rejection as error:
        outcome, flags = error.status, []
    return dict(source=f"{run}/{pick}/{filename}", step=i+1, action=step["action"],
                role_delta=delta, scope=scope, differences=differences, outcome=outcome, flags=flags)


def confirmed_winner(folder, pick):
    result = read(folder / "confirmation/result.json")
    top = read(folder / "top3.json")["winners"]
    winner = next(w for w in top if w["object"] == result["selected_sha"])
    require(winner["folder"] == pick == result["selected_folder"] and
            winner["canonical"] == result["selected_schedule"], "wrong selected object")
    for key, sha in (("selected_verify", "selected_sha"), ("base_verify", "base_sha")):
        require(result[key]["status"] == "VALID" and result[key]["library_sha256"] == result[sha],
                "incorrect confirmation verification")
    blocks = defaultdict(dict)
    for line in (folder / "confirmation/times.jsonl").read_bytes().splitlines():
        row = json.loads(line)
        if row["phase"] == "measured":
            arm = row["arm"]
            require(row["sha256"] == result[{"candidate": "selected_sha", "baseline": "base_sha"}[arm]]
                    and arm not in blocks[row["block"]], "unpaired/incorrect raw timing")
            blocks[row["block"]][arm] = row["ms"]
    speedup = median(b["baseline"]/b["candidate"] for b in blocks.values())
    require(len(blocks) == result["blocks"] and speedup == result["paired_speedup"],
            "raw paired median differs from published winner")
    return dict(folder=pick, selected_sha=winner["object"], confirmed_blocks=len(blocks),
                paired_speedup=speedup, exploratory_paired_speedup=winner["paired_speedup"],
                confirmation_source=f"{folder.name}/confirmation/result.json",
                raw_times_source=f"{folder.name}/confirmation/times.jsonl")


def replay(runs, audit):
    selected = [r for r in audit["binding"]["rows"] if r["cause"] in {"scope_shared", "scope_ownership"}]
    conflicts = [ownership_conflict(runs, r) for r in selected]
    sequences = [sequence(runs, *case) for case in CASES]
    return dict(archive_sha256=ARCHIVE_SHA256, audit_sha256=hashlib.sha256(AUDIT.read_bytes()).hexdigest(),
                ownership_conflicts=conflicts, ownership_outcomes=dict(Counter(r["outcome"] for r in conflicts)),
                sequences=sequences, recall=dict(Counter(s["recall"] for c in sequences for s in c["steps"])),
                winners={r: confirmed_winner(runs / r, p) for r,p,t in CASES if t == "confirmed_winner"},
                scope="124 Stage 0 gemm ownership failures and six selected successful trajectories. Each failed action has a pre-action snapshot only; subsequent actions were never reached.",
                new_model_requests=0, new_native_calls=0, new_timing_blocks=0)


def verify(archive):
    audit = read(AUDIT)
    wanted = {r["run"] for r in audit["binding"]["rows"] if r["cause"] in {"scope_shared", "scope_ownership"}}
    wanted.update(r for r, _, _ in CASES)
    with extracted_runs(archive, wanted=wanted) as (runs, _):
        return replay(runs, audit)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    args.output.write_text(json.dumps(verify(args.archive), indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n")
