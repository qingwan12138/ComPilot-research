"""Read-only Stage 2A audit. Standard library only; never imports experiment code.

Reads sealed logs and git objects, recomputes accounting/selection arithmetic, and
writes ONLY reports/stage2a-postmortem.{json,md}. No network, native execution,
compiler, numerical validation, timing, or model calls. --check compares outputs
in memory without writing. Existing reports require explicit --replace.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import fmean, geometric_mean, median
import subprocess
import tarfile

COMMIT = "eed7d676a7389a9d9dce68df4ed4f1096a864c33"
REPORT_COMMIT = "11965b02fa2fc9d782015a60e5550b1ae839bc9b"
ARCHIVE_SHA = "cd850fa1f363dc0d8a182f53bac85a01059526a8dcd9f06444fe9a5950a03ef3"
MANIFEST_SHA = "8fe1b7c7d28e60fbf7114f85fd3b4e11c78a71c56dc35a5168da7e5f01c93572"
SIG = {"Parallelize": (1, 0), "Reverse": (1, 0), "Interchange": (2, 0),
       "Skew": (2, 0), "Tile2D": (2, 2), "Tile3D": (3, 3), "Unroll": (1, 1), "Fuse": (1, 0)}
INVALID_CLASSES = ["role_expression", "unsupported_primitive", "dsl_syntax",
                   "computation_or_fuse", "arity", "numeric_parameter", "other"]
CONTROL = {"STOP", "REVERT_INCUMBENT", "RESET_ROOT"}


def canonical(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def git(repo, *args, binary=False):
    # Every call site uses read-only git commands. Disable optional index writes.
    r = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return r.stdout if binary else r.stdout.decode("utf8").strip()


def verify_archive(root, archive):
    inv = read(root / "archive-inventory.json")
    assert inv["experiment_commit"] == COMMIT and inv["file_count"] == 2786
    result = {}
    for name, entry in inv["files"].items():
        p = root / name
        assert p.resolve().is_relative_to(root.resolve())
        assert p.stat().st_size == entry["bytes"] and sha(p) == entry["sha256"], name
        result[name] = entry["sha256"]
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    assert actual == set(result) | {"archive-inventory.json"}, actual - set(result)
    assert sha(archive) == ARCHIVE_SHA
    assert sha(root / "stage2a_manifest.frozen.json") == MANIFEST_SHA
    return dict(files=len(result), bytes=inv["total_uncompressed_bytes"],
                inventory_sha256=sha(root / "archive-inventory.json"), archive_sha256=sha(archive),
                files_digest=digest(result))


def tracked_hashes(repo):
    names = git(repo, "ls-files", "-z", binary=True).decode("utf8").split("\0")
    return {name: sha(repo / name) for name in names if name and (repo / name).is_file()}


def source_verify(repo, root):
    result = {}
    with tarfile.open(root / "accepted-source.tar") as t:
        for member in t:
            if not member.isfile():
                continue
            b = t.extractfile(member).read()
            assert b == git(repo, "show", COMMIT + ":" + member.name, binary=True), member.name
            # Git working tree may have CRLF checkout conversion; compare Git blobs
            # exactly, then separately require clean tracked files before/after.
            assert git(repo, "show", "HEAD:" + member.name, binary=True) == b, member.name
            result[member.name] = hashlib.sha256(b).hexdigest()
    return result


def reason(h):
    return h.get("feedback") or (h.get("transition") or {}).get("reason") or h.get("error") or ""


def raw_reply(h):
    rr = h["transport_receipts"][-1].get("raw_response") or {}
    return rr.get("choices", [{}])[0].get("message", {}).get("content", "")


def roles(h):
    return [r for g in h["request"].get("SCOPE_GROUPS", []) for r in g["roles"]]


def invalid_class(h):
    why = reason(h)
    if why == "expected a compiler-issued @role":
        return "role_expression"
    if why == "incorrect number of roles or factors":
        return "arity"
    if why == "invalid computation or Fuse counterpart":
        return "computation_or_fuse"
    if why == "expected receiver.Op(@role,...[,integer factors])":
        # Locate the syntactically failing action, not any unrelated valid action
        # earlier in a batch. The archived receipt determines the first error.
        for d in h["response"]["deltas"]:
            m = re.fullmatch(r"(comp[0-9]+)\.([A-Za-z0-9]+)\(([^()]*)\)", d)
            if not m:
                return "dsl_syntax"
            if m[2] not in SIG:
                return "unsupported_primitive"
        raise AssertionError("unmatched grammar rejection")
    if "factor" in why or "integer" in why:
        return "numeric_parameter"
    return "other"


def mechanical_assessment(h):
    """Conservative lexical-only check, NOT a repaired submission or G acceptance.

    L<n> is mapped to the unique *displayed* role.level for the same receiver.
    A bare role name must exactly match that receiver's role. No invented axes,
    sizes, primitives, or intent. Preserve whole-batch structural uncertainty.
    """
    changes = []
    index = {r["id"]: r for r in roles(h)}
    for d in h["response"]["deltas"]:
        m = re.fullmatch(r"(comp[0-9]+)\.([A-Za-z0-9]+)\(([^()]*)\)", d)
        if not m or m[2] not in SIG:
            return dict(kind="needs_intent_or_more_than_role_mapping", changes=changes)
        comp, op, body = m.groups()
        args = [x.strip() for x in body.split(",")]
        if op == "Fuse":
            args.pop(0)
        axes, ints = SIG[op]
        if len(args) != axes + ints or any(not re.fullmatch(r"[1-9][0-9]{0,9}", x) for x in args[axes:]):
            return dict(kind="needs_intent_or_more_than_role_mapping", changes=changes)
        for token in args[:axes]:
            if token in index and index[token]["receiver"] == comp:
                continue
            if token.startswith("@"):
                return dict(kind="needs_intent_or_more_than_role_mapping", changes=changes)
            match = re.fullmatch(r"L([0-9]+)", token)
            matches = [r for r in index.values() if r["receiver"] == comp and
                       (r["level"] == int(match[1]) if match else r["role"] == token)]
            if len(matches) != 1:
                return dict(kind="needs_intent_or_more_than_role_mapping", changes=changes)
            changes.append(dict(action=d, token=token, unique_issued_role=matches[0]["id"]))
    return dict(kind="unique_role_spelling_only" if changes else "no_role_only_repair", changes=changes)


def unified(h):
    """First observed error, mutually exclusive across ALL 715 billed rounds."""
    s, why = h["status"], reason(h)
    if s in CONTROL:
        return "control"
    if h.get("measurement_status") == "UNCONFIRMED" or s in {"UNCONFIRMED", "NOISY_RETRY_EXHAUSTED"}:
        return "measurement_unconfirmed"
    if s == "CONFIRMED":
        return "confirmed"
    if s in {"PARSE_FAILED", "TRUNCATED", "CONTROL_REJECTED", "CONTROL_SCHEMA_REJECTED"}:
        return "protocol_expression"
    if s == "INVALID_SUBMISSION":
        return "protocol_expression"
    if s == "LEXICALLY_REJECTED":
        return "structure_precondition" if why == "parallel_level_out_of_range" else "protocol_expression"
    if s == "STALE_ROLE":
        return "scope_binding" if "belongs to receiver" in why else "protocol_expression"
    if s in {"SCOPE_CONFLICT", "rebind_required"}:
        return "structure_precondition" if "adjacent loop levels" in why else "scope_binding"
    if s == "BATCH_NOT_INDEPENDENT":
        return "scope_binding" if "overlap" in why else "delta_batch_contract"
    if s == "STRUCTURE_CONFLICT":
        return "scope_binding" if "visible loop differs" in why else "structure_precondition"
    if s in {"CERTIFICATION_REJECTED", "illegal"}:
        return "scope_binding" if "rebind_required" in why else "native_illegal"
    if s == "INVALID_COMPILER_RECEIPT":
        return "native_witness_failure"
    raise AssertionError((s, why))


def compact_snapshot(s):
    fields = ("node_id", "parent_id", "skeleton_key", "N_expand", "status", "Q_stats", "reward",
              "measurement_key", "artifact_key", "duplicate_artifact", "duplicate_hits", "consecutive_no_gain")
    return dict(active=s["active"], incumbent=s["incumbent"], history_len=len(s["history"]),
                ledger=s["ledger"], tree=dict(nodes={k: {f: v[f] for f in fields} for k, v in s["tree"]["nodes"].items()},
                skeleton_stats=s["tree"]["skeleton_stats"], artifact_hits=s["tree"]["artifact_hits"]))


def load_snapshots(d, history):
    snapshots, lines = {}, {}
    previous = -1
    with (d / "controller/history.jsonl").open(encoding="utf8") as f:
        for line_no, line in enumerate(f, 1):
            env = json.loads(line)
            s = env["snapshot"]
            assert digest(s) == env["sha256"], (d.name, line_no, "journal checksum")
            n = len(s["history"])
            assert previous <= n <= previous + 1
            if n:
                assert s["history"][-1] == history[n-1]
            snapshots[n] = compact_snapshot(s)
            lines[n] = line_no
            previous = n
    assert set(snapshots) == set(range(len(history)+1))
    return snapshots, lines


def saturated(n):
    return n["duplicate_hits"] >= 2 or n["consecutive_no_gain"] >= 3


def select_replay(snapshot, cfg, shadow_Q=None):
    """Arithmetic transcription of frozen selector.choose; no live code import."""
    tree, total = snapshot["tree"], snapshot["history_len"]
    nodes, stats = tree["nodes"], tree["skeleton_stats"]
    def available(n):
        s = stats.get(n["skeleton_key"])
        return not s or (s["expansions"] < cfg["max_skeleton_expansions"] and
                         s["consecutive_no_improve"] < cfg["max_skeleton_no_improve"])
    candidates = [n for n in nodes.values() if n["status"] == "EXPANDABLE"
                  and n["N_expand"] < cfg["max_expand"] and available(n)]
    root = next(n for n in nodes.values() if n["parent_id"] is None)
    alternatives = [n for n in candidates if n is not root and not saturated(n)]
    if not alternatives:
        if root not in candidates:
            candidates.append(root)
    elif root["status"] != "TERMINAL" and root not in candidates:
        distinct = {n["skeleton_key"] for n in nodes.values() if n["parent_id"] is not None}
        limit = max(cfg["max_expand"], 12, int(.4 * cfg["budget_limit"]))
        unexplored = any(not stats.get(n["skeleton_key"], {}).get("expansions", 0) for n in alternatives)
        if len(distinct) < 6 and root["N_expand"] < limit and not unexplored:
            candidates.append(root)
    fresh = [n for n in candidates if not saturated(n)]
    pool = fresh or candidates
    scores = []
    for n in pool:
        q = n["Q_stats"] if shadow_Q is None else shadow_Q[n["node_id"]]
        mean = fmean(q.values()) if q else 0.
        visits = stats.get(n["skeleton_key"], {}).get("expansions", 0)
        bonus = math.sqrt(math.log1p(total)/(1+n["N_expand"]+.5*visits))
        if n["duplicate_artifact"]:
            bonus /= math.sqrt(max(2, tree["artifact_hits"].get(n["artifact_key"], 0)))
        score = mean + cfg["exploration"]*bonus - cfg["duplicate_elf_penalty"]*n["duplicate_hits"]
        tie = hashlib.sha256(f"{cfg['seed']}/{n['node_id']}".encode()).hexdigest()
        scores.append(dict(node=n["node_id"], score=score, mean_Q=mean, bonus=bonus,
                           duplicate_penalty=cfg["duplicate_elf_penalty"]*n["duplicate_hits"],
                           N_expand=n["N_expand"], skeleton_visits=visits,
                           Q_stats=dict(q), reward=n["reward"], saturated=saturated(n), tie=tie))
    scores.sort(key=lambda x: (x["score"], x["tie"], x["node"]), reverse=True)
    return scores[0]["node"], scores


def q_verify(before, after, h, shadow_Q):
    expected = {k: dict(n["Q_stats"]) for k, n in before["tree"]["nodes"].items()}
    for k in after["tree"]["nodes"]:
        expected.setdefault(k, {})
        shadow_Q.setdefault(k, {})
    cid = h.get("child_id")
    if cid:
        n = after["tree"]["nodes"][cid]
        prior = before["tree"]["nodes"].get(cid)
        credit = prior is None or (n["reward"] is not None and
                                  (prior["reward"] is None or prior["reward"] < n["reward"]))
        if credit and n["reward"] is not None:
            m = h["measurement"]
            assert h["validation"]["validation_status"] == "VALID"
            assert m["measurement_status"] == "CONFIRMED" and not m["noise_flagged"]
            calculated = median(math.log(a)-math.log(b) for a,b in m["paired_blocks"])
            assert math.isclose(calculated, n["reward"], abs_tol=1e-12)
            cursor = cid
            while cursor is not None:
                expected[cursor].setdefault(n["measurement_key"], n["reward"])
                cursor = after["tree"]["nodes"][cursor]["parent_id"]
            # Same observed graph and deduplicated receipts, ancestor-only credit.
            # Keep descendant credit even when its measurement key equals the
            # ancestor's own key; simply deleting own-key entries would be wrong.
            cursor = n["parent_id"]
            while cursor is not None:
                shadow_Q[cursor].setdefault(n["measurement_key"], n["reward"])
                cursor = after["tree"]["nodes"][cursor]["parent_id"]
    assert expected == {k:n["Q_stats"] for k,n in after["tree"]["nodes"].items()}, (h["round_id"], "Q mismatch")


def parallel_intents(h):
    lookup = {r["id"]: r for r in roles(h)}
    ans = []
    response = h.get("response")
    if not isinstance(response, dict):
        return ans
    for d in response.get("deltas", []):
        m = re.fullmatch(r"(comp\d+)\.Parallelize\(([^()]*)\)", d)
        if not m:
            continue
        comp, token = m.groups()
        role = lookup.get(token.strip())
        bare = re.fullmatch(r"L(\d+)", token.strip())
        level = role["level"] if role else int(bare[1]) if bare else None
        ans.append(dict(action=d, receiver=comp, stage=f"comp{int(comp[4:])//2*2:02d}",
                        level=level, issued_role=bool(role), role_receiver=role["receiver"] if role else None))
    return ans


def prefix_parallel(prefix):
    # Historical annotation presence only: later transforms can move materialized
    # loops; multiple Parallelize calls can coexist. Never treat this as ISA proof.
    out = defaultdict(set)
    for d in prefix:
        m = re.fullmatch(r"comp(\d+)\.Parallelize\(L(\d+)\)", d)
        if m:
            out[f"comp{int(m[1])//2*2:02d}"].add(int(m[2]))
    return {k:sorted(v) for k,v in sorted(out.items())}


def normalized_action(h):
    ds = (h.get("response") or {}).get("deltas", [])
    return [re.sub(r"@S\d+\.", "@S*.", re.sub(r"\s+", "", d)) for d in ds]


def error_signature(h):
    return (h["status"], re.sub(r"@S\d+\.", "@S*.", reason(h).split("\n")[0]))


def action_family(h):
    return [re.match(r"(comp\d+\.[A-Za-z0-9]+)\(", d)[1]
            if re.match(r"(comp\d+\.[A-Za-z0-9]+)\(", d) else d
            for d in (h.get("response") or {}).get("deltas", [])]


def control_loops(run, events):
    # FAIL, REVERT, FAIL, REVERT in four consecutive billed rounds; same state,
    # both reverts no-op. Distinguish same reason/action from different errors.
    rows, result = run["history"], []
    for i in range(len(rows)-3):
        a,b,c,d = rows[i:i+4]
        if (b["status"] == d["status"] == "REVERT_INCUMBENT" and
            unified(a) not in {"confirmed", "measurement_unconfirmed", "control"} and
            unified(c) not in {"confirmed", "measurement_unconfirmed", "control"}):
            es = events[i:i+4]
            if all(e["active_before"] == e["active_after"] for e in es) and len({e["active_before"] for e in es})==1:
                result.append(dict(run=run["name"], rounds=[x["round_id"] for x in (a,b,c,d)],
                                   evidence_ids=[x["id"] for x in es], signatures=[error_signature(a),error_signature(c)],
                                   same_specific_reason=error_signature(a)==error_signature(c),
                                   same_action_family=action_family(a)==action_family(c),
                                   identical_action=normalized_action(a)==normalized_action(c),
                                   actions=[(x.get("response") or {}).get("deltas") for x in (a,c)]))
    return result


def mechanism_case(root):
    name="18-3mm-MEDIUM-s23-D+G"
    p=root/"runs"/name/"controller/history.jsonl"
    with p.open(encoding="utf8") as f:
        for line_no,line in enumerate(f,1):
            s=json.loads(line)["snapshot"]
            if len(s["history"])==6:
                n=s["tree"]["nodes"]["r3"]
                assert n["N_expand"]==n["consecutive_no_gain"]==3 and n["reward"]>0
                assert [h["status"] for h in s["history"][3:6]]==["INVALID_SUBMISSION","INVALID_SUBMISSION","PARSE_FAILED"]
                return dict(run=name,node="r3",evidence_ids=[name+":r"+str(i) for i in range(3,9)],
                    checkpoint_path=f"runs/{name}/controller/history.jsonl",checkpoint_line=line_no,
                    checkpoint_node_pointer="/snapshot/tree/nodes/r3",
                    N_expand=n["N_expand"],consecutive_no_gain=n["consecutive_no_gain"],
                    reward=n["reward"],search_speedup=math.exp(n["reward"]),status=n["status"],
                    temporarily_saturated=True,incumbent=s["incumbent"],
                    diagnosis="Two role-expression failures and one outer parse failure consume expansions; consecutive_no_gain=3 suppresses this fast incumbent when any unsaturated candidate exists. The node and incumbent remain intact.")
    raise AssertionError("missing mechanism checkpoint")


def audit(root, repo):
    status, manifest = read(root/"status.json"), read(root/"stage2a_manifest.frozen.json")
    assert status["status"] == "COMPLETE" and len(status["completed"]) == len(manifest["runs"]) == 30
    evidence, runs, invalid, controls, loops, lifecycles, winners, ucbs = [], [], [], [], [], [], [], []
    for case, done in zip(manifest["runs"], status["completed"], strict=True):
        assert all(done[k] == v for k,v in case.items())
        name = Path(done["directory"]).name
        d = root/"runs"/name
        ctl, summary, config = read(d/"controller/state.json"), read(d/"run-summary.json"), read(d/"run-config.json")
        assert sha(d/"run-summary.json") == done["summary_sha256"]
        history = ctl["history"]
        state_sha = sha(d/"controller/state.json")
        assert len(history) == summary["ledger"]["http_post"] <= 30  # observed one POST per round
        snaps, journal_lines = load_snapshots(d, history)
        print(f"Auditing {name}: {len(history)} proposals / journal seals verified", flush=True)
        run = dict(name=name, **case, history=history, summary=summary, ctl=ctl)
        runs.append(run)
        events, ucb_events = [], []
        shadow_Q = {k:dict(n["Q_stats"]) for k,n in snaps[0]["tree"]["nodes"].items()}
        active = inc = "root"
        for i,h in enumerate(history):
            assert len(h["transport_receipts"]) == 1
            t = h["transport_receipts"][0]
            assert t["response"] == h["response"]
            assert t["input_tokens"] == h["ledger_delta"]["input_tokens"]
            assert t["output_tokens"] == h["ledger_delta"]["output_tokens"]
            before, after = snaps[i], snaps[i+1]
            assert before["active"] == active and before["incumbent"] == inc
            assert after["active"] == h["active"] and after["incumbent"] == h["incumbent"]
            selected = ctl["states"][h["parent_id"]]["prefix"]
            e = dict(id=f"{name}:{h['round_id']}", run=name, arm=case["arm"], kernel=case["kernel"], seed=case["seed"],
                     round=i+1, round_id=h["round_id"], status=h["status"], reason=reason(h),
                     unified_category=unified(h), selected_parent=h["parent_id"], child=h.get("child_id"),
                     active_before=active, incumbent_before=inc, active_after=h["active"], incumbent_after=h["incumbent"],
                     request=h["request"], response=h["response"], raw_request=t["raw_request"], raw_response=t["raw_response"],
                     request_id=t.get("request_id"), transport_status=t["status"],
                     raw_request_sha256=digest(t["raw_request"]), raw_response_sha256=digest(t["raw_response"]),
                     source=dict(path=f"runs/{name}/controller/state.json", pointer=f"/history/{i}",
                                 sha256=state_sha, journal=f"runs/{name}/controller/history.jsonl",
                                 before_line=journal_lines[i], after_line=journal_lines[i+1]),
                     selected_prefix=selected,
                     child_prefix=ctl["states"][h["child_id"]]["prefix"] if h.get("child_id") else None,
                     active_prefix_after=ctl["states"][h["active"]]["prefix"],
                     incumbent_prefix_after=ctl["states"][h["incumbent"]]["prefix"],
                     transition=h.get("transition"), ledger_delta=h["ledger_delta"], cache_source=h.get("cache_source"),
                     measurement=h.get("measurement"), validation=h.get("validation"),
                     parallel_intents=parallel_intents(h), reply_excerpt=raw_reply(h))
            # Raw native receipts can be large; preserve pointer and hash plus the
            # first-failure evidence, rather than duplicating compiler ASTs.
            if e["transition"]:
                tr = e["transition"]
                e["transition_sha256"] = digest(tr)
                e["transition"] = {k:v for k,v in tr.items() if k != "steps"}
                e["transition"]["steps"] = [dict(action=x.get("action"), input_state_id=x.get("input_state_id"),
                    native_status=(x.get("compiler_receipt")or{}).get("status"),
                    native_reason=(x.get("compiler_receipt")or{}).get("reason")) for x in tr.get("steps",[])]
            if h["status"] == "INVALID_SUBMISSION":
                e["invalid_class"] = invalid_class(h)
                e["mechanical_assessment"] = mechanical_assessment(h)
                invalid.append(e["id"])
            if h["status"] in {"REVERT_INCUMBENT", "RESET_ROOT"}:
                e["active_equals_incumbent_before"] = active == inc
                e["no_op"] = active == h["active"]
                assert h["incumbent"] == inc
                assert h["active"] == (inc if h["status"] == "REVERT_INCUMBENT" else "root")
                controls.append(e["id"])
            if case["arm"] == "D+G":
                chosen, scores = select_replay(before, config["config"])
                assert chosen == h["parent_id"], (name, h["round_id"], chosen, h["parent_id"])
                ablated, ablated_scores = select_replay(before, config["config"], shadow_Q)
                q_verify(before, after, h, shadow_Q)
                n = before["tree"]["nodes"][chosen]
                u = dict(id=e["id"], round=i+1, selected=chosen, actual_scores=scores,
                         no_own_credit_same_frontier_selected=ablated,
                         no_own_credit_same_frontier_scores=ablated_scores,
                         selected_reward=n["reward"], selected_is_slow=n["reward"] is not None and n["reward"]<0,
                         no_own_credit_selected_is_slow=(before["tree"]["nodes"][ablated]["reward"] or 0)<0,
                         selected_differs_from_incumbent=chosen != inc, parent_replay_match=True, Q_replay_match=True,
                         selected_Q_before=n["Q_stats"], selected_Q_after=after["tree"]["nodes"][chosen]["Q_stats"])
                ucb_events.append(u)
            evidence.append(e); events.append(e)
            active,inc=h["active"],h["incumbent"]
        if case["arm"] == "A+G":
            loops.extend(control_loops(run, events))
        if case["kernel"] == "3mm" and case["arm"] != "A+":
            states=[]
            for nid, st in ctl["states"].items():
                annotations = prefix_parallel(st["prefix"])
                states.append(dict(node=nid, prefix=st["prefix"], parallel_annotations=annotations,
                    parent=ctl["tree"]["nodes"][nid]["parent_id"], reward=ctl["tree"]["nodes"][nid]["reward"],
                    all_three_L0_annotations=all(0 in annotations.get(c,[]) for c in ("comp00","comp02","comp04")),
                    selected_as_parent=[e["round"] for e in events if e["selected_parent"]==nid],
                    incumbent_after_rounds=[e["round"] for e in events if e["incumbent_after"]==nid]))
            lifecycle = dict(run=name, seed=case["seed"], arm=case["arm"], final_incumbent=inc,
                            final_schedule=summary["finalization"]["selected_schedule"],
                            final_confirmed_speedup=summary["final_confirmed_speedup"], states=states,
                            events=[e["id"] for e in events])
            lifecycles.append(lifecycle)
        if case["kernel"] == "gemm" and case["seed"] == 71 and case["arm"] != "A+":
            chain=[]; node=inc
            while node!="root":
                e=next(e for e in events if e["round_id"]==node)
                parent=ctl["tree"]["nodes"][node]["parent_id"]
                assert e["child_prefix"][:len(e["selected_prefix"])] == e["selected_prefix"]
                chain.append(dict(evidence_id=e["id"], node=node, parent=parent, delta=e["response"]["deltas"],
                                  prefix=e["child_prefix"], search_speedup=e["measurement"]["paired_speedup"]))
                node=parent
            winners.append(dict(run=name,arm=case["arm"], chain=list(reversed(chain)),
                                finalization=summary["finalization"]))
        if ucb_events:
            ucbs.append(dict(run=name,kernel=case["kernel"],seed=case["seed"], events=ucb_events))
    assert len(evidence)==715 and len(invalid)==146 and len(controls)==40
    index={e["id"]:e for e in evidence}
    assert all(index[k]["active_before"]==index[k]["active_after"] and
               index[k]["incumbent_before"]==index[k]["incumbent_after"] and
               index[k]["ledger_delta"]["g3_binder_calls"]==0 for k in invalid)
    invalid_counts={a:{c:sum(index[k]["arm"]==a and index[k]["invalid_class"]==c for k in invalid) for c in INVALID_CLASSES}
                    for a in ("A+G","D+G")}
    groups=[]
    for kernel in ("gemm","3mm"):
        for arm in ("A+","A+G","D+G"):
            es=[e for e in evidence if e["arm"]==arm and e["kernel"]==kernel]
            groups.append(dict(kernel=kernel, arm=arm, http=len(es), categories=dict(Counter(e["unified_category"] for e in es)),
                               statuses=dict(Counter(e["status"] for e in es))))
    budget=[]
    for kernel in ("gemm","3mm"):
        for seed in (11,23,37,53,71):
            a=next(r for r in runs if r["kernel"]==kernel and r["seed"]==seed and r["arm"]=="A+G")
            d=next(r for r in runs if r["kernel"]==kernel and r["seed"]==seed and r["arm"]=="D+G")
            cap=len(a["history"]); h=d["history"][cap-1]
            node=h["incumbent"];reward=d["ctl"]["tree"]["nodes"][node]["reward"] or 0
            ai=a["ctl"]["incumbent"];ar=a["ctl"]["tree"]["nodes"][ai]["reward"] or 0
            dr=d["ctl"]["tree"]["nodes"][d["ctl"]["incumbent"]]["reward"] or 0
            first_stop=next((i+1 for i,h in enumerate(d["history"]) if h["status"]=="STOP"),None)
            stop_node=d["history"][first_stop-1]["incumbent"] if first_stop else d["ctl"]["incumbent"]
            stop_reward=d["ctl"]["tree"]["nodes"][stop_node]["reward"] or 0
            budget.append(dict(kernel=kernel,seed=seed, a_run=a["name"],d_run=d["name"],a_http=cap,d_http=len(d["history"]),
                a_final=a["summary"]["final_confirmed_speedup"],d_final=d["summary"]["final_confirmed_speedup"],
                a_search=math.exp(ar),d_search_at_a_http=math.exp(reward),d_search_final=math.exp(dr),
                d_node_at_a_http=node,d_final_node=d["ctl"]["incumbent"],
                extra_http=len(d["history"])-cap, d_first_stop=first_stop,
                d_search_at_first_stop=math.exp(stop_reward), d_search_gain_after_first_stop=math.exp(dr-stop_reward),
        evidence_at_equal_cap=f"{d['name']}:r{cap}",
                log_extra_request_increment=dr-reward, log_equal_cap_observed_gap=reward-ar,
                log_confirmation_residual=math.log(d["summary"]["final_confirmed_speedup"] / a["summary"]["final_confirmed_speedup"])-(dr-ar)))
    budget_groups=[]
    for kernel in ("gemm","3mm"):
        bs=[b for b in budget if b["kernel"]==kernel]
        A=geometric_mean(b["a_final"] for b in bs);D=geometric_mean(b["d_final"] for b in bs)
        aplus=geometric_mean(r["summary"]["final_confirmed_speedup"] for r in runs if r["kernel"]==kernel and r["arm"]=="A+")
        extra=fmean(b["log_extra_request_increment"] for b in bs)
        equal=fmean(b["log_equal_cap_observed_gap"] for b in bs)
        residual=fmean(b["log_confirmation_residual"] for b in bs)
        assert math.isclose(math.log(D/A),extra+equal+residual,abs_tol=1e-12)
        budget_groups.append(dict(kernel=kernel, a_final_geo=A,d_final_geo=D,a_plus_final_geo=aplus,
                                  a_relative_to_Aplus=A/aplus,d_relative_to_Aplus=D/aplus,
                                  extra_requests=sum(b["extra_http"] for b in bs),
                                  equal_cap_log_gap=equal, extra_tail_log_gain=extra,
                                  finalizer_log_residual=residual, observed_final_log_gap=math.log(D/A),
                                  extra_tail_fraction_of_observed_final_log_gap=extra/math.log(D/A)))
    ucb_all=[e for run in ucbs for e in run["events"]]
    ucb_summary=dict(rounds=len(ucb_all),parent_and_Q_matches=len(ucb_all),
        actual_slow_parent_selections=sum(e["selected_is_slow"] for e in ucb_all),
        ancestor_only_same_frontier_slow_selections=sum(e["no_own_credit_selected_is_slow"] for e in ucb_all),
        changed_rank_winner=sum(e["selected"]!=e["no_own_credit_same_frontier_selected"] for e in ucb_all),
        slow_avoided_on_same_frontier=sum(e["no_own_credit_selected_is_slow"] and not e["selected_is_slow"] for e in ucb_all),
        slow_introduced_on_same_frontier=sum(e["selected_is_slow"] and not e["no_own_credit_selected_is_slow"] for e in ucb_all))
    assert len(ucb_all)==300
    return dict(schema="stage2a-postmortem/1", verification_status="ANALYZED (archived evidence verified; no experimental rerun)",
        experiment_commit=COMMIT,report_baseline_commit=REPORT_COMMIT,manifest_sha256=MANIFEST_SHA,
        definitions=dict(step="rN is both completed round N and POST N here; asserted one archived transport receipt each",
            mutually_exclusive="first observed rejection only; later latent errors not double counted",
            repairability="unique_role_spelling_only is text-level recoverability, NOT a verified successful repair",
            life_cycle="comp00/01=AB, comp02/03=CD, comp04/05=E; prefix annotations are not an assembly-level parallelism claim",
            attribution="matched-cap prefixes and fixed-frontier no-self-credit ranking are descriptive, not causal rollouts"),
        invalid_submission=dict(total=146, counts=invalid_counts, evidence_ids=invalid,
            repairability_counts=dict(Counter(index[k]["mechanical_assessment"]["kind"] for k in invalid))),
        controls=dict(total=40,by_control=dict(Counter(index[k]["status"] for k in controls)),
            no_op=sum(index[k]["no_op"] for k in controls),active_equals_incumbent=sum(index[k]["active_equals_incumbent_before"] for k in controls),
            evidence_ids=controls, strict_loop_windows=loops,
            loop_unique_rounds=len({e for loop in loops for e in loop["evidence_ids"]})),
        parallel_lifecycles=lifecycles, gemm71_winners=winners, unified_groups=groups,
        ucb_replay=ucbs,ucb_summary=ucb_summary,slow_chain_mechanism=mechanism_case(root),
        budget_comparison=budget,budget_groups=budget_groups,evidence=evidence)


def report(data):
    return render_report(data)


def main():
    analyzer_sha=sha(Path(__file__).resolve())
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--check", action="store_true")
    p.add_argument("--replace", action="store_true")
    args=p.parse_args()
    repo=Path(__file__).resolve().parents[2]
    out=repo/"m3m4-sandbox/reports"
    targets=[out/"stage2a-postmortem.json",out/"stage2a-postmortem.md"]
    assert not args.root.resolve().is_relative_to(out.resolve())
    assert git(repo,"rev-parse","HEAD") in {COMMIT,REPORT_COMMIT}
    assert not git(repo,"diff","HEAD","--name-only"), "tracked input changes"
    if not args.check and not args.replace and any(p.exists() for p in targets):
        raise SystemExit("Existing analysis reports: use --check or explicit --replace")
    before=tracked_hashes(repo)
    integrity=verify_archive(args.root,args.archive)
    source=source_verify(repo,args.root)
    result=audit(args.root,repo)
    assert verify_archive(args.root,args.archive)==integrity
    assert before==tracked_hashes(repo)
    result["integrity"]=dict(**integrity, archive_verified_before_and_after=True,
        tracked_file_count=len(before),tracked_hashes_digest=digest(before),tracked_unchanged=True,
        accepted_source_files=source,accepted_source_matches_git=True,
        scripts_executed="only this standard-library log reader; no live experiment modules imported")
    assert sha(Path(__file__).resolve())==analyzer_sha, "analysis script changed while running"
    result["analysis_script_sha256"]=analyzer_sha
    result["input_locations"]=dict(extracted_archive=str(args.root.resolve()),archive=str(args.archive.resolve()),repo=str(repo))
    payloads=[json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n",report(result)]
    for target,text in zip(targets,payloads):
        if args.check:
            assert target.read_text(encoding="utf8")==text, target
        else:
            target.write_text(text,encoding="utf8",newline="\n")
    assert before==tracked_hashes(repo)
    assert not git(repo,"diff","HEAD","--name-only")
    print(json.dumps(dict(result="CHECKED" if args.check else "WRITTEN",proposals=len(result["evidence"]),
                          invalid=result["invalid_submission"]["counts"],
                          no_op_controls=result["controls"]["no_op"],ucb=result["ucb_summary"],
                          integrity=integrity),ensure_ascii=False))


# Report rendering is deliberately isolated from raw evidence and never mutates it.
def render_report(data):
    ix={e["id"]:e for e in data["evidence"]}
    invalid=[ix[k] for k in data["invalid_submission"]["evidence_ids"]]
    controls=[ix[k] for k in data["controls"]["evidence_ids"]]
    def esc(x):
        return str(x).replace("|","\\|").replace("\n"," ")
    def table(headers, rows):
        return ["| "+" | ".join(headers)+" |", "|"+"|".join("---" for _ in headers)+"|"] + [
            "| "+" | ".join(esc(v) for v in r)+" |" for r in rows]
    def evref(e):
        return f"`{e['id']}`"
    def pp(d):
        return json.dumps(d,ensure_ascii=False,separators=(",",":"))
    def speed(e):
        return (e.get("measurement") or {}).get("paired_speedup")
    lines=["# Stage 2A Postmortem：冻结归档的只读根因复盘", "",
        "## Material Passport", "",
        "模式：validate / Fidelity；Verification Status：ANALYZED。归档与推导统计已核验，未重跑任何实验。",
        f"实机代码 `{COMMIT}`；报告基线 `{REPORT_COMMIT}`。仅新增本分析脚本及本报告、同名 JSON。",
        f"输入：`{data['input_locations']['extracted_archive']}`。机器可读结果：[stage2a-postmortem.json](stage2a-postmortem.json)。",
        "所有 715 条提案均保留 evidence 条目，含原始 HTTP 请求/回复、request_id、原始回执摘要与哈希、state.json JSON Pointer、journal 前后行号；无提案被采样丢弃。",
        "本报告的 `NN-...:rK` 可直接查 JSON 的 `evidence[].id`，再定位原始 `runs/NN-.../controller/state.json#/history/K-1`。以下引用均来自本地原始证据。", "",
        "## 核心结论", "",
        "1. 146 次 INVALID_SUBMISSION = 123 次角色表达错误 + 8 次不支持的原语名 + 12 次 DSL 语法错误 + 3 次参数个数错误。按当轮角色表可唯一消除角色写法歧义的有 119/146（81.5%）；余下 27 次需要更多语义判断。不能据此证明 7B 存在不可克服的本质能力上限。",
        "2. 3mm 的 10 条 G 轨迹中，只有 D+G/37 构成了三阶段 L0 完整前缀（r3），r4 再叠加 Unroll 成为 4.003× 终验冠军。其他轨迹的主要问题是裸 L 参数拒收、未覆盖第三阶段、重复同一原生子树，以及选择 L1 产生慢前缀；不是完整三阶段 L0 冠军被控制器删除。",
        "3. 38 次 REVERT 中 20 次无状态改变；两次 RESET 都改变了 active。40 次控制中 active==incumbent 的有 21 次，但其中一次 RESET 实际离开冠军，不能算空转。",
        "4. gemm/71 两条冠军都真实继承已有状态：A+G 4 条成功边、D+G 3 条成功边。存在累积构建价值，但不能证明完整调度采样原则上无法获得同样结果。",
        "5. G 的作用域/绑定拒收率下降，同时协议表达拒收率上升。统一口径下全部硬拒收/HTTP：A+ 48.7%，A+G 53.5%，D+G 60.3%。这是不同提案分布的观测比较，不是逐提案反事实净收益。",
        "6. D+G 的 300 次选父和 Q 更新可逐轮精确回放。自评分修复确实进入排名，但慢链仍存在；3mm/23 有 23/30 次选择已知慢父节点。D+G 相比 A+G 多用的 72 次请求均未更新最终搜索冠军；3mm 的恢复发生在匹配请求数内，无法进一步把树选父、不同回复采样、控制动作和早期路径分离为因果百分比。", "",
        "## P0-1：146 次 INVALID_SUBMISSION 互斥拆解", "",
        "分类单位是一次提案（含整个批次），不是 action 数。按冻结解析器实际返回的首个错误分类；后续未执行检查的潜在错误不重复计数。",
        "代码依据：`phase2_g/transition.py::native_submission/resolve_delta/_resolve_external`。短 ID 先转换为内部角色句柄，再执行 DSL、作用域与原生认证检查。", ""]
    names={"role_expression":"角色表达（裸 L、裸名称等）","unsupported_primitive":"不支持的原语名",
           "dsl_syntax":"DSL 语法/占位符/非法表达式","computation_or_fuse":"计算块或 Fuse 对象",
           "arity":"角色/数值参数个数","numeric_parameter":"数值参数越界/类型","other":"其他"}
    counts=data["invalid_submission"]["counts"]
    lines+=table(["首个错误","A+G","D+G","合计","占146"],[
        [names[c],counts['A+G'][c],counts['D+G'][c],counts['A+G'][c]+counts['D+G'][c],f"{(counts['A+G'][c]+counts['D+G'][c])/146:.1%}"] for c in INVALID_CLASSES])
    primitives=Counter()
    for e in invalid:
        if e["invalid_class"]=="unsupported_primitive":
            for action in e["response"]["deltas"]:
                m=re.fullmatch(r"comp\d+\.([A-Za-z0-9]+)\([^()]*\)",action)
                if m and m[1] not in SIG:
                    primitives[m[1]]+=1;break
    lines += ["",f"不支持原语分布：`{pp(dict(primitives))}`。数值类为 0 指实际首个回执为 0；不代表所有批次潜在数值均有效。",
        "传输层另有 PARSE_FAILED 34 次、TRUNCATED 3 次（两个 G 臂），不在 146 内；STALE_ROLE 20 次也单列。完整错误口径见 P1-5。", "",
        "### 表层可恢复与语义不确定性", "",
        "保守的机械判据：对整个提案，只把 `L<n>` 映射到同 receiver、当轮唯一 `role.level=n` 的已签发 ID；裸角色名必须与当轮唯一角色精确同名。保持原语、接收者、数值及批次成员不变；不猜缺失参数。119 次通过这个**纯文本识别**判据。没有实际修改、提交或验收这些动作。",
        "其余 27 次包括 8 原语名、12 语法、3 参数个数和 4 不能只靠角色替换解决的提案；并非 27 次已证明的“本质障碍”。例如 Tiler2D/Rev 可能只是拼写问题，但保守统计未自动修正；占位符、缺失展开因子、未签发轴名需要恢复意图。",
        "角色表达 123 次中有 4 次不满足整个提案的唯一映射：D+G/3mm37 r16（b 无对应角色）、r19（comp04 无 L2）、D+G/gemm23 r11（把数字0放入轴位）、A+G/gemm71 r30（批内另一动作语法也错）。",
        "原请求同时展示 canonical `active_prefix` 的 L0/L1 写法、语法层级说明和 @S 角色表；有 6 次直接回复 `<one action string>` 占位符。这支持“表示形式混淆”的诊断线索，但没有 Prompt 对照实验，不能断言具体提示片段造成了错误。", ""]
    examples=[("可唯一恢复角色写法",["02-3mm-MEDIUM-s37-A+G:r2","12-3mm-MEDIUM-s11-A+G:r29","27-gemm-MEDIUM-s37-D+G:r24"]),
              ("需要语义判断，不能归为已证实的能力上限",["07-3mm-MEDIUM-s71-A+G:r7","05-gemm-MEDIUM-s23-D+G:r29","29-gemm-MEDIUM-s71-A+G:r13"])]
    for title,ids in examples:
        lines += [f"### 原始摘录：{title}",""]
        for key in ids:
            e=ix[key]; user=next(m['content'] for m in e['raw_request']['messages'] if m['role']=='user')
            # Literal snippets of the actual wire message, not reconstructed JSON.
            needles=["\"response\":", "\"grammar\":", "\"last_outcome\":"]
            delta=(e.get('response')or{}).get('deltas',[])
            role_ids=[c['unique_issued_role'] for c in e.get('mechanical_assessment',{}).get('changes',[])]
            if not role_ids:
                role_ids=re.findall(r"@S\d+\.comp\d+\.[A-Za-z0-9_.~]+",str(delta))[:2]
            snippets=[]
            for needle in role_ids[:2]+needles:
                at=user.find(needle)
                if at>=0:
                    start=at
                    snippets.append(user[start:min(len(user),at+240)].split('\n')[0])
            lines += [f"证据 {evref(e)}；原始请求局部原文（各片段独立截取）：","","```text",*snippets,"```","",
                      "原始回复：","","````text",e['reply_excerpt'],"````","",
                      f"回执：`{esc(e['status'])}` / `{esc(e['reason'].split(chr(10))[0])}`。",""]
    lines += ["### 对 G 路线去留的证据边界", "",
        "观察到的是当前 7B + 当前冻结 Prompt/DSL 接口在 528 次 G 请求中的不稳定服从，不是模型容量的普遍不可能性。119 次表层恢复候选不等于119次可认证，也不等于性能收益；同样，剩余27次不等于架构必败。判断核心应同时考虑三阶段覆盖失败、控制空转和真实继承成功，而不能只看 INVALID_SUBMISSION 总数。", "",
        "## P0-2：3mm 三阶段并行完整生命周期", "",
        "AB=comp00/comp01，CD=comp02/comp03，E=comp04/comp05；同一对共享原生外层子树，所以不能把 init/update 两个 receiver 当两个独立阶段。L0 和 L1 严格分列。表中 prefix 的 Parallelize 是历史注解，后续 Tile/Unroll 可能改变层级；不凭字符串推断最终机器码线程行为。",
        "D+G的内部active字段一直为root，这是控制器设计；真正请求基准是每轮selected_parent/request.active_state。不能把D+G的active=root读成每轮RESET或状态继承失败。", ""]
    narrative={
        ("A+G",11):"r1/r4 选择 AB-L1，r3/r6 回根；r8 AB-L0→r16 CD-L0（1.986×搜索）。r17 E-L0、r29 三阶段L0均为裸L拒收；r23还将 Reverse+Merge 混为批次。r10/r12/r19/r24/r27/r30又叠加L1慢路径，r14/r26回冠军。无完整三阶段L0被认证或丢失。",
        ("D+G",11):"r1 AB-L0→r2 E-L0成功；选父从r1另开r10 Tile→r12 E-L0形成最终冠军。r6 CD-L0裸L拒收，r24批次是E/CD/E（含重复子树且裸L先失败），没有三阶段完整L0。r9/r22/r27/r29慢L1分支未替代冠军。",
        ("A+G",23):"r1 AB/E-L1慢→r3回根；r4 AB-L0。r7再叠加L1后，r8试三阶段L0裸L拒收；r9 AB/CD-L0批次成功但继承r7的L1慢前缀（0.600×），r14撤回r4。r24 Reverse成为冠军；r27补CD/E-L0仍裸L失败。没有三阶段L0成功状态。",
        ("D+G",23):"r1 AB/E-L1慢，r3从root得到AB/CD-L0（1.994×搜索）并一直保留冠军。补E-L0的r5/r19等为裸L失败；r8提出三阶段L1也裸L失败。r10→r12→r15→r17反复扩展慢L1前缀，r17已有AB/CD的L0但仍0.587×。不是冠军丢失，是选父预算长期留在慢支路。",
        ("A+G",37):"r1三阶段批次真实认证成功，但全是L1（0.231×），r3重复并行、r4 Unroll更慢；r8撤回root。r9 AB-L0→r10 Reverse成为冠军；r13补CD/E-L0裸L失败；r14 STOP。曾有三阶段并行，但从未有三阶段L0。",
        ("D+G",37):"r1 AB/CD-L0；r3重新选root提交三阶段L0批次，3.642×搜索；r4追加AB Unroll到4.018×，终验4.003×。后续UCB切换r3/r9/r10/root等，但incumbent始终r4。r28只终止r22分支，没有删除冠军。",
        ("A+G",53):"r1/r2 AB-L1慢，r5撤回root；r6 AB-L0（1.262×）。r7裸L失败，r8/r9连续空REVERT；r10混合AB-L1、Reverse及格式错误的Fuse，并引用旧S1和未签发S8角色，首先被STALE_ROLE拒收；r11重复AB-L0，r12 STOP。CD/E未进入成功并行前缀。",
        ("D+G",53):"r1/r2 AB-L1慢→r3从root成功AB/CD-L0；r5/r6/r8连续重复AB-L0，r9/r11 Tile成为冠军。r10三阶段L0裸L拒收。r20三个fuse语法错误，r27再并行AB/CD仅覆盖两个阶段。E从未进入成功外层并行。",
        ("A+G",71):"r1批次AB-L0/AB-L1/CD-L0重叠被拒；r2 E-L0成功并经r3/r5 Tile，r8 RESET使active离开E支路但旧冠军保留。r9 AB-L0→r13 AB/CD-L0接替冠军。r15三阶段L1真实执行后0.226×，r16回r13；补E的r14选L1且裸L、r22裸L等均失败；r27再次回r13。没有三阶段L0完整状态被丢失。",
        ("D+G",71):"r1 AB-L0→r2 E-L0；r3/r4 Tile，r27 Unroll成为1.830×终验冠军。r15尝试三阶段但全L1（0.236×），只在r1另开慢子树；r28 CD-L0裸L被拒。r10/r16重复AB/E，r20外层回复解析失败；始终未补齐CD-L0。"}
    for l in sorted(data['parallel_lifecycles'],key=lambda x:(x['seed'],x['arm'])):
        full=[s['node'] for s in l['states'] if s['all_three_L0_annotations']]
        lines += [f"### {l['arm']} / seed {l['seed']}（{l['run']}）", "",narrative[(l['arm'],l['seed'])],"",
                  f"最终冠军 `{l['final_incumbent']}`，终验 `{l['final_confirmed_speedup']:.6f}×`；含三个阶段L0历史注解的已提交节点：`{', '.join(full) or '无'}`。", "",
                  "```text"," + ".join(l['final_schedule']),"```","",
                  "以下逐条列出并行动作、控制离开与前缀状态。每行的完整请求/回复和所有其他失败步骤都可按同一 run 的 rN 在 JSON 追溯。",""]
        rows=[]
        for eid in l['events']:
            e=ix[eid]
            if not e['parallel_intents'] and e['status'] not in CONTROL and 'Parallelize' not in e['reply_excerpt'] and 'PARALLELIZE' not in e['reply_excerpt']:
                continue
            action='; '.join((e.get('response')or{}).get('deltas',[])) if isinstance(e.get('response'),dict) else e['reply_excerpt'][:180]
            sp=speed(e)
            rows.append([e['round_id'],e['selected_parent'],action or e['status'],
                e['status']+(' / '+e['reason'].split('\n')[0] if e['reason'] else ''),e['child'] or '—',
                f"{e['active_before']}→{e['active_after']}; inc={e['incumbent_after']}",f"{sp:.4f}×" if sp else '—'])
        lines+=table(['步','选父','原始 delta/控制','首个回执','提交子节点','active / incumbent','搜索速度'],rows)+['']
    lines += ["综合：三阶段正确 L0 批次在真实 G 引擎中可以成功（D+G/37 r3），没有证据表明引擎普遍拒收相互独立的三个阶段。被 BATCH_NOT_INDEPENDENT 拒收的原因必须区分重复原生子树和批内混入非 Parallelize；不能将它们都解释为合法三阶段方案被误杀。UCB换父改变下一次请求的基准，不删除已有树节点或incumbent；JSON states 列出每个节点之后被选父及保持冠军的全部步号。", "",
        "## P0-3：40 次控制动作与循环审计", ""]
    lines += table(['控制','次数','执行前 active==incumbent','active不变','active改变'],[
        [kind,len(es),sum(e['active_equals_incumbent_before'] for e in es),sum(e['no_op'] for e in es),sum(not e['no_op'] for e in es)]
        for kind in ('REVERT_INCUMBENT','RESET_ROOT') for es in [[e for e in controls if e['status']==kind]]])
    lines += ['',"真实空转为20/40=50.0%，占38次REVERT的52.6%、A+G全部228 HTTP的8.77%。所有40次incumbent保持不变，指针变化与冻结语义逐条相符。A+G/gemm71 r8虽active==incumbent==r5，但RESET将active改为root，故不是空转。",'']
    lines += table(['run','步','控制','active前→后','incumbent前→后','空转'],[
        [e['run'],e['round_id'],e['status'],f"{e['active_before']}→{e['active_after']}",f"{e['incumbent_before']}→{e['incumbent_after']}",e['no_op']] for e in controls])
    loops=data['controls']['strict_loop_windows']
    lines += ['',"循环的可复核定义：连续四个实际HTTP为“硬拒收→空REVERT→硬拒收→空REVERT”，四步保持同一active。以下不把不同错误或不同DSL伪装成相同动作，也不称有限轨迹为无限死循环。",'']
    lines += table(['run','连续步号','同具体错误原因','同receiver/原语族','同完整delta','两次错误动作'],[
        [l['run'],'→'.join(l['rounds']),l['same_specific_reason'],l['same_action_family'],l['identical_action'],pp(l['actions'])] for l in loops])
    lines += ['',f"共{len(loops)}个四步窗口、{data['controls']['loop_unique_rounds']}个不同请求，占A+G 228请求的{data['controls']['loop_unique_rounds']/228:.2%}；其中同具体回执原因{sum(l['same_specific_reason'] for l in loops)}个、同原语族{sum(l['same_action_family'] for l in loops)}个、完全同delta {sum(l['identical_action'] for l in loops)}个。这些窗口含6次空REVERT（占20次空转30.0%）。",
        "另外有三对连续空REVERT：gemm23 r25/r26、3mm53 r8/r9、gemm37 r11/r12。3mm11 r14/r15只有后一条为空，不计入这三对；完整40行表为准。",
        "机制证据：`GroundedController.request` 只反馈上一轮 last_outcome。空REVERT后的下一次请求只显示 REVERT 结果，之前错误的 rejected_deltas/reason 消失；因此状态没变，但错误反馈被控制动作覆盖。此为冻结代码与请求日志直接支持的反馈断点，尚不能单独归因所有循环。", "",
        "## P1-4：gemm / seed71 冠军状态继承链", ""]
    for w in data['gemm71_winners']:
        lines += [f"### {w['arm']}：终验 {w['finalization']['final_confirmed_speedup']:.6f}×",'']
        lines += table(['证据','父→子','当轮delta','累积完整前缀','搜索速度'],[
            [c['evidence_id'],f"{c['parent']}→{c['node']}",'; '.join(c['delta']),' + '.join(c['prefix']),f"{c['search_speedup']:.6f}×"] for c in w['chain']])
        lines += ['',f"最终选中ELF SHA-256：`{w['finalization']['selected_sha256']}`。完整独立Finalizer与验证/计时记录沿用归档，本次未执行。",'']
    lines += ["A+G 的跃升发生在r5，对r3已有 Tile2D 的外层角色再次 Tile，r4错误未改变基准；r8 RESET离开冠军后r16又REVERT回r5，最终仍选r5。D+G在r18 STOP关闭当时分支后，r20重新选择旧父r1加Tile到3.321×，r24追加Unroll略增。此处3×跃升的一步依赖已有Parallelize前缀，完整冠军并非单次从root采样。",
        "观察性结论：真实成功路径使用了状态继承；但没有去掉继承的同分布对照，不能宣称G是得到这些机器码的必要条件，也不能由两个事后选中的正例估算普遍成功率。", "",
        "## P1-5：A+ 与 G 的统一错误口径", "",
        "将每个HTTP按首个结果互斥分到以下类别。CONFIRMED、未确认测量、控制动作与硬拒收分开；缓存回放的UNCONFIRMED按measurement_status计。",'']
    mapping=[['protocol_expression','INVALID_SUBMISSION；PARSE_FAILED/TRUNCATED；STALE_ROLE中未签发/拼错名称；A+词法错误（除并行层级越界）'],
        ['scope_binding','rebind_required（除非相邻轴顺序）；SCOPE_CONFLICT；STALE_ROLE错receiver；批内原生子树重叠；visible/native slot不一致；G3 rebind_required'],
        ['structure_precondition','并行L2及以上、轴顺序、与已认证操作冲突；A+ parallel_level_out_of_range / tiling非相邻顺序'],
        ['delta_batch_contract','批内出现非Parallelize（batch needs proven native parallel scopes）'],
        ['native_illegal','实际native legality拒绝'],['native_witness_failure','INVALID_COMPILER_RECEIPT'],
        ['measurement_unconfirmed','状态或测量回执UNCONFIRMED / NOISY_RETRY_EXHAUSTED；不是语法/作用域失败'],
        ['control','STOP / REVERT / RESET；不计硬拒收'],['confirmed','真实/缓存认可的CONFIRMED结果']]
    lines+=table(['类别','映射规则'],mapping)+['']
    cats=['protocol_expression','scope_binding','structure_precondition','delta_batch_contract','native_illegal','native_witness_failure','measurement_unconfirmed','control','confirmed']
    lines+=table(['kernel / arm','HTTP']+cats,[[g['kernel']+'/'+g['arm'],g['http']]+[g['categories'].get(c,0) for c in cats] for g in data['unified_groups']])+['']
    totals={arm:Counter() for arm in ('A+','A+G','D+G')}; denom=Counter()
    for g in data['unified_groups']:
        totals[g['arm']].update(g['categories']);denom[g['arm']]+=g['http']
    rows=[]
    for arm,c in totals.items():
        hard=sum(c[k] for k in cats[:6]);proto=c['protocol_expression'];scope=c['scope_binding'];n=denom[arm]
        rows.append([arm,n,f"{scope} / {scope/n:.2%}",f"{proto} / {proto/n:.2%}",
                     f"{scope+proto} / {(scope+proto)/n:.2%}",f"{hard} / {hard/n:.2%}",f"{hard/(n-c['control']):.2%}"])
    lines+=table(['臂','HTTP','作用域/绑定','协议表达','前两项合计','全部硬拒收','硬拒收/非控制HTTP'],rows)
    gc=totals['A+G']+totals['D+G'];gn=528;ac=totals['A+'];an=187
    ds=gc['scope_binding']/gn-ac['scope_binding']/an
    dp=gc['protocol_expression']/gn-ac['protocol_expression']/an
    lines+=['',f"按每100次HTTP标准化，两个G臂合并：作用域/绑定为54/528={54/528:.2%}，相对A+的59/187={59/187:.2%}少{-ds*100:.2f}次；协议表达为196/528={196/528:.2%}，相对A+的23/187={23/187:.2%}多{dp*100:.2f}次；两类合计**净增{(ds+dp)*100:.2f}次/100HTTP**。这不是把20条G run的绝对次数直接减10条A+ run，也不是同一提案重放后的消除数。",
        "原始 rebind_required=60 被拆为59作用域/绑定和1轴顺序；两个G臂并非‘作用域失败为0’，还包含31显式SCOPE_CONFLICT、7错receiver、9重叠批次、5可见/原生槽位不一致和2G3 rebind_required，共54。未签发角色名称另归协议，避免将所有STALE_ROLE笼统算作用域。",
        "G中观测到的表达/批次契约负担为146增量解析失败+34 JSON/控制解析失败+3截断+13未签发/错名角色+6非Parallelize批次限制=202次；其中截断/JSON语法机制也可发生于A+，所以202不是严格的因果‘新增错误’。三臂提案不同、动作长度不同、控制/STOP不同，原始作用域冲突究竟被因果消除了多少不可识别。",
        "G将大量风险截停在G1/G2，保护了已认证状态；但安全拒收与搜索效率是不同指标。此次数据不支持‘G降低总体提案失败率’。", "",
        "## P1-6：D+G UCB、Q 与预算回放", "",
        "回放独立转写冻结 `m3_search/selector.py::choose/backpropagate`、`phase2_stage1a/qfix.py::credit_self` 的选择/回传算术；未调用运行器。逐轮使用已封存checkpoint中的record_expansion计数和节点状态，验证候选资格、饱和门限、root补位、重复ELF惩罚、SHA-256 tie-break及实际选择。Q按测量key去重，独立由归档paired_blocks算中位log速度，再校验自评分和祖先回传，300/300轮完全一致。访问次数和骨架统计是归档输入，不冒充它们的独立全状态重演。", "",
        "评分：mean(Q) + exploration × sqrt(log(1+总尝试)/(1+N_expand+0.5×骨架expansions)) − 0.35×duplicate_hits；重复ELF额外缩小bonus。节点/骨架配额与临时饱和是候选过滤，不应只看最高Q。",
        "对照是固定真实已发生树、边、回执和访问计数，仅去掉credit_self，保留每条边对祖先的回传，重新累计shadow Q。它比较相同前沿上的下一步排名，**不是旧实现的完整反事实运行**；即使第一次选父不同，仍沿用真实后续前沿，所以不能据此估计速度因果增益。",'']
    urows=[]
    for run in data['ucb_replay']:
        es=run['events']; slow=sum(e['selected_is_slow'] for e in es); alt=sum(e['no_own_credit_selected_is_slow'] for e in es)
        different=sum(e['selected']!=e['no_own_credit_same_frontier_selected'] for e in es)
        streak=max((len(s) for s in ''.join('1' if e['selected_is_slow'] else '0' for e in es).split('0')),default=0)
        urows.append([run['kernel'],run['seed'],f"{len(es)}/30",slow,streak,alt,different])
    lines+=table(['kernel','seed','选父/Q一致轮数','真实选慢父','最长连续慢父','移除self同前沿选慢父','排名选择变化'],urows)+['']
    us=data['ucb_summary']
    lines += [f"合计300个固定前沿：实际选择已知慢父{us['actual_slow_parent_selections']}次；移除self但保留祖先回传的对照为{us['ancestor_only_same_frontier_slow_selections']}次；{us['changed_rank_winner']}次排名赢家不同。修复使{us['slow_avoided_on_same_frontier']}个前沿从慢父改选非慢父，反向{us['slow_introduced_on_same_frontier']}个。这说明自评分修复在选择算术上起作用，同时仍未根治慢链。",'']
    lines += ["慢父定义为已获得CONFIRMED reward<0（搜索速度<1×），不是‘低于当前冠军’。root未经搜索确认时不归慢父。3mm/23 的慢父为23/30，gemm/11为24/30且最终baseline胜出，说明修复未消除死链。相反3mm/53在r1/r2慢链后r3切回root，重新得到两阶段L0；3mm/37也由root分支得到三阶段L0。",'']
    mc=data['slow_chain_mechanism']
    lines += [f"具体联动根因（`{mc['run']}`）：r3已得到{mc['search_speedup']:.6f}×快冠军；r4/r5均为裸L导致INVALID_SUBMISSION，r6为PARSE_FAILED。三轮都消耗扩展，r6后r3的N_expand=3、consecutive_no_gain=3，status仍EXPANDABLE、Q仍为正，但temporarily_saturated=True。r7从root生成约0.500×的慢节点r7，r8即选择该慢节点；当有未饱和节点时，choose的fresh过滤会排除快r3。原始证据：`{mc['checkpoint_path']}` 第{mc['checkpoint_line']}行、`{mc['checkpoint_node_pointer']}`；机器可读汇总见slow_chain_mechanism。",
        "因此‘快节点丢失’在该例实际是**协议错误耗尽无进展容忍度，使快节点暂时退出优先候选集合**；不是Q自评分未写入，也不是incumbent被覆盖。修复self-credit只改变评分，不能绕过评分前的候选过滤。此诊断不擅自外推为所有慢链的唯一原因。",'']
    lines+=table(['run','真实父序列 r1→r30'],[[u['run'],' → '.join(e['selected'] for e in u['events'])] for u in data['ucb_replay']])+['']
    lines += ["### 预算与 STOP 分离", "",
        "300 vs 228是两个kernel合计；3mm本身是150 vs114（额外36）。逐种子将D+G真实前缀截到同种子A+G的实际HTTP数，读取当时incumbent；不重新发请求，不重新终验截断冠军。以下三个速度列是搜索回执，不冒充独立Finalizer。",'']
    lines+=table(['kernel','seed','A+G HTTP','D+G HTTP','A+G搜索冠军','D+G等HTTP冠军','D+G全部搜索冠军','D+G等HTTP节点→最终节点'],[
        [b['kernel'],b['seed'],b['a_http'],b['d_http'],f"{b['a_search']:.4f}",f"{b['d_search_at_a_http']:.4f}",f"{b['d_search_final']:.4f}",f"{b['d_node_at_a_http']}→{b['d_final_node']}"] for b in data['budget_comparison']])
    b=next(g for g in data['budget_groups'] if g['kernel']=='3mm')
    lines+=['',f"3mm中A+G/A+={b['a_relative_to_Aplus']:.6f}，D+G/A+={b['d_relative_to_Aplus']:.6f}。将D+G相对A+G的最终对数差拆为：等请求数搜索差 {b['equal_cap_log_gap']:.9f} + 额外尾部请求带来的搜索更新 {b['extra_tail_log_gain']:.9f} + 独立Finalizer与搜索比值差 {b['finalizer_log_residual']:.9f} = {b['observed_final_log_gap']:.9f}。这是恒等式账本分解，不是回归/因果贡献率。",
        "10个种子配对中，D+G等HTTP节点和最终节点完全相同；额外72次请求（3mm36、gemm36）的观测冠军增量均为0。对3mm，优势主要由seed37、23、53在很早的r4、r3、r11得到不同冠军体现，不能解释为额外HTTP尾部救回。",
        "A+G STOP终止整个run；D+G STOP只关闭当前父节点，仍可选其他树节点。固定现有D+G轨迹，以首次STOP作截断的描述性检查如下；这不是把另一控制器部署回放。",'']
    lines+=table(['kernel','seed','D首次STOP','该时搜索冠军','最终搜索冠军','STOP之后增益'],[
        [b['kernel'],b['seed'],b['d_first_stop'] or '无',f"{b['d_search_at_first_stop']:.4f}",f"{b['d_search_final']:.4f}",f"{b['d_search_gain_after_first_stop']:.4f}×"] for b in data['budget_comparison']])
    lines += ['',"3mm各轨迹在首次STOP之后没有新增冠军（无STOP轨迹不作假定）；gemm/71则由r18时1.319×在STOP后升至3.325×搜索冠军。STOP差异确实能影响部分轨迹，但不能把gemm案例的收益归给3mm。",
        "树选父自身的独立贡献比例：**不可识别**。等请求截断剔除了已发生的多请求尾部收益，却仍混有不同父状态、随机模型回复、prompt上下文、此前REVERT/RESET和STOP分支处理。固定前沿排名对照可验证修复机制发挥作用，但不能把剩余100%都归给UCB。", "",
        "## 统计与推断审查（11/11）", ""]
    fallacies=[['Simpson悖论','按kernel/seed分层，gemm与3mm不合并宣称统一性能提升。'],['生态谬误','总体错误率不推断每个提案的可修复或收益。'],
        ['Berkson选择偏差','审计全部30 runs/715提案；两个正例为指定事后案例，不估计成功概率。'],['碰撞变量偏差','等STOP长度截断是描述性条件化，非随机控制。'],
        ['忽视基率','同时给计数、全部HTTP和非控制HTTP分母。'],['均值回归','搜索冠军与独立Finalizer分列，不将事后冠军外推。'],
        ['幸存者偏差','包含失败、UNCONFIRMED、baseline冠军和提前STOP。'],['多重搜索效应','不对挑选的seed71作显著性声称。'],
        ['分析自由度','本分类为事后明确规则，JSON暴露每条分组；不冒充预注册检验。'],['相关当因果','机械映射、预算截断、固定前沿UCB均非干预实验。'],
        ['逆向因果','时间顺序有日志证明；路径差异与性能关系仍不可分离成因果比例。']]
    lines+=table(['风险','处理/限制'],fallacies)
    integrity=data['integrity']
    lines += ['',"## 只读完整性与复现",'',
        f"原始tar.gz SHA-256：`{ARCHIVE_SHA}`；读取前后均一致。",
        f"解包目录逐文件核验 `{integrity['files']}` 项、`{integrity['bytes']}` 字节，读取前后均匹配封存inventory。Inventory SHA-256：`{integrity['inventory_sha256']}`。",
        f"accepted-source.tar 中 `{len(integrity['accepted_source_files'])}` 个源文件逐字节匹配eed7d67 Git对象及当前HEAD对象；`{integrity['tracked_file_count']}` 个已跟踪本地文件读取前后哈希一致，git diff HEAD为空。没有修改G/M3/Controller、Prompt或冻结清单。",
        "没有连接云主机，没有调用LLM、编译、原生合法性、数值验对或测速；本文‘回放’仅指JSON日志与选择评分的离线算术核对。没有新实验结果。",
        f"分析脚本SHA-256：`{data['analysis_script_sha256']}`。输出仅此报告、同名JSON及 `scripts/postmortem_stage2a.py`。",'',
        "在仓库根目录复算并只读比较已生成报告：",'',"```powershell",
        'python -B m3m4-sandbox/scripts/postmortem_stage2a.py --root "C:/Users/2025111355/Downloads/CP2A-eed7d67" --archive "C:/Users/2025111355/Downloads/ComPilot-Stage2A-eed7d67-20261202/compilot-stage2a-eed7d67-20261202.tar.gz" --check',
        "```",'',"默认禁止覆盖既有报告；初次生成不加--check；仅显式--replace可覆盖这两个新增分析输出。脚本不导入任何实验模块，Git仅用于读取对象和检查差异。",'']
    return '\n'.join(lines)


if __name__ == "__main__":
    main()
