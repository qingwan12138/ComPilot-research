"""Replay Stage 1A proposal parsing offline against the 45 extracted Phase 1 runs."""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sys

SANDBOX = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SANDBOX))
from phase2_stage1a import lexical


# SHA-256 of the LF-normalized Git blob from the frozen Stage 0 audit.
_AUDIT_SHA = "c50467a5f8c227e729085f110481ea90d62dc0f1d389edc9ac26728a55128ec5"
_AUDIT = (SANDBOX / "phase1-45-20261202" / "reports"
          / "phase2-stage0-rootcause-audit.json")


@lru_cache(maxsize=1)
def _load_archive():
    blob = _AUDIT.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(blob).hexdigest() != _AUDIT_SHA:
        raise ValueError("frozen audit checksum mismatch")
    audit = json.loads(blob)["lexical"]
    return {(row["run"], row["p"]): row for row in audit["rows"]}, audit["server_sha256"]



def archive_stages(result, *, run, proposal_id, server_sha256):
    """Recognize only same-server frozen evidence scoped to this exact archived reply.

    This function reuses the pinned audit of binder ownership/scope checks and native
    process receipts. It performs no native run and grants no evidence to a new reply.
    """
    stages = (result.status,)
    rows, servers = _load_archive()
    row = rows.get((run, proposal_id))
    if (result.status != "LEXICALLY_RECOVERED" or not row or servers.get(run) != server_sha256
            or row["raw"] != result.raw_response or row.get("normalized") != result.canonical_schedule
            or result.proposal.dsl != result.canonical_schedule or row.get("replay") != "vg_prefix_native_legal"):
        return stages
    prefixes = row["prefix_evidence"]
    if len(prefixes) != len(result.proposal.actions) or not all(
        prefix["status"] == "verified_prefix" and prefix["step"] == n
        and prefix["server_sha256"] == server_sha256 and prefix["indices"]
        and prefix["path"].startswith(f"runs/{run}/")
        for n, prefix in enumerate(prefixes, 1)
    ):
        return stages
    stages += ("BINDING_ACCEPTED",)
    final = row.get("native_final_process")
    if (final and final["server_sha256"] == server_sha256 and final["legality"] == 1
            and final["path"].startswith(f"runs/{run}/") and final["line"] >= 1):
        stages += ("NATIVELY_CERTIFIED",)
    return stages


def read(path):
    return json.loads(path.read_bytes())


def signature(parser, raw):
    try:
        p = parser(raw)
    except ValueError as exc:
        return (type(exc).__name__, str(exc), getattr(exc, "candidate_body", None), getattr(exc, "form", None))
    return (p.decision, p.dsl, p.form)


def negative_controls():
    action = "comp01.Parallelize(L0)"
    bodies = {
        "length_complete_looking": action, "multiple": action + "</schedule><schedule>" + action,
        "missing_fuse": "comp01.Fuse(L0)", "out_of_range": "comp01.Parallelize(L3)",
        "bad_arity": "comp01.Tile2D(L0,L1,4)", "unknown_operation": "comp01.Merge(L0)",
        "unknown_receiver": "comp91.Parallelize(L0)", "dangling": action + "+",
        "missing_receiver_after_plus": action + "+Reverse(L1)", "ellipsis": action + "...",
    }
    reasons = {}
    for name, body in bodies.items():
        finish = "length" if name == "length_complete_looking" else "stop"
        try:
            lexical.parse_reply("<schedule>" + body + "</schedule>", enabled=True,
                                finish_reason=finish, computation_ids=("comp01",))
        except lexical.LexicalError as exc:
            reasons[name] = str(exc)
        else:
            raise ValueError(f"negative control accepted: {name}")
    return reasons


def replay(runs):
    archive = SANDBOX / "phase1-45-20261202"
    manifest = read(archive / "phase1_manifest.json")
    audit = read(_AUDIT)["lexical"]
    expected = {(r["run"], r["q"]): r for r in audit["rows"]}
    records, compatibility, other_recoveries = [], [], []
    counts = defaultdict(Counter)
    for entry in manifest["runs"]:
        run, arm = entry["id"], entry["arm"]
        folder = runs / run
        ids = read(folder / "program.json")["ids"]
        server = read(folder / "backend-setup.json")["server_sha256"]
        count = counts[arm]
        count["runs"] += 1
        for stage in ("LEXICALLY_RECOVERED", "BINDING_ACCEPTED", "NATIVELY_CERTIFIED"):
            count.setdefault(stage, 0)
        # Check the submitted full schedule for each native-legal artifact,
        # independently of the model's envelope or its per-request parser status.
        receipt_name = "candidate.json" if arm == "A" else "adapter.json"
        for receipt_path in sorted(folder.glob("p[0-9][0-9][0-9]/" + receipt_name)):
            native = read(receipt_path)
            if native.get("legality") is True:
                schedule = native["proposal"]
                restored = lexical.parse_reply(schedule, enabled=True, computation_ids=ids)
                if restored.canonical_schedule != schedule:
                    raise ValueError(f"Native-legal archived schedule changed at {receipt_path}")
                count["native_legal_schedule_unchanged"] += 1
        for path in sorted(folder.glob("q[0-9][0-9][0-9].json")):
            event = read(path)
            if event["kind"] != "opt":
                continue
            choice = event["response"]["choices"][0]
            raw = choice["message"]["content"]
            original = signature(lexical.protocol.parse_reply, raw)
            disabled = signature(lambda text: lexical.parse_reply(text).proposal, raw)
            if original != disabled:
                raise ValueError(f"disabled path divergence at {run}/{path.name}")
            count["disabled_identical"] += 1
            if original[0] != "ProposalError":
                # Separate canonical DSL compatibility from intentional rejection of
                # ambiguous reply envelopes, bad targets and truncated responses.
                candidate = original[1] or "STOP"
                try:
                    canonical = lexical.parse_reply(candidate, enabled=True, computation_ids=ids)
                except lexical.LexicalError as error:
                    if str(error) not in {"unknown_comp", "parallel_level_out_of_range", "factor_out_of_range"}:
                        raise
                    count["original_dsl_invalid_target_or_factor"] += 1
                else:
                    if canonical.canonical_schedule != original[1] or canonical.status != "ORIGINAL":
                        raise ValueError(f"legal DSL changed at {run}/{path.name}")
                    count["original_valid_canonical_dsl_unchanged"] += 1
            row = expected.get((run, event["q"]))
            record = dict(run=run, arm=arm, q=event["q"], raw_response=raw)
            try:
                result = lexical.parse_reply(raw, enabled=True, computation_ids=ids,
                                             finish_reason=choice["finish_reason"])
            except lexical.LexicalError as exc:
                record.update(raw_schedule=exc.raw_schedule, canonical_schedule=None, normalization_rule="rejected",
                              reason=str(exc), stages=[])
                if original[0] != "ProposalError":
                    compatibility.append(dict(run=run, q=event["q"], reason=str(exc), dsl=original[1]))
            else:
                stages = [result.status]
                if row:
                    stages = list(archive_stages(result, run=run, proposal_id=row["p"], server_sha256=server))
                record.update(raw_schedule=result.raw_schedule, canonical_schedule=result.canonical_schedule,
                              normalization_rule=result.normalization_rule, stages=stages)
                canonical = result.canonical_schedule or "STOP"
                again = lexical.parse_reply(canonical, enabled=True, computation_ids=ids)
                if again.canonical_schedule != result.canonical_schedule:
                    raise ValueError(f"idempotence divergence at {run}/{path.name}")
                count["idempotent"] += 1
                if result.status == "ORIGINAL":
                    if original != (result.proposal.decision, result.proposal.dsl, result.proposal.form):
                        raise ValueError(f"original proposal divergence at {run}/{path.name}")
                    count["original_unchanged"] += 1
                else:
                    count["all_opt_lexically_recovered"] += 1
            if row:
                if (record["canonical_schedule"] != row.get("normalized") or raw != row["raw"]
                        or choice["finish_reason"] != row["finish_reason"]):
                    raise ValueError(f"Stage 0 corpus divergence at {run}/{path.name}")
                count["stage0_original_failed"] += 1
                for stage in record["stages"]:
                    count[stage] += 1
                record.update(proposal=row["p"], frozen_binding_outcome=row.get("replay"),
                              prefix_evidence=row.get("prefix_evidence", []),
                              native_final_process=row.get("native_final_process"))
                records.append(record)
            elif "LEXICALLY_RECOVERED" in record["stages"]:
                other_recoveries.append(record)
    if len(records) != len(expected):
        raise ValueError("incomplete Stage 0 replay")
    return dict(source_commit="7cb8e6b", audit_lf_sha256=_AUDIT_SHA,
                stage_counts_scope="Stage 0 failure slice; inclusive stages; archived same-server evidence only",
                by_arm=dict(counts), original_parser_accepted_but_strictly_rejected=compatibility,
                other_opt_recoveries=other_recoveries, negative_controls=negative_controls(), rows=records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = replay(args.runs)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report["by_arm"], indent=2))
