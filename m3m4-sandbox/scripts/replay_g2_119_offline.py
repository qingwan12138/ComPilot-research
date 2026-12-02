"""Replay the sealed 119 role-spelling proposals through the unchanged Python G2.

No network, model, native binder, compilation, validation or timing is permitted.
Only this audit's two reports may be written. --check regenerates in memory.
--replace explicitly regenerates them; --self-test uses disposable local fixtures.
Run from any directory with Python 3.11+ and the frozen code's PyYAML dependency.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile

sys.dont_write_bytecode = True
BASELINE = "62ff655f15b7ba427270fea9f510526e2b7f47d7"
EXPERIMENT = "eed7d676a7389a9d9dce68df4ed4f1096a864c33"
ARCHIVE_SHA = "cd850fa1f363dc0d8a182f53bac85a01059526a8dcd9f06444fe9a5950a03ef3"
INVENTORY_SHA = "a11bbe8f5bb1a7b8ce3eb02c0ef39679407d9c4481205fff0d0b369c85646d96"
POSTMORTEM_SHA = "5f31e253d5bd5c78596ec0835025ee3579905550c90b5afa25e2809a8e147ebd"
STAGES = {"AB": {"AB_init", "AB"}, "CD": {"CD_init", "CD"}, "E": {"E_init", "E"}}
REPORT_BASE = "m3m4-sandbox/reports/stage2a-g2-119-replay"
SCRIPT_PATH = "m3m4-sandbox/scripts/replay_g2_119_offline.py"
ALLOWED_NEW = {SCRIPT_PATH, REPORT_BASE + ".json", REPORT_BASE + ".md"}
PRIOR_AUDIT_PATHS = (
    "m3m4-sandbox/scripts/postmortem_stage2a.py",
    "m3m4-sandbox/reports/stage2a-postmortem.json",
    "m3m4-sandbox/reports/stage2a-postmortem.md",
    "m3m4-sandbox/reports/stage2a-eed7d67/aggregate_stage2a.py",
    "m3m4-sandbox/reports/stage2a-eed7d67/compilot-stage2a-eed7d67-20261202.tar.gz.sha256",
    "m3m4-sandbox/reports/stage2a-eed7d67/local-archive-verification.json",
    "m3m4-sandbox/reports/stage2a-eed7d67/stage2a-results.md",
    "m3m4-sandbox/reports/stage2a-eed7d67/stage2a-summary.json",
)
PURE_DEPENDENCIES = ("P0.5/planner/protocol.py", "P0.6-final/vg/binding.py", "P0.6-final/vg/ownership.py")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf8")).hexdigest()


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def git(repo, *args):
    # Call sites are a closed list of local, read-only git object/index queries.
    require(args[0] in {"rev-parse", "ls-files", "diff", "show"}, "non-read-only git operation")
    return subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args],
                          check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def repository_check(repo, root):
    # Pin the inputs, not the moving audit commit. Only these three audit files
    # may be dirty while regenerating; future clean audit commits are permitted.
    dirty = set(filter(None, git(repo, "diff", "HEAD", "--name-only", "-z").decode().split("\0")))
    staged = set(filter(None, git(repo, "diff", "--cached", "HEAD", "--name-only", "-z").decode().split("\0")))
    require(dirty | staged <= ALLOWED_NEW, f"non-audit worktree/index changes: {(dirty | staged) - ALLOWED_NEW}")
    untracked = set(filter(None, git(repo, "ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")))
    require(untracked <= ALLOWED_NEW, f"unexpected untracked files: {untracked - ALLOWED_NEW}")
    names = list(filter(None, git(repo, "ls-files", "-z").decode().split("\0")))
    tracked = {name: sha(repo / name) for name in names if (repo / name).is_file()}
    sources = {}

    def verify_worktree(name, payload):
        path = (repo / name).resolve()
        require(path.is_relative_to(repo.resolve()) and path.is_file(), "missing/unsafe frozen file: " + name)
        raw = path.read_bytes()
        # Compare text checkout to Git blob, allowing only Git's CRLF conversion.
        require(raw == payload or raw.replace(b"\r\n", b"\n") == payload, "frozen worktree differs: " + name)
        require(git(repo, "show", f"HEAD:{name}") == payload, "frozen HEAD blob differs: " + name)

    with tarfile.open(root / "accepted-source.tar") as archive:
        for member in archive:
            if member.isfile():
                payload = archive.extractfile(member).read()
                require(payload == git(repo, "show", f"{EXPERIMENT}:{member.name}"), member.name)
                require(payload == git(repo, "show", f"{BASELINE}:{member.name}"), member.name)
                require(member.name not in sources, "duplicate accepted source: " + member.name)
                verify_worktree(member.name, payload)
                sources[member.name] = hashlib.sha256(payload).hexdigest()
    require(len(sources) == 41, "accepted source inventory differs")
    protected = dict(sources)
    for name in (*PRIOR_AUDIT_PATHS, *PURE_DEPENDENCIES):
        payload = git(repo, "show", f"{BASELINE}:{name}")
        if name in PURE_DEPENDENCIES:
            require(payload == git(repo, "show", f"{EXPERIMENT}:{name}"), name)
        verify_worktree(name, payload)
        protected[name] = hashlib.sha256(payload).hexdigest()
    require(not set(protected) & ALLOWED_NEW, "audit outputs cannot be frozen input fingerprints")
    return tracked, sources, protected


def archive_check(root, archive):
    require(sha(root / "archive-inventory.json") == INVENTORY_SHA, "inventory fingerprint differs")
    inv = read(root / "archive-inventory.json")
    require(inv["experiment_commit"] == EXPERIMENT and inv["file_count"] == 2786, "wrong archive")
    hashes = {}
    for name, entry in inv["files"].items():
        path = (root / name).resolve()
        require(path.is_relative_to(root.resolve()), "inventory escapes root")
        require(path.stat().st_size == entry["bytes"] and sha(path) == entry["sha256"], name)
        hashes[name] = entry["sha256"]
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    require(actual == set(hashes) | {"archive-inventory.json"}, "unregistered archive files")
    require(sha(archive) == ARCHIVE_SHA, "original tar.gz fingerprint differs")
    return dict(file_count=len(hashes), total_bytes=inv["total_uncompressed_bytes"],
                inventory_sha256=INVENTORY_SHA, tar_gz_sha256=ARCHIVE_SHA, files_digest=digest(hashes))


def install_guard(outputs):
    """Enforce the analysis process boundary; no changes to imported experiment code."""
    allowed = {os.path.normcase(str(p.resolve())) for p in outputs}

    def guard(event, args):
        if event.startswith(("socket.", "subprocess.", "ctypes.", "os.exec", "os.spawn")) or event in {
                "os.system", "os.startfile", "os.fork", "os.forkpty", "pty.spawn"}:
            raise RuntimeError("offline replay forbids external execution/network: " + event)
        if event == "open":
            path, mode, flags = args
            writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
                isinstance(flags, int) and bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)))
            if writing:
                require(isinstance(path, (str, bytes, os.PathLike)) and
                        os.path.normcase(str(Path(os.fsdecode(path)).resolve())) in allowed,
                        "write outside the two new audit reports")
        if event in {"os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.link", "os.symlink",
                     "os.truncate", "os.chmod", "os.chown", "os.utime"}:
            raise RuntimeError("offline replay forbids filesystem mutation: " + event)

    sys.addaudithook(guard)
    forbidden = {"bind", "root", "__call__"}

    def profile(frame, event, arg):
        if event != "call":
            return
        mod = frame.f_globals.get("__name__", "")
        name = frame.f_code.co_name
        if (mod == "phase2_g.transition" and (name in {"apply", "_certified_tree"} or
                (name in forbidden and isinstance(frame.f_locals.get("self"), g.FrozenBinder)))):
            raise RuntimeError("offline replay forbids G3/native transition execution")
        if mod.startswith(("phase2_g.native", "tiralib", "tiramisu")):
            raise RuntimeError("offline replay forbids native runtime")

    # g is assigned before any frozen functions are called; imports are separately guarded.
    return profile


class MappingRejected(ValueError):
    pass


def map_action(dsl, roles):
    """Only replace an axis token's spelling; leave all other characters untouched."""
    match = re.fullmatch(r"(comp[0-9]+)\.([A-Za-z0-9]+)\(([^()]*)\)", dsl)
    if not match or match[2] not in g._SIGNATURES:
        raise MappingRejected("unsupported syntax/primitive is never repaired")
    receiver, op, body = match.groups()
    axes, integers = g._SIGNATURES[op]
    spans = list(re.finditer(r"[^,]+", body))
    offset = int(op == "Fuse")
    if len(body.split(",")) != axes + integers + offset or len(spans) != axes + integers + offset:
        raise MappingRejected("arity is never repaired")
    changes, replacements = [], []
    for token_span in spans[offset:offset + axes]:
        token = token_span.group().strip()
        if token.startswith("@"):
            if not any(r["id"] == token and r["receiver"] == receiver for r in roles):
                raise MappingRejected("explicit role was not issued for this state/receiver")
            continue
        level = re.fullmatch(r"L([0-9]+)", token)
        matches = [r for r in roles if r["receiver"] == receiver and
                   (r["level"] == int(level[1]) if level else r["role"] == token)]
        if len(matches) != 1:
            raise MappingRejected("missing or ambiguous receiver+level/exact role name")
        issued = matches[0]
        start = match.start(3) + token_span.start() + len(token_span.group()) - len(token_span.group().lstrip())
        end = start + len(token)
        replacements.append((start, end, issued["id"]))
        changes.append(dict(action=dsl, token=token, unique_issued_role=issued["id"],
                            receiver=receiver, level=issued["level"], role=issued["role"], span=[start, end]))
    result = dsl
    for start, end, replacement in reversed(replacements):
        result = result[:start] + replacement + result[end:]
    return result, changes


def mapper_checks():
    roles = [dict(receiver="comp00", level=0, role="i", id="@S3.comp00.i")]
    require(map_action("comp00.Unroll( L0 , 4 )", roles)[0] == "comp00.Unroll( @S3.comp00.i , 4 )", "token-only mapping")
    require(map_action("comp00.Reverse(i)", roles)[0] == "comp00.Reverse(@S3.comp00.i)", "exact-name mapping")
    require(map_action("comp00.Unroll(L0,9999999999)", roles)[0].endswith(",9999999999)"), "factors unchanged")
    require(map_action("comp00.Reverse(@S3.comp00.i)", roles)[0] == "comp00.Reverse(@S3.comp00.i)", "explicit role unchanged")
    cases = [("comp00.Reverse(@S2.comp00.i)", roles), ("comp00.Reverse(L99)", roles),
             ("comp00.Reverse(i.outer)", roles), ("comp00.Reverse(L0)", roles + roles),
             ("comp01.Reverse(@S3.comp00.i)", roles), ("comp00.Vectorize(L0)", roles),
             ("comp00.Tile2D(L0,32)", roles)]
    for dsl, table in cases:
        try:
            map_action(dsl, table)
        except MappingRejected:
            continue
        raise ValueError("negative mapping check accepted " + dsl)
    return dict(passed=11, explicit_stale_rejected=True, ambiguity_rejected=True,
                missing_level_rejected=True, parameters_and_primitives_not_repaired=True)


def schedule_key(schedule):
    # Exact ordered rendered DSL identity. No inferred comp00/comp01 native equivalence.
    return tuple(schedule)


def historical_index(ctl):
    generated, certificates = defaultdict(list), defaultdict(list)
    history = {h["round_id"]: h for h in ctl["history"]}
    for i, attempt in enumerate(ctl["tree"]["attempts"]):
        if attempt.get("proposal") is not None:
            h = history[attempt["attempt_id"]]
            generated[schedule_key(attempt["proposal"])].append(dict(
                kind="generated_complete_schedule", round=int(h["round_id"][1:]),
                pointer=f"/tree/attempts/{i}/proposal", status=h["status"],
                native_transition=(h.get("transition") or {}).get("transition_status", "UNKNOWN"),
                validation_status=(h.get("validation") or {}).get("status", "UNKNOWN"),
                measurement_status=(h.get("measurement") or {}).get("measurement_status", "UNKNOWN")))
    for node, state in ctl["states"].items():
        generated[schedule_key(state["prefix"])].append(dict(kind="issued_state", round=0 if node == "root" else int(node[1:]),
            pointer=f"/states/{node}", state_id=state["state_id"], base_state_id=state["base_state_id"], native_transition="CERTIFIED"))
    for key, cert in ctl["certificates"].items():
        state = cert["state"]
        item = dict(kind="cached_certificate", round=int(cert["source"][1:]), pointer=f"/certificates/{key}",
                    state_id=state["state_id"], base_state_id=cert["receipt"]["base_state_id"], native_transition="CERTIFIED")
        generated[schedule_key(state["prefix"])].append(item)
        certificates[schedule_key(state["prefix"])].append(item)
    # Include actual intermediate full prefixes visited by a historical native batch,
    # even when its later member failed and the transaction was rolled back.
    for i, h in enumerate(ctl["history"]):
        tr = h.get("transition") or {}
        if not tr.get("steps"):
            continue
        prefix = list(ctl["states"][h["parent_id"]]["prefix"])
        for j, step in enumerate(tr["steps"]):
            prefix.append(step["action"])
            raw = step.get("compiler_receipt") or {}
            generated[schedule_key(prefix)].append(dict(kind="native_step_complete_prefix", round=i+1,
                pointer=f"/history/{i}/transition/steps/{j}", native_transition=raw.get("status", "UNKNOWN"),
                rolled_back=tr.get("rolled_back"), input_state_id=step.get("input_state_id")))
    return generated, certificates


def stage_coverage(base, selected):
    before, added, records = set(), set(), []
    for step in base.receipt.get("steps", []):
        if ".Parallelize(" not in step["action"]:
            continue
        owners = set(step["affected_computations"])
        levels = [b["level"] for b in step["bindings"]]
        stages = {stage for stage, members in STAGES.items() if members <= owners} if levels == [0] else set()
        before.update(stages)
        records.append(dict(source="archived_receipt", action=step["action"], affected=sorted(owners),
                            levels=levels, l0_stages=sorted(stages)))
    for action, factors in selected:
        if action.op != "Parallelize":
            continue
        stages = {stage for stage, members in STAGES.items() if members <= set(action.affected)} if action.levels == (0,) else set()
        added.update(stages)
        records.append(dict(source="offline_g2_action", action=action.render(factors), affected=list(action.affected),
                            levels=list(action.levels), l0_stages=sorted(stages)))
    schedule = [*base.prefix, *(a.render(f) for a, f in selected)]
    l0_only = [s for s in schedule if re.fullmatch(r"comp[0-9]+\.Parallelize\(L0\)", s)]
    extra = [s for s in schedule if s not in l0_only]
    if len(schedule) == len(l0_only) == 3:
        shape = "exactly_three_l0_parallelize"
    elif len(l0_only) == 3 and extra and all(".Reverse(" in s for s in extra):
        shape = "three_l0_plus_reverse"
    else:
        shape = "mixed_or_repeated_operations"
    return dict(before=sorted(before), added=sorted(added), after=sorted(before | added),
                fresh_completion=len(before) < 3 and before | added == set(STAGES),
                already_complete=before == set(STAGES), witnesses=records, schedule_shape=shape,
                non_l0_operations=extra,
                interpretation="declarative certified-prefix L0 coverage plus proposed additions; no new native state")


def replay_one(e, ctl, snapshot, line, envelope_sha, generated, certs, base_states):
    i = e["round"] - 1
    h = ctl["history"][i]
    require(snapshot["history"] == ctl["history"][:i], "journal history mismatch")
    require(line == e["source"]["before_line"], "wrong pre-round snapshot")
    require(h["request"] == e["request"] and h["response"] == e["response"], "postmortem/request mismatch")
    require(h["round_id"] == e["round_id"] and h["status"] == "INVALID_SUBMISSION", "wrong original proposal")
    require(len(h["transport_receipts"]) == 1, "unexpected transport count")
    transport = h["transport_receipts"][0]
    for field in ("raw_request", "raw_response"):
        require(transport[field] == e[field] and digest(transport[field]) == e[field + "_sha256"], "raw transport mismatch")
    require(transport["response"] == h["response"], "raw parsed response mismatch")
    payload = snapshot["states"][h["parent_id"]]
    base = State.from_dict(payload)
    require(base.to_dict() == payload == ctl["states"][h["parent_id"]], "state re-issuance mismatch")
    require(base.state_id == h["parent_state_id"] == h["transition"]["base_state_id"], "full base mismatch")
    serial = snapshot["state_serials"][base.state_id]
    require(snapshot["serial_states"][str(serial)] == base.state_id, "allocator inverse mismatch")
    contract = base.prompt_contract(serial)
    require(all(h["request"][k] == v for k, v in contract.items()), "historical contract/role table mismatch")
    require(h["request"]["parent_id"] == h["parent_id"], "selected parent mismatch")
    require(snapshot["active"] == e["active_before"] and snapshot["incumbent"] == e["incumbent_before"], "active/incumbent mismatch")
    base_ref = e["run"] + ":" + base.state_id
    base_states[base_ref] = dict(state_id=base.state_id, internal_version=base.version, wire_state_id=f"S{serial}",
        wire_version=serial, base_state_id=base.base_state_id, program=base.program, prefix=list(base.prefix),
        tree=base.tree, issued_role_table=contract["SCOPE_GROUPS"], state_payload_sha256=digest(payload),
        receipt_sha256=digest(base.receipt), source_state_pointer=f"/states/{h['parent_id']}",
        source_path=e["source"]["path"])
    original = {k: v for k, v in h["response"].items() if k != "control"}
    require(h["response"]["control"] == "APPLY_DELTA", "not a delta")
    try:
        g._resolve_external(base, g.native_submission(base, serial, original))
    except g.Rejection as error:
        require(error.status == h["status"] and str(error) == h["transition"]["reason"], "original rejection not reproduced")
    else:
        raise ValueError("original proposal unexpectedly passed")
    roles = [r for group in contract["SCOPE_GROUPS"] for r in group["roles"]]
    mapped, changes = [], []
    for dsl in original["deltas"]:
        delta, edits = map_action(dsl, roles)
        mapped.append(delta)
        changes.extend(edits)
    require([{k: c[k] for k in ("action", "token", "unique_issued_role")} for c in changes]
            == e["mechanical_assessment"]["changes"], "independent mechanical mapping differs")
    result = dict(id=e["id"], run=e["run"], arm=e["arm"], kernel=e["kernel"], seed=e["seed"], round=e["round"],
        source=e["source"], raw_request=transport["raw_request"], raw_response=transport["raw_response"],
        raw_request_sha256=e["raw_request_sha256"], raw_response_sha256=e["raw_response_sha256"],
        original_request=h["request"], original_response=h["response"], original_rejection_reproduced=True,
        base_ref=base_ref, base_state_id=base.state_id, wire_serial=serial, parent_node=h["parent_id"],
        restoration=dict(journal_line=line, snapshot_sha256=envelope_sha, history_length=i,
            state_pointer=f"/snapshot/states/{h['parent_id']}", state_serials=snapshot["state_serials"],
            serial_states=snapshot["serial_states"], next_state_serial=snapshot["next_state_serial"]),
        mapping=dict(status="PASS", changes=changes), mapped_submission=dict(original, deltas=mapped),
        action_checks=[], g2=dict(status="NOT_REACHED"), batch_preconditions=dict(status="NOT_REACHED"),
        dedup=dict(status="NOT_REACHED"), three_stage=dict(status="NOT_REACHED"),
        native=dict(counterfactual_transition="UNKNOWN", performance="UNKNOWN", executed=False))
    native_request = g.native_submission(base, serial, result["mapped_submission"])
    selected = []
    for n, dsl in enumerate(native_request["deltas"]):
        try:
            action, factors = g.resolve_delta(base, dsl)
            selected.append((action, factors))
            result["action_checks"].append(dict(index=n, status="PASS", internal_delta=dsl,
                action=asdict(action), factors=list(factors), rendered=action.render(factors)))
        except g.Rejection as error:
            result["g2"] = dict(status="REJECT", code=error.status, reason=str(error), action_index=n)
            result["action_checks"].append(dict(index=n, status="REJECT", code=error.status, reason=str(error)))
            result["action_checks"].extend(dict(index=k, status="NOT_REACHED") for k in range(n+1, len(mapped)))
            break
    else:
        result["g2"] = dict(status="PASS", action_count=len(selected))
        try:
            integrated = g._resolve_external(base, native_request)
            require(integrated == selected, "integrated resolver differs from single-action replay")
            result["batch_preconditions"] = dict(status="PASS", batch=len(selected) > 1,
                scope_footprints=[dict(owners=sorted(owners), path_nodes=sorted(nodes))
                    for owners, nodes in [g._scope_footprint(base, a) for a, _ in selected]] if len(selected) > 1 else [])
        except g.Rejection as error:
            result["batch_preconditions"] = dict(status="REJECT", code=error.status, reason=str(error))
    if result["batch_preconditions"]["status"] == "PASS":
        schedule = [*base.prefix, *(a.render(f) for a, f in selected)]
        matches = generated.get(schedule_key(schedule), [])
        prior = [m for m in matches if m["round"] < e["round"]]
        exact = [m for m in certs.get(schedule_key(schedule), []) if m["base_state_id"] == base.state_id]
        result["full_schedule"] = schedule
        result["schedule_sha256"] = digest(schedule)
        result["dedup"] = dict(status="DUPLICATE" if matches else "HISTORICALLY_UNSEEN",
            prior_status="ALREADY_SEEN" if prior else "UNSEEN_AT_ROUND", matches=matches,
            prior_matches=prior, future_only=bool(matches) and not prior,
            historical_state_ids=sorted({m["state_id"] for m in matches if "state_id" in m}),
            exact_base_and_schedule_certificates=exact)
        statuses = sorted({m["native_transition"] for m in matches})
        result["native"].update(historical_schedule_statuses=statuses or ["UNKNOWN"],
            historical_schedule_native_coverage="KNOWN" if any(s in {"CERTIFIED", "CERTIFICATION_REJECTED", "ILLEGAL"}
                for s in statuses) else "UNKNOWN",
            counterfactual_transition="HISTORICAL_EXACT_CERTIFICATE" if exact else "UNKNOWN",
            counterfactual_state_id=exact[0]["state_id"] if exact else "UNKNOWN")
        if e["kernel"] == "3mm":
            result["three_stage"] = dict(status="ASSESSED", **stage_coverage(base, selected))
        else:
            result["three_stage"] = dict(status="NOT_APPLICABLE")
    require(base.to_dict() == payload, "pure replay mutated base state")
    return result


def run_replay(root, postmortem):
    events = [e for e in postmortem["evidence"]
              if e.get("mechanical_assessment", {}).get("kind") == "unique_role_spelling_only"]
    require(len(events) == len({e["id"] for e in events}) == 119, "expected exactly 119 unique proposals")
    by_run = defaultdict(dict)
    for e in events:
        by_run[e["run"]][e["round"]-1] = e
    results, bases, journals = [], {}, []
    for run, wanted in sorted(by_run.items()):
        state_path = root / "runs" / run / "controller/state.json"
        ctl = read(state_path)
        require(all(sha(state_path) == e["source"]["sha256"] for e in wanted.values()), "source state hash mismatch")
        generated, certs = historical_index(ctl)
        seen = set()
        count = 0
        with (state_path.parent / "history.jsonl").open(encoding="utf8") as stream:
            for line, text in enumerate(stream, 1):
                envelope = json.loads(text)
                snapshot = envelope["snapshot"]
                require(digest(snapshot) == envelope["sha256"], "journal seal mismatch")
                count += 1
                length = len(snapshot["history"])
                require(snapshot["history"] == ctl["history"][:length], "journal/final history disagreement")
                if length in wanted and length not in seen:
                    results.append(replay_one(wanted[length], ctl, snapshot, line, envelope["sha256"], generated, certs, bases))
                    seen.add(length)
        require(seen == set(wanted), "missing pre-round snapshot")
        journals.append(dict(run=run, seals_verified=count, selected_proposals=len(seen)))
        print(f"Restored/replayed {run}: {len(seen)} proposals; {count} journal seals verified", flush=True)
    results.sort(key=lambda r: (r["run"], r["round"]))
    groups = defaultdict(list)
    for row in results:
        if row["batch_preconditions"]["status"] == "PASS":
            groups[(row["run"], row["schedule_sha256"])].append(row["id"])
    for row in results:
        if "schedule_sha256" in row:
            row["dedup"]["same_counterfactual_schedule_proposals"] = groups[(row["run"], row["schedule_sha256"])]
    return results, bases, journals


def funnel(rows):
    passed = [r for r in rows if r["g2"]["status"] == "PASS"]
    batch = [r for r in passed if r["batch_preconditions"]["status"] == "PASS"]
    unseen = [r for r in batch if r["dedup"]["status"] == "HISTORICALLY_UNSEEN"]
    completion = [r for r in unseen if r["three_stage"].get("fresh_completion")]
    unknown = [r for r in completion if r["native"]["counterfactual_transition"] == "UNKNOWN"]
    all_completion = [r for r in batch if r["three_stage"].get("fresh_completion")]
    return dict(mapped=len(rows), g2_pass=len(passed), batch_preconditions_pass=len(batch),
        historically_unseen=len(unseen), unseen_three_stage_completion=len(completion),
        completion_native_unknown=len(unknown), duplicate=len(batch)-len(unseen),
        unseen_at_round=sum(r["dedup"]["prior_status"] == "UNSEEN_AT_ROUND" for r in batch),
        future_only_duplicate=sum(r["dedup"]["future_only"] for r in batch),
        unique_pass_schedules=len({(r["run"], r["schedule_sha256"]) for r in batch}),
        unique_unseen_schedules=len({(r["run"], r["schedule_sha256"]) for r in unseen}),
        all_three_stage_completion=len(all_completion),
        unique_unseen_three_stage_schedules=len({(r["run"], r["schedule_sha256"]) for r in completion}),
        batch_pass_native_unknown=sum(r["native"]["counterfactual_transition"] == "UNKNOWN" for r in batch),
        unseen_native_unknown=sum(r["native"]["counterfactual_transition"] == "UNKNOWN" for r in unseen),
        batch_pass_historical_native_unknown=sum(r["native"]["historical_schedule_native_coverage"] == "UNKNOWN" for r in batch))


def summarize(rows):
    rejections = Counter((layer, r[layer].get("code"), r[layer].get("reason")) for r in rows
                         for layer in ("g2", "batch_preconditions") if r[layer]["status"] == "REJECT")
    grouped = {f"{kernel}/{arm}": funnel([r for r in rows if r["kernel"] == kernel and r["arm"] == arm])
               for kernel in ("gemm", "3mm") for arm in ("A+G", "D+G")}
    return dict(funnel=funnel(rows), by_kernel_arm=grouped,
        layer_statuses={layer: dict(Counter(r[layer]["status"] for r in rows))
                        for layer in ("mapping", "g2", "batch_preconditions", "dedup", "three_stage")},
        rejection_reasons=[dict(layer=l, code=c, reason=why, count=n) for (l, c, why), n in sorted(rejections.items())],
        completion_ids=[r["id"] for r in rows if r["three_stage"].get("fresh_completion")],
        completion_schedule_shapes=dict(Counter(r["three_stage"]["schedule_shape"] for r in rows
            if r["three_stage"].get("fresh_completion"))),
        action_level_statuses=dict(Counter(a["status"] for r in rows for a in r["action_checks"])))


def markdown(data):
    s, rows = data["summary"], data["proposals"]
    f = s["funnel"]
    out = ["# Stage 2A：119 条角色写法提案的只读离线 G2 重放", "",
        f"冻结输入基线 `{BASELINE}`；原始实验 `{EXPERIMENT}`。基线标识输入版本，不要求当前 HEAD 等于该提交。"
        "仅重放封存证据；没有新模型请求、G3 调用、原生编译、数值验对或测速。", "",
        "## 六层漏斗（按提案计数，层层包含）", "",
        "| 层 | 条件 | 数量 |", "|---|---|---:|"]
    labels = [("mapped", "角色写法可唯一机械映射"), ("g2_pass", "全部单动作 G2 通过（含作用域、结构、参数前置条件）"),
        ("batch_preconditions_pass", "完整冻结解析器通过，含批次独立性"), ("historically_unseen", "同一 run 全历史未见的完整有序 DSL 调度"),
        ("unseen_three_stage_completion", "上一层中可补齐 3mm 三阶段 L0 声明前缀"),
        ("completion_native_unknown", "上一层的原生状态/性能仍为 UNKNOWN")]
    for i, (key, label) in enumerate(labels, 1):
        out.append(f"| {i} | {label} | {f[key]} |")
    out += ["", "冻结 `resolve_delta` 将作用域与单动作结构/参数检查放在同一路径中，不能声称存在额外独立的‘仅作用域’通过率。"
            "第三层重新调用原版 `_resolve_external`，进一步执行 `_scope_footprint` / `_independent`；单动作前置条件已计入第二层。拒绝后下游记 NOT_REACHED。", "",
        "| 工作负载/实验臂 | 可映射 | G2 | 批次/前置条件 | 历史未见 | 三阶段补齐 | 补齐原生 UNKNOWN |",
        "|---|---:|---:|---:|---:|---:|---:|"]
    for group, values in s["by_kernel_arm"].items():
        out.append("| " + group + " | " + " | ".join(str(values[key]) for key, _ in labels) + " |")
    out += ["", "## 拒收原因与真实检查顺序", "", "| 检查层 | 拒收码 | 原因原文 | 条数 |", "|---|---|---|---:|"]
    for r in s["rejection_reasons"]:
        out.append(f"| {r['layer']} | {r['code']} | {r['reason']} | {r['count']} |")
    out += ["", f"逐动作结果（后续未到达不伪造通过）：`{canonical(s['action_level_statuses'])}`。", "",
        "## 去重、时间边界与 UNKNOWN", "",
        f"通过完整 G2 的 {f['batch_preconditions_pass']} 条中，{f['duplicate']} 条与本 run 历史生成调度相同；"
        f"{f['historically_unseen']} 条全历史未见，折合 {f['unique_unseen_schedules']} 个不同的 (run, 完整调度)。"
        f"全部通过项去除反事实提案间重复后为 {f['unique_pass_schedules']} 个调度。",
        f"若只看提案当时已有历史，未见数为 {f['unseen_at_round']}；其中 {f['future_only_duplicate']} 条仅与未来日志重复。"
        "未来匹配只用于封存归档去重，绝不作为当时已知证据。", "",
        "身份口径是有序、完整、由冻结 Action.render 生成的 DSL，包含继承前缀。历史索引覆盖 tree.attempts.proposal、"
        "已签发 states、certificates 和真实原生批次已访问的中间完整前缀；不把原来在 G2 拒绝的模型文本当作已生成候选。"
        "不会把 comp00/comp01 等可能等价的接收者、动作重排或重复 Parallelize 擅自合并成原生等价调度。"
        "所以‘未见’指精确 DSL 身份未见，不代表语义创新或可获性能收益。", "",
        f"反事实原生转换 UNKNOWN：全部通过项 {f['batch_pass_native_unknown']}/{f['batch_preconditions_pass']}，"
        f"历史未见项 {f['unseen_native_unknown']}/{f['historically_unseen']}；"
        f"即便仅问完整调度是否存在历史原生结论，仍有 {f['batch_pass_historical_native_unknown']} 条 UNKNOWN。"
        "JSON 分开记录 historical_schedule_statuses、历史 state_id、相同 base+schedule 的证书与 counterfactual_transition。"
        "历史证书和回执不能冒充本次离线生成了新状态。所有反事实性能均为 UNKNOWN；不推测加速比。", "",
        "## 3mm 三阶段 L0 补齐机会", "",
        f"所有完整 G2 通过项中有 {f['all_three_stage_completion']} 条从不足三阶段补齐到三阶段；"
        f"其中 {f['unseen_three_stage_completion']} 条历史未见，折合 {f['unique_unseen_three_stage_schedules']} 个不同调度。",
        "这 10 条不能全部解读成干净的三次并行调度：按完整操作序列逐条分类，"
        f"仅三次 L0 Parallelize 为 {s['completion_schedule_shapes'].get('exactly_three_l0_parallelize', 0)} 条，"
        f"三次 L0 加 Reverse 为 {s['completion_schedule_shapes'].get('three_l0_plus_reverse', 0)} 条，"
        f"其余混有 L1 并行、重复操作或 Tile/Unroll 的为 {s['completion_schedule_shapes'].get('mixed_or_repeated_operations', 0)} 条。"
        "后者只算声明前缀覆盖机会，不声称保留了三个原生有效 L0 并行循环。",
        "AB/CD/E 的历史覆盖来自认证回执 affected_computations 与 bindings.level；新增覆盖来自冻结 G2 Action.affected/levels。"
        "按 AB_init+AB、CD_init+CD、E_init+E 三组原生所有者核对，允许对应 comp00/01、comp02/03、comp04/05 的真实共享作用域。"
        "这里只确认 L0 并行操作的完整前缀机会；既有 L1 并行、其他变换及后续原生合法性仍可能影响结果。", "",
        "| 提案 | 基状态 | 原有 L0 | 新增 L0 | 历史去重 | 原生状态 |", "|---|---|---|---|---|---|"]
    for r in rows:
        if r["three_stage"].get("fresh_completion"):
            t = r["three_stage"]
            out.append(f"| {r['id']} | S{r['wire_serial']} / {r['parent_node']} | {','.join(t['before']) or '无'} | "
                       f"{','.join(t['added'])} | {r['dedup']['status']} | {r['native']['counterfactual_transition']} |")
    out += ["", "十条机会的完整操作序列如下；没有删除任何继承操作或批次成员。", "",
            "| 提案 | 完整调度 |", "|---|---|"]
    for r in rows:
        if r["three_stage"].get("fresh_completion"):
            out.append(f"| {r['id']} | `{' + '.join(r['full_schedule'])}` |")
    for wanted in ("12-3mm-MEDIUM-s11-A+G:r17", "02-3mm-MEDIUM-s37-A+G:r13"):
        r = next(r for r in rows if r["id"] == wanted)
        b = data["base_states"][r["base_ref"]]
        out += ["", f"### 指定案例：{wanted}", "",
            f"精确基状态 `{r['base_state_id']}`，轮前 journal 第 {r['restoration']['journal_line']} 行；"
            f"公开编号 S{r['wire_serial']}，内部 version={b['internal_version']}（两者不能混用）。",
            f"继承前缀：`{' + '.join(b['prefix']) or '(root)'}`。",
            f"原始回复：`{canonical(r['original_response'])}`。",
            f"仅替换角色后的增量：`{' + '.join(r['mapped_submission']['deltas'])}`。",
            f"G2={r['g2']['status']}，批次/前置条件={r['batch_preconditions']['status']}；"
            f"去重={r['dedup']['status']}；原生状态={r['native']['counterfactual_transition']}，性能 UNKNOWN。"]
    out += ["", "## 精确恢复与安全边界", "",
        "每条从原始 history.jsonl 的轮前 snapshot 恢复被选父节点，校验封印 SHA-256、完整历史、State.from_dict 的"
        "状态身份、原始 parent_state_id、双向短 ID 分配表、当轮完整 prompt_contract（含角色表与循环树）。"
        "119 条原始 INVALID_SUBMISSION 均用冻结 G2 原样复现后才机械映射。D+G 使用被选父节点，不以 active 或最终 incumbent 替代。", "",
        "机械映射仅处理轴参数位置的裸 L<n> 或精确同名裸角色，要求当轮 receiver+level/精确名称唯一；"
        "保留现有显式 @role 并核对其确实已签发。旧状态、跨 receiver、缺层级、歧义、未知原语和错误元数均不补救。"
        "替换仅改 token 字节范围，参数、批次顺序、成员及其他空白保持原样。"
        "内置 11 项检查覆盖旧角色、歧义、层级缺失、因素不变、跨 receiver 等边界。", "",
        "只导入已核验的纯 Python G2 路径；vg.py 对冻结 binding/ownership 的 Python 函数做 AST 装载，未装载原生运行时。"
        "审计钩子拒绝网络、子进程、动态原生库和非报告写入；调用监视器拒绝 Engine.apply、FrozenBinder、_certified_tree。"
        "Git 只读核验在导入前完成，无远程命令。", "",
        "## 完整性与复现", "",
        f"原始 tar.gz SHA-256：`{ARCHIVE_SHA}`。",
        f"inventory SHA-256：`{INVENTORY_SHA}`。",
        f"输入 postmortem JSON SHA-256：`{POSTMORTEM_SHA}`。",
        f"归档前后全量 {data['integrity']['archive_before']['file_count']} 文件散列一致；"
        f"{len(data['integrity']['protected_input_sha256'])} 个固定输入文件核验通过："
        "41 个 accepted-source 文件、8 个前序审计文件和 3 个纯 Python 依赖。"
        "accepted-source 与依赖核对 eed7d67/62ff655 的 Git blob，前序审计文件核对 62ff655；"
        "当前 HEAD 中的对应 blob 和实际工作区内容也必须相符（文本允许 Git 的 CRLF 换行转换）。"
        "运行前后仍核验所有已跟踪文件的实际字节，但不把会随审计提交变化的文件集合或报告自身哈希写入报告。", "",
        "Stage 2B.0 修复了 HEAD 锁死、已跟踪报告自引用和本地绝对路径进入产物的问题。"
        "仅本脚本与两份输出报告允许修改；旧 postmortem、冻结实现和原始归档保持不变。"
        "未触发 Stage 2B.1。", "",
        "```powershell", "python -B m3m4-sandbox/scripts/replay_g2_119_offline.py --replace",
        "python -B m3m4-sandbox/scripts/replay_g2_119_offline.py --check",
        "python -B m3m4-sandbox/scripts/replay_g2_119_offline.py --root ./moved/evidence --archive ./moved/sealed.tar.gz --check",
        "python -B m3m4-sandbox/scripts/replay_g2_119_offline.py --self-test", "```", "",
        "默认输入位置相对于仓库上级目录；也可显式传 --root / --archive。输出仅登记相对证据路径、"
        "逻辑输入参数名和指纹，不保存运行机器的实际路径或当前 HEAD。"
        "路径搬迁、压缩包重命名或新增审计提交不改变报告字节。"
        "已有报告默认拒绝覆盖；--replace 显式更新两份报告，--check 只在内存重算并比较字节。", "",
        "## 119 条逐提案审计索引", "",
        "JSON proposals 保存每条原始请求/回复、原始文件指针/散列、轮前 journal 行号/封印、完整 ID、角色替换、"
        "逐动作 G2 判定、批次判定、历史匹配及 UNKNOWN；base_states 保存复原循环树与已签发角色表，"
        "完整 native receipt 通过归档路径/指针与散列引用。", "",
        "| 提案 | 基状态 | G2 | 批次/前置条件 | 去重 | 三阶段补齐 |", "|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['id']} | S{r['wire_serial']} / {r['parent_node']} | {r['g2'].get('code', r['g2']['status'])} | "
                   f"{r['batch_preconditions'].get('code', r['batch_preconditions']['status'])} | {r['dedup']['status']} | "
                   f"{'是' if r['three_stage'].get('fresh_completion') else '—'} |")
    return "\n".join(out) + "\n"


def regression_tests():
    """Local regression fixtures only; never edit the real frozen checkout/archive."""
    import io
    import tempfile
    import unittest
    from unittest.mock import patch

    class ReproducibilityTests(unittest.TestCase):
        def setUp(self):
            self.temp = tempfile.TemporaryDirectory(prefix="compilot-stage2b0-")
            self.folder = Path(self.temp.name).resolve()
            require(self.folder.is_relative_to(Path(tempfile.gettempdir()).resolve()), "unsafe temporary directory")
            self.addCleanup(self.temp.cleanup)
            self.repo, self.root = self.folder / "repo", self.folder / "archive"
            self.repo.mkdir()
            self.root.mkdir()
            self.native_names = [f"core/source{i:02}.py" for i in range(41)]
            self.prior = "reports/prior.md"
            for name in [*self.native_names, self.prior]:
                path = self.repo / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((name + "\n").encode())
            self.git("init", "-q")
            self.git("config", "core.autocrlf", "false")
            self.git("config", "user.name", "Offline fixture")
            self.git("config", "user.email", "offline@example.invalid")
            self.git("config", "commit.gpgsign", "false")
            self.git("add", ".")
            self.git("commit", "-qm", "frozen fixture")
            self.baseline = self.git("rev-parse", "HEAD").decode().strip()
            self.pack()
            self.audit_commit("audit-one.txt")
            self.constants = patch.dict(globals(), dict(BASELINE=self.baseline, EXPERIMENT=self.baseline,
                PRIOR_AUDIT_PATHS=(self.prior,), PURE_DEPENDENCIES=()))
            self.constants.start()
            self.addCleanup(self.constants.stop)

        def git(self, *args):
            return subprocess.run(["git", "-C", str(self.repo), *args], check=True,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout

        def pack(self, corrupt=False):
            with tarfile.open(self.root / "accepted-source.tar", "w") as archive:
                for i, name in enumerate(self.native_names):
                    payload = (self.repo / name).read_bytes()
                    if corrupt and i == 0:
                        payload += b"changed\n"
                    item = tarfile.TarInfo(name)
                    item.size = len(payload)
                    archive.addfile(item, io.BytesIO(payload))

        def audit_commit(self, name):
            (self.repo / name).write_text("audit only\n", encoding="utf8")
            self.git("add", name)
            self.git("commit", "-qm", name)

        def test_later_audit_commits_keep_frozen_fingerprints_stable(self):
            try:
                first = repository_check(self.repo, self.root)
                self.audit_commit("audit-two.txt")
                second = repository_check(self.repo, self.root)
            except ValueError as error:
                self.fail("unchanged frozen inputs rejected at later audit HEAD: " + str(error))
            self.assertEqual(first[1:], second[1:])
            self.assertNotEqual(first[0], second[0])  # tracked guard is runtime-only

        def test_dirty_audit_outputs_are_permitted_without_entering_input_fingerprints(self):
            for name in ALLOWED_NEW:
                path = self.repo / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("audit output\n", encoding="utf8")
            self.git("add", ".")
            self.git("commit", "-qm", "audit files")
            (self.repo / (REPORT_BASE + ".json")).write_text("regenerated output\n", encoding="utf8")
            try:
                checked = repository_check(self.repo, self.root)
            except ValueError as error:
                self.fail("authorized audit edits rejected: " + str(error))
            for fingerprint_map in checked[1:]:
                self.assertFalse(set(fingerprint_map) & ALLOWED_NEW)

        def test_uncommitted_core_change_is_rejected(self):
            (self.repo / self.native_names[0]).write_text("changed\n", encoding="utf8")
            with self.assertRaises(ValueError):
                repository_check(self.repo, self.root)

        def test_committed_core_change_is_rejected(self):
            (self.repo / self.native_names[0]).write_text("changed\n", encoding="utf8")
            self.git("add", ".")
            self.git("commit", "-qm", "bad core change")
            with self.assertRaises(ValueError):
                repository_check(self.repo, self.root)

        def test_prior_audit_change_is_rejected(self):
            (self.repo / self.prior).write_text("changed\n", encoding="utf8")
            self.git("add", ".")
            self.git("commit", "-qm", "bad prior report change")
            with self.assertRaises(ValueError):
                repository_check(self.repo, self.root)

        def test_modified_source_tar_is_rejected(self):
            self.pack(corrupt=True)
            with self.assertRaises(ValueError):
                repository_check(self.repo, self.root)

        def test_missing_core_file_is_rejected(self):
            (self.repo / self.native_names[0]).unlink()
            with self.assertRaises(ValueError):
                repository_check(self.repo, self.root)

    class ReportTests(unittest.TestCase):
        def test_report_has_no_host_absolute_paths(self):
            repo = Path(__file__).resolve().parents[2]
            pattern = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:[\\/]|/(?:Users|home|root|tmp)/")

            def strings(value):
                if isinstance(value, dict):
                    for item in value.values():
                        yield from strings(item)
                elif isinstance(value, list):
                    for item in value:
                        yield from strings(item)
                elif isinstance(value, str):
                    yield value

            # Inspect decoded values: the JSON spelling 'nest:\\n' is not a T: drive.
            self.assertIsNotNone(pattern.search("C:/example/evidence"))
            self.assertIsNotNone(pattern.search("C:\\example\\evidence"))
            self.assertIsNone(pattern.search("Annotated loop nest:\nfor(...)"))
            for suffix in (".json", ".md"):
                content = (repo / (REPORT_BASE + suffix)).read_text(encoding="utf8")
                for value in strings(json.loads(content) if suffix == ".json" else content):
                    self.assertIsNone(pattern.search(value))

        def test_report_fingerprints_exclude_mutable_tracked_set(self):
            repo = Path(__file__).resolve().parents[2]
            data = read(repo / (REPORT_BASE + ".json"))
            self.assertNotIn("tracked_files_digest", data["integrity"])
            self.assertNotIn("tracked_files_checked", data["integrity"])
            self.assertNotIn("checkout_commit", data)

    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(cls)
                               for cls in (ReproducibilityTests, ReportTests))
    return unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    repo = Path(__file__).resolve().parents[2]
    parser.add_argument("--root", type=Path, default=repo.parent / "CP2A-eed7d67")
    parser.add_argument("--archive", type=Path, default=repo.parent / "ComPilot-Stage2A-eed7d67-20261202" / "compilot-stage2a-eed7d67-20261202.tar.gz")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="compare deterministic reports without writing")
    mode.add_argument("--replace", action="store_true", help="explicitly regenerate only the two audit reports")
    mode.add_argument("--self-test", action="store_true", help="run local audit regression fixtures only")
    args = parser.parse_args()
    if args.self_test:
        raise SystemExit(0 if regression_tests() else 1)
    outputs = [repo / (REPORT_BASE + suffix) for suffix in (".json", ".md")]
    if not args.check and not args.replace:
        require(not any(p.exists() for p in outputs), "report exists; use --check or explicit --replace")
    tracked, sources, protected = repository_check(repo, args.root)
    profile = install_guard([] if args.check else outputs)
    print("Verifying all sealed archive files before replay", flush=True)
    archive_before = archive_check(args.root, args.archive)
    postmortem_path = repo / "m3m4-sandbox/reports/stage2a-postmortem.json"
    require(sha(postmortem_path) == POSTMORTEM_SHA, "postmortem changed")
    sys.path.insert(0, str(repo / "m3m4-sandbox"))
    global State, g
    from phase2_g.state import State
    from phase2_g import transition as g
    sys.setprofile(profile)
    checks = mapper_checks()
    rows, bases, journals = run_replay(args.root, read(postmortem_path))
    sys.setprofile(None)
    summary = summarize(rows)
    require(summary["funnel"]["mapped"] == 119, "incomplete replay")
    require(summary["funnel"]["unseen_native_unknown"] == summary["funnel"]["historically_unseen"], "unseen native result invented")
    print("Verifying sealed archive and tracked files again", flush=True)
    archive_after = archive_check(args.root, args.archive)
    require(archive_before == archive_after, "archive changed")
    require(tracked == {name: sha(repo / name) for name in tracked}, "tracked files changed")
    data = dict(schema="compilot-stage2a-g2-119-offline-v2", frozen_input_baseline_commit=BASELINE, experiment_commit=EXPERIMENT,
        script_sha256=sha(Path(__file__)), input_locations=dict(
            root=dict(argument="--root", relative_path=".", inventory="archive-inventory.json", sha256=INVENTORY_SHA),
            archive=dict(argument="--archive", sha256=ARCHIVE_SHA),
            postmortem=dict(relative_to="repository", relative_path="m3m4-sandbox/reports/stage2a-postmortem.json", sha256=POSTMORTEM_SHA)),
        postmortem_sha256=POSTMORTEM_SHA, execution_mode="OFFLINE_PYTHON_G2_ONLY",
        prohibited_operations_executed=dict(network=0, model_requests=0, native_binder=0, native_compilation=0, validation=0, timing=0),
        methodology=dict(g2="frozen resolve_delta: scope + structure + parameters", batch="frozen _resolve_external / _scope_footprint / _independent",
            dedup="same-run exact ordered rendered DSL, all sealed history; prior-only count separate",
            native="UNKNOWN unless exact historical evidence; no counterfactual performance inference",
            funnel="proposal counts; six nested layers; native UNKNOWN side counts cover all G2-pass/unseen proposals"),
        integrity=dict(archive_before=archive_before, archive_after=archive_after,
            protected_input_sha256=protected, protected_inputs_digest=digest(protected),
            tracked_files_unchanged=True, accepted_source_sha256=sources,
            archive_unchanged=True, mapper_self_checks=checks, journal_checks=journals),
        summary=summary, base_states=bases, proposals=rows)
    texts = [json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", markdown(data)]
    for path, content in zip(outputs, texts):
        payload = content.encode("utf8")
        if args.check:
            require(path.read_bytes() == payload, "report differs: " + str(path))
        else:
            with path.open("wb" if args.replace else "xb") as stream:
                stream.write(payload)
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    print("PASS: reports byte-identical" if args.check else "PASS: wrote only the two audit reports", flush=True)


if __name__ == "__main__":
    main()
