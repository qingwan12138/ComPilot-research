"""A+ fairness and the common completed-run boundary; all transports are injected."""
import json

import pytest

from phase2_g import runner
from test_stage1d_runner import Tokenizer, harness, options, record


def response(content):
    return dict(choices=[dict(finish_reason="stop", message=dict(content=content))],
                usage=dict(prompt_tokens=128, completion_tokens=12))


def test_static_initial_scope_is_present_verbatim_in_every_a_plus_message(tmp_path, harness, record):
    runtime, _ = harness
    runtime.scope_prompt = "Initial loop tree and action scope\nL0 i parent=forest shared=comp00,comp01"
    args = options(tmp_path, "A+")
    sent = []
    def send(payload):
        sent.append(payload)
        return response("<schedule>" + record["steps"][0]["action"] + "</schedule>")
    controller = runner.execute(args, runtime, Tokenizer(), send=send, round_limit=1)
    args.resume = True
    runner.execute(args, runtime, Tokenizer(), send=send, round_limit=1)
    for payload in sent:
        assert any(runtime.scope_prompt in m["content"] for m in payload["messages"])
        assert "scope_prompt" not in json.loads(payload["messages"][1]["content"].split("\n\n",1)[1])
    assert controller.request()["scope_prompt"] == runtime.scope_prompt
    seal = json.loads((args.out / "run-config.json").read_bytes())
    assert seal["request_protocol"]["initial_analysis_requests"] == 0
    assert seal["request_protocol"]["http_budget_scope"] == "optimization_only_including_retries"


@pytest.mark.parametrize("verdict", ["INVALID", "UNKNOWN"])
def test_a_plus_active_stays_at_valid_parent_until_independent_valid(tmp_path, harness, record, verdict):
    runtime, _ = harness
    prior_verify = runtime.verify
    runtime.verify = lambda built: dict(prior_verify(built), validation_status=verdict)
    args = options(tmp_path, "A+")
    ctl = runner.execute(args, runtime, Tokenizer(), round_limit=1,
        send=lambda _: response("<schedule>" + record["steps"][0]["action"] + "</schedule>"))
    assert ctl.history[0]["validation"]["validation_status"] == verdict
    assert ctl.active == ctl.root
    assert ctl.request()["active_schedule"] == []
    args.resume = True
    restored = runner.execute(args, runtime, Tokenizer(), round_limit=0,
                             send=lambda _: pytest.fail("unexpected POST"))
    assert restored.active == restored.root


def test_a_plus_active_is_not_mutated_inside_build_callback(tmp_path, harness, record, monkeypatch):
    runtime, _ = harness
    original = runner.CompleteController._consume
    def consume(self, *args):
        old_build = runtime.build
        def check_build(state):
            assert self.active == self.root, "active changed before B/V/E"
            return old_build(state)
        arguments = list(args)
        arguments[5] = check_build
        return original(self, *arguments)
    monkeypatch.setattr(runner.CompleteController, "_consume", consume)
    ctl = runner.execute(options(tmp_path, "A+"), runtime, Tokenizer(), round_limit=1,
        send=lambda _: response("<schedule>" + record["steps"][0]["action"] + "</schedule>"))
    assert ctl.history[0]["status"] == "CONFIRMED", ctl.history[0].get("error")
    assert ctl.active != ctl.root


@pytest.mark.parametrize("arm", ["A+", "A+G", "D+G"])
def test_finalizer_only_after_search_terminal_and_reports_two_speedups(tmp_path, harness, arm):
    runtime, _ = harness
    calls = []
    def finalize(controller):
        calls.append(controller.incumbent)
        return dict(status="PASS", search_incumbent_speedup=2.0, final_confirmed_speedup=1.5)
    runtime.finalize = finalize
    args = options(tmp_path, arm)
    runner.execute(args, runtime, Tokenizer(), round_limit=0)
    assert calls == []
    args.resume = True
    stop = "STOP" if arm == "A+" else '{"control":"STOP"}'
    ctl = runner.execute(args, runtime, Tokenizer(), send=lambda _: response(stop))
    assert len(calls) == 1
    assert ctl.final_result["status"] == "PASS"
    report = json.loads((args.out / "run-summary.json").read_bytes())
    assert report["search_incumbent_speedup"] == 2.0 and report["final_confirmed_speedup"] == 1.5
    markdown = (args.out/"run-summary.md").read_text(encoding="utf8")
    assert "| search_incumbent_speedup | final_confirmed_speedup |" in markdown
    assert "| 2.0 | 1.5 |" in markdown
    assert report["ledger"]["process_wall_seconds"] >= 0
    assert report["request_protocol"]["initial_analysis_requests"] == 0


def test_finalizer_failure_persists_evidence_and_raises(tmp_path, harness):
    runtime, _ = harness
    runtime.finalize = lambda _: dict(status="FAIL", final_confirmed_speedup=None, reason="invalid ELF")
    args = options(tmp_path, "A+")
    with pytest.raises(RuntimeError, match="Finalizer"):
        runner.execute(args, runtime, Tokenizer(), send=lambda _: response("STOP"))
    report = json.loads((args.out / "run-summary.json").read_bytes())
    assert report["finalization"]["status"] == "FAIL" and report["final_confirmed_speedup"] is None


def test_missing_finalizer_cannot_silently_finish(tmp_path, harness):
    runtime, _ = harness
    if hasattr(runtime, "finalize"):
        del runtime.finalize
    with pytest.raises(RuntimeError, match="Finalizer"):
        runner.execute(options(tmp_path, "A+"), runtime, Tokenizer(), send=lambda _: response("STOP"))


def test_root_certification_cost_survives_fresh_runtime_on_resume(tmp_path, harness):
    from types import SimpleNamespace
    from phase2_g.transition import PHYSICAL_COUNTERS
    runtime, _ = harness
    setup = dict(g3_binder_calls=0, native_legality_calls=7, native_prefix_replay_steps=0, state_cert_seconds=.25)
    runtime.binder = SimpleNamespace(cost_snapshot=lambda: dict(setup))
    args = options(tmp_path, "A+")
    runner.execute(args, runtime, Tokenizer(), round_limit=0)
    runtime.binder = SimpleNamespace(cost_snapshot=lambda: dict.fromkeys(PHYSICAL_COUNTERS, 0))
    args.resume = True
    runner.execute(args, runtime, Tokenizer(), round_limit=0)
    summary = json.loads((args.out/"run-summary.json").read_bytes())
    assert summary["setup_certification_costs"] == setup
    assert summary["total_certification_costs"] == setup
