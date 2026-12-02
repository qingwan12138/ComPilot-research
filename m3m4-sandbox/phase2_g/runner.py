"""One checkpointed Stage 1D entry point for complete schedules and grounded deltas."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict
import hashlib
import json
import math
import os
import time
import yaml
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

from m3_search.selector import paired_reward
from m3_search.state import canonical, fingerprint
from phase2_stage1a.lexical import LexicalError, parse_reply, protocol
from .controller import GroundedController, bounded_error, performance
from .vg import ROOT as FROZEN_VG
from .messages import REQUEST_PROTOCOL
from .transition import PHYSICAL_COUNTERS, physical_cost_snapshot


def complete_context(state):
    """Frozen linear planner's visible computation levels and role spellings."""
    return {cid: {name: dict(levels={f'L{node["level"]}': "@" + node["role"] if node["role"] else "?"
                                    for node in spec["levels"]}, uncertainty=spec.get("uncertainty"))
                  for name,spec in block.items()} for cid,block in state.tree.items()}


class CompleteController(GroundedController):
    """The frozen linear comparator proposes a complete schedule from the root each round."""
    modes = ("A+",)

    def request(self):
        parent = self._parent()
        if parent is None:
            return None
        state = self.states[parent.node_id]
        last = self.history[-1] if self.history else {}
        return dict(parent_id=parent.node_id, scope_prompt=self.runtime.scope_prompt,
                    active_schedule=list(state.prefix),
                    active_skeleton=parent.skeleton_key if state.prefix else None,
                    active_tree=complete_context(state), recent_results=[
                        [r.get("canonical_schedule"), r["status"],
                         performance(r.get("measurement") or {}, self.config.min_paired_blocks,
                                     r.get("measurement_status"))]
                        for r in self.history[-10:]],
                    last_feedback=bounded_error(last.get("feedback", last.get("error", last.get("status", "Initial tree shown above.")))))

    def _consume(self, row, attempt, base, parent, engine, build, verify, measure, bind_node):
        text = row["response"]
        if text is None:
            row["status"] = row["transport_receipts"][-1]["status"]
            return
        try:
            parsed = parse_reply(text, enabled=True, computation_ids=self.runtime.computation_ids)
        except LexicalError as exc:
            row.update(status="LEXICALLY_REJECTED", feedback=str(exc), raw_schedule=exc.raw_schedule)
            return
        proposal = parsed.proposal
        row.update(lexical_status=parsed.status, normalization_rule=parsed.normalization_rule,
                   raw_schedule=parsed.raw_schedule, canonical_schedule=proposal.dsl)
        if proposal.decision == "STOP":
            row.update(control="STOP", status="STOP")
            self.stopped = True
            return
        delta = row["ledger_delta"]
        schedule = [a.render() for a in proposal.actions]
        delta.update(independent_schedule_attempt=1, atomic_action_attempt=len(schedule))
        row["candidate_origin"] = "complete_schedule"
        attempt.proposal = schedule
        current = protocol.parse_reply("<schedule>" + "+".join(base.prefix) + "</schedule>") if base.prefix else None
        try:
            decision = protocol.validate_decision(proposal, current)
        except protocol.ProposalError as exc:
            row.update(status="DECISION_REJECTED", feedback=str(exc))
            return
        row.update(control=decision)
        identity = fingerprint(schedule)
        saved = self.certificates.get(identity)
        if saved:
            row["certificate_source"] = saved["source"]
            state = type(base).from_dict(saved["state"])
        else:
            try:
                state = self.runtime.certify_complete(proposal)
            except ValueError as exc:
                receipt = getattr(exc, "receipt", None)
                if receipt is None:
                    raise
                delta["atomic_native_check"] = len(receipt["steps"])
                row.update(status=receipt["status"], feedback=str(exc), transition=receipt)
                return
            if list(state.prefix) != schedule:
                raise ValueError("full-schedule certificate differs from proposal")
            delta["atomic_native_check"] = len(state.receipt["steps"])
            self.certificates[identity] = dict(source=attempt.attempt_id, state=state.to_dict())
        skeleton = fingerprint(state.receipt["skeleton_shape"])
        if decision == "TUNE_PARAMETERS" and parent.skeleton_key != skeleton:
            row.update(status="DECISION_REJECTED", feedback="Rebinding changed the active skeleton lineage.")
            return
        row.update(child_state_id=state.state_id, transition=state.receipt)
        delta["certified_transition"] = 1
        child = deepcopy(self.runtime.root_node)
        child.node_id, child.parent_id, child.depth = attempt.attempt_id, parent.node_id, parent.depth+1
        child.active_schedule, child.raw_schedule, child.skeleton_key = schedule, schedule, skeleton
        parent.children.append(child.node_id)
        row["child_id"] = attempt.child_id = child.node_id
        self.states[child.node_id], self.tree.nodes[child.node_id] = state, child

        def counted(counter, callback, *args):
            delta[counter] += 1
            return callback(*args)

        result = self.cache.attempt(attempt.attempt_id, parent.node_id, schedule,
            lambda: counted("B", build, state), lambda b: counted("V", verify, b),
            lambda b,v: counted("E", measure, b, v))
        delta.update(result.ledger_delta)
        row.update(status=result.status, cache_source=result.cache_source,
                   validation=result.validation, measurement=result.measurement,
                   measurement_status=result.measurement_status, noisy_sources=list(result.noisy_sources))
        if result.build:
            child.artifact_key = result.build.key.artifact.digest
            row["measurement_key"] = child.measurement_key = result.build.key.digest
        if result.validation:
            child.validation_status = result.validation.get("validation_status")
            child.validation_ref = result.validation.get("validation_ref")
        if (child.validation_status == "VALID" and result.status not in
                ("ARTIFACT_UNAVAILABLE", "INVALID_VALIDATION_RECEIPT")):
            self.active = child.node_id
        child.measurement_status = result.measurement_status
        if result.measurement:
            for key in ("measurement_ref","paired_blocks","noise_flagged"):
                if key in result.measurement:
                    setattr(child,key,result.measurement[key])
            child.reward = paired_reward(result.measurement, self.config.min_paired_blocks)
        if child.reward is not None and child.reward > (self.tree.nodes[self.incumbent].reward or 0):
            self.incumbent = child.node_id


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arm", required=True, choices=("A+","A+G","D+G"))
    p.add_argument("--kernel", required=True)
    p.add_argument("--size", default="MEDIUM", choices=("MEDIUM","LARGE"))
    p.add_argument("--seed", required=True, type=int)
    p.add_argument("--out","--output", type=Path, required=True)
    p.add_argument("--run-id", help="defaults to the absolute output path")
    p.add_argument("--budget-axis", choices=("T","E","H"), default="T")
    p.add_argument("--budget-limit", type=float, default=30.)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--snapshot", type=Path, help="provisioned frozen feasibility-v1.1 tree")
    p.add_argument("--pilot", type=Path, help="provisioned frozen pilot tree")
    p.add_argument("--base-url", default="http://127.0.0.1:17604/v1")
    p.add_argument("--model", default="p0-qwen")
    p.add_argument("--revision", default="c03e6d358207e414f1eca0bb1891e29f1db0e242")
    p.add_argument("--tokenizer", type=Path, required=True, help="local model tokenizer directory")
    p.add_argument("--max-model-len", type=int, default=8192)
    p.add_argument("--reserved-output-tokens", type=int, default=512)
    p.add_argument("--temperature", type=float, default=1.)
    p.add_argument("--top-p", type=float, default=1.)
    p.add_argument("--timeout", type=float, default=120)
    return p


def _sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def _seal(args, runtime, bdouble, tokenizer):
    folder = Path(__file__).resolve().parent
    settings = {key:str(v.resolve()) if isinstance(v,Path) else v for key,v in vars(args).items()
                if key != "resume"}
    tokenizer_files = {p.name:_sha(p) for p in sorted(args.tokenizer.iterdir())
                       if p.is_file() and (p.name.startswith(("tokenizer","vocab","merges","special_tokens",
                       "added_tokens","chat_template","sentencepiece")) or p.suffix in (".jinja",".model"))}
    return dict(version=1, settings=settings, scope=asdict(runtime.scope), config=asdict(runtime.config),
                request_protocol=REQUEST_PROTOCOL,
                initial_scope_sha256=fingerprint(getattr(runtime,"scope_prompt",None)),
                root_state=runtime.root_state.state_id, program_sha256=fingerprint(runtime.program_description),
                computation_ids=list(runtime.computation_ids), bdouble_sha256=hashlib.sha256(bdouble.encode()).hexdigest(),
                tokenizer_type=type(tokenizer).__qualname__, tokenizer_files=tokenizer_files,
                chat_template_sha256=fingerprint(getattr(tokenizer,"chat_template",None)),
                interfaces={p.name:_sha(p) for p in folder.glob("*.py")})


def execute(args, runtime, tokenizer, *, send=None, round_limit=None, process_started=None):
    """Drive all arms through the same transport and physical-operation journal."""
    from .messages import WindowedPost, read_bdouble
    started = time.monotonic() if process_started is None else process_started
    bdouble = read_bdouble()
    args.out.mkdir(parents=True, exist_ok=True)
    manifest = args.out / "run-config.json"
    seal = _seal(args,runtime,bdouble,tokenizer)
    run_dir = args.out / "controller"
    setup_file = args.out / "setup-costs.json"
    cls = CompleteController if args.arm == "A+" else GroundedController
    if args.resume:
        if json.loads(manifest.read_bytes()) != seal:
            raise ValueError("frozen run configuration, prompt, tokenizer or native contract changed")
        controller = cls.resume(run_dir, state_loader=type(runtime.root_state).from_dict)
        if (controller.mode != args.arm or controller.config != runtime.config
                or controller.scope != runtime.scope or controller.states[controller.root] != runtime.root_state):
            raise ValueError("checkpoint differs from frozen native runtime")
        setup_envelope = json.loads(setup_file.read_bytes())
        if (setup_envelope.get("sha256") != fingerprint(setup_envelope.get("payload"))
                or setup_envelope["payload"].get("scope") != asdict(runtime.scope)):
            raise ValueError("root certification cost record differs from run contract")
        setup_costs = setup_envelope["payload"]["costs"]
    else:
        with manifest.open("x",encoding="utf8") as stream:
            stream.write(canonical(seal))
            stream.flush()
            os.fsync(stream.fileno())
        controller = cls(args.arm,runtime.root_node,runtime.root_state,runtime.scope,runtime.config,
                         run_dir,baseline=runtime.baseline)
        setup_costs = physical_cost_snapshot(getattr(runtime,"binder",None))
        setup_payload = dict(scope=asdict(runtime.scope), costs=setup_costs)
        _write_json(setup_file,dict(payload=setup_payload,sha256=fingerprint(setup_payload)))
    if args.arm == "A+":
        controller.runtime = runtime
    post = WindowedPost(arm=args.arm,program=runtime.program_description,bdouble=bdouble,
        tokenizer=tokenizer, base_url=args.base_url,model=args.model,seed=args.seed,
        max_model_len=args.max_model_len,reserved_output_tokens=args.reserved_output_tokens,
        temperature=args.temperature,top_p=args.top_p,timeout=args.timeout,send=send)
    guard_cache = getattr(runtime,"guard_cache",None)
    if guard_cache is not None:
        controller.cache = guard_cache(controller.cache)
    audit_evidence = getattr(runtime,"audit_evidence",None)
    if audit_evidence is not None:
        audit_evidence(controller)
    rounds = 0
    controller.final_result = None
    terminal = False
    try:
        while (round_limit is None or rounds < round_limit) and controller.request() is not None:
            controller.run_round(post, engine=runtime.engine, build=runtime.build, verify=runtime.verify,
                                 measure=runtime.measure,bind_node=getattr(runtime,"bind_node",None))
            if audit_evidence is not None:
                audit_evidence(controller)
            rounds += 1
        terminal = controller.request() is None
        if terminal:
            try:
                finalize = getattr(runtime,"finalize",None)
                if not callable(finalize):
                    raise RuntimeError("missing independent Finalizer adapter")
                controller.final_result = finalize(controller)
                if (not isinstance(controller.final_result,dict)
                        or controller.final_result.get("status") != "PASS"):
                    raise RuntimeError("independent confirmation did not PASS")
            except Exception as exc:
                if not isinstance(controller.final_result,dict):
                    controller.final_result = dict(status="FAIL", reason=str(exc), final_confirmed_speedup=None)
                raise RuntimeError("Finalizer failed: " + str(exc)) from exc
    finally:
        # Sum actual process lifetimes across restarts; offline time between processes is excluded.
        controller._process_accounted_until = time.monotonic()
        controller.ledger["process_wall_seconds"] = controller.ledger.get("process_wall_seconds",0) + max(0,controller._process_accounted_until-started)
        # A pending physical transaction must retain the last completed-round checkpoint.
        if not (controller.directory/"in-flight.json").exists():
            controller._save()
        final = controller.final_result or {}
        summary = dict(arm=controller.mode, rounds=len(controller.history), ledger=controller.ledger,
                       setup_certification_costs=setup_costs,
                       total_certification_costs={key:setup_costs[key]+controller.ledger[key] for key in PHYSICAL_COUNTERS},
                       incumbent=controller.incumbent, checkpoint=str(controller.directory),
                       search_finished=terminal, request_protocol=REQUEST_PROTOCOL,
                       search_incumbent_speedup=final.get("search_incumbent_speedup",
                           math.exp(controller.tree.nodes[controller.incumbent].reward or 0)),
                       final_confirmed_speedup=final.get("final_confirmed_speedup"), finalization=controller.final_result)
        _write_run_summary(args.out, summary)
    return controller


def _write_json(path, payload):
    temporary = path.with_suffix(".tmp")
    with temporary.open("w",encoding="utf8") as stream:
        stream.write(canonical(payload))
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary,path)


def _write_run_summary(directory, summary):
    _write_json(directory/"run-summary.json", summary)
    final = summary.get("finalization") or {}
    confirmed = summary.get("final_confirmed_speedup")
    lines = ["# Phase 2 run summary", "", f"Arm: {summary['arm']}; rounds: {summary['rounds']}; "
             f"Finalizer: {final.get('status', 'PENDING')}", "",
             "| search_incumbent_speedup | final_confirmed_speedup |",
             "|---:|---:|", f"| {summary['search_incumbent_speedup']} | {confirmed if confirmed is not None else 'UNCONFIRMED'} |", "",
             "Independent initial analysis requests: 0. All HTTP budget is for optimization, including retries.", "",
             "| Physical metric | Count / seconds |", "|---|---:|"]
    lines += [f"| {key} | {value} |" for key,value in summary["ledger"].items()]
    path = directory/"run-summary.md"
    temporary = path.with_suffix(".tmp")
    temporary.write_text("\n".join(lines)+"\n",encoding="utf8")
    os.replace(temporary,path)


@contextmanager
def _exclusive_native_run(directory):
    import fcntl  # Native worker runs on Linux.
    directory.mkdir(parents=True,exist_ok=True)
    with (directory/"runner.lock").open("a+b") as handle:
        fcntl.flock(handle,fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def _verify_tokenizer(args):
    profile_path = args.snapshot/"configs/model_profile.yaml"
    with profile_path.open(encoding="utf8") as src:
        profile = yaml.safe_load(src)
    if args.revision != profile["revision"]:
        raise ValueError("model revision differs from frozen tokenizer profile")
    for filename in ("tokenizer.json","tokenizer_config.json","vocab.json","merges.txt"):
        if _sha(args.tokenizer/filename) != profile["weight_sha256"][filename]:
            raise ValueError("local tokenizer differs from frozen revision: "+filename)


def _verify_service(args):
    endpoint = urlsplit(args.base_url)
    if (endpoint.scheme != "http" or endpoint.hostname not in ("127.0.0.1","localhost","::1")
            or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment):
        raise ValueError("the frozen model service must use loopback HTTP")
    with build_opener(ProxyHandler({})).open(args.base_url.rstrip("/")+"/models", timeout=args.timeout) as response:
        models = json.load(response)["data"]
    matches = [m for m in models if m["id"] == args.model]
    if len(matches) != 1 or matches[0].get("max_model_len") != args.max_model_len:
        raise ValueError("declared model or context window differs from local serving metadata")
    if Path(matches[0].get("root") or "").name != args.revision:
        raise ValueError("served model revision differs from declared local snapshot")


def _check_output(args):
    repo = Path(__file__).resolve().parents[1]
    out = args.out.resolve()
    protected = [args.pilot or repo/"pilot-c9i-multiseed", args.snapshot or repo.parent/"feasibility-v1.1",
                 args.tokenizer, repo/"pilot-c9i-multiseed", repo/"phase1-45-20261202", repo/"reports",
                 repo/"m3_search", repo/"m4_static", repo/"phase2_stage1a", repo/"phase2_g", repo/"tests",
                 repo/"docs", repo/"scripts"]
    protected.extend(repo.parent/name for name in ("P0.5","P0.6-final","P0.6.1","configs","analyses",
                     "decisions","docs","evidence","GateA-followup","observed","runs",".git"))
    if any(out.is_relative_to(p.resolve()) for p in protected):
        raise ValueError("output overlaps a frozen input, archive, or source directory")
    if args.resume:
        if not (out/"run-config.json").is_file():
            raise ValueError("resume requires a Stage 1D run manifest")
    elif out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("fresh output must be absent or empty")
    return out


def main(argv=None):
    process_started = time.monotonic()
    from .messages import load_tokenizer
    from .native_runner import open_native
    args = parser().parse_args(argv)
    loaded_snapshot = FROZEN_VG.parents[1]
    args.snapshot = (args.snapshot or loaded_snapshot).resolve(strict=True)
    if args.snapshot != loaded_snapshot:
        raise ValueError("launch scripts/run_phase2_stage1d.py to select a different frozen snapshot")
    args.context_cap = args.max_model_len
    args.run_id = args.run_id or str(args.out.resolve())
    if (not math.isfinite(args.budget_limit) or args.budget_limit <= 0 or
        (args.budget_axis != "H" and not args.budget_limit.is_integer())):
        raise ValueError("require a positive budget and integral POST/evaluation limit")
    args.out = _check_output(args)
    _verify_tokenizer(args)
    tokenizer = load_tokenizer(args.tokenizer)
    _verify_service(args)
    with _exclusive_native_run(args.out), open_native(args) as runtime:
        controller = execute(args,runtime,tokenizer,process_started=process_started)
    # Include native worker shutdown and scratch cleanup, which occur on context exit.
    controller.ledger["process_wall_seconds"] += max(0,time.monotonic()-controller._process_accounted_until)
    controller._save()
    summary = json.loads((args.out/"run-summary.json").read_bytes())
    summary["ledger"] = controller.ledger
    _write_run_summary(args.out,summary)
    print((args.out/"run-summary.json").read_text(encoding="utf8"))
