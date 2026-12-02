import json
from types import SimpleNamespace
import pytest
from phase2_g import messages
from test_stage1bc_controller import driver


def test_common_domain_and_disjoint_protocols():
    b = messages.read_bdouble()
    context = "for(int i=0;i<n;i++) x[i] += 1;"
    arms = {arm: messages.make_messages(arm,context,{"foo":"bar"},b) for arm in ("A+","A+G","D+G")}
    for turns in arms.values():
        assert turns[0]["content"].startswith(messages.split_domain(b) + "\n")
        assert turns[1]["content"].count(context) == 1
        assert json.loads(turns[1]["content"].split("\n\n",1)[1]) == {"foo":"bar"}
        assert "x86-64-linux-avx-large_buffers-sse41" in turns[0]["content"]
    assert "<schedule>" in arms["A+"][0]["content"]
    assert "<schedule>" not in str(arms["A+G"])
    assert "RESET_ROOT" not in str(arms["D+G"])


@pytest.mark.parametrize("content", [
    '{"control":"STOP","control":"STOP"}', '{"control":"RESET_ROOT"}',
    '{"control":"APPLY_DELTA","base_state_id":"a","deltas":[]}',
    '{"control":"STOP"} trailing', '{"control":"STOP","actions":[]}',
    '{"control":"APPLY_DELTA","base_state_id":"s","state_version":true,"deltas":["x"]}',
])
def test_strict_json_rejects(content):
    with pytest.raises(ValueError):
        messages.parse_g_reply(content,"D+G")


def test_one_fence():
    assert messages.parse_g_reply(chr(96)*3+'json\n{"control":"STOP"}\n'+chr(96)*3,"D+G") == {"control":"STOP"}


def test_pre_native_rejection_returns_exact_previous_action_to_stateless_model(driver):
    make, _, _ = driver
    c = make("A+G")
    rejected = "comp01.Parallelize(@S0.comp01.j)"
    c.history.append(dict(parent_state_id=c.states[c.root].state_id, status="STALE_ROLE",
                          response=dict(control="APPLY_DELTA", deltas=[rejected]),
                          transition=dict(rolled_back=True, reason="unknown role", steps=[])))
    assert c.request()["last_outcome"]["rejected_deltas"] == [rejected]
    assert c.history[-1]["response"]["deltas"] == [rejected]


def test_unknown_wire_role_feedback_names_rejected_id_and_current_receiver_roles():
    from test_stage1bc_state import issued
    from phase2_g.transition import native_submission, Rejection
    state = issued()
    request = dict(base_state_id="S0", state_version=0,
                   deltas=["comp00.Parallelize(@S0.comp00.missing)"])
    with pytest.raises(Rejection) as error:
        native_submission(state, 0, request)
    assert error.value.status == "STALE_ROLE"
    assert "@S0.comp00.missing" in str(error.value)
    assert "@S0.comp00.i" in str(error.value)
    assert "@S0.comp01.i" not in str(error.value)


def test_grounded_response_header_copies_current_state_and_integer_version():
    from test_stage1bc_state import issued
    for serial in (0, 3, 17):
        request = issued().prompt_contract(serial)
        assert request["response"]["base_state_id"] == request["state_id"]
        assert type(request["response"]["state_version"]) is int
        assert request["response"]["state_version"] == request["state_version"]


def test_grounded_prompt_demonstrates_complete_json_and_receiver_role_syntax():
    for arm in ("A+G", "D+G"):
        prompt = messages.make_messages(arm, "toy program", {}, messages.read_bdouble())[0]["content"]
        examples = [json.loads(line.removeprefix("Toy output: ")) for line in prompt.splitlines()
                    if line.startswith("Toy output: ")]
        assert len(examples) >= 3
        for example in examples:
            assert messages.parse_g_reply(json.dumps(example), arm) == example
            if example["control"] == "APPLY_DELTA":
                assert type(example["state_version"]) is int
                for action in example["deltas"]:
                    assert action.startswith("comp91.")
                    assert "@" + example["base_state_id"] + ".comp91." in action
        assert "Do not increment state_version" in prompt
        assert "Do not echo the input state" in prompt
        assert "numeric level must be 0 or 1" in prompt
        assert "Shared ownership itself does not forbid a single action" in prompt
        assert messages.REQUEST_PROTOCOL["grounded_prompt_revision"] == "short-role-syntax-v3-scope"


def test_controller_window_refusal_is_durable_and_costs_no_post(driver):
    make, _, _ = driver
    c = make("D+G")
    client = messages.WindowedPost(arm=c.mode,program="x",bdouble=messages.read_bdouble(),
        tokenizer=SimpleNamespace(apply_chat_template=lambda *a,**k:[0]*25),base_url="http://127.0.0.1/v1",
        model="p0-qwen",seed=11,max_model_len=30,reserved_output_tokens=6,
        send=lambda payload:pytest.fail("must not POST"))
    with pytest.raises(messages.WindowExceeded):
        c.run_round(client,engine=None,build=None,measure=None,verify=None)
    assert json.loads((c.directory/"window_failure.json").read_bytes())["input_tokens"] == 25
    assert c.ledger["http_post"] == 0
    assert json.loads((c.directory/"transport.json").read_bytes())["status"] != "POST_STARTED"


def test_noisy_feedback_discloses_raw_ms_and_never_confirms(driver):
    make,run,f=driver
    c=make("A+G")
    run(c,"APPLY_DELTA", f.noisy)
    req=c.request()
    for evidence in (req["active_state"]["performance"],req["last_outcome"]["performance"]):
        assert evidence["status"] == "UNCONFIRMED (noise_flagged)"
        assert evidence["baseline_ms"] == 4 and evidence["candidate_ms"] == 3
        assert "speedup" not in evidence
    assert req["incumbent_state"]["node_id"] == "root"


def test_confirmed_prompt_uses_paired_speedup_and_separate_ms_medians(driver):
    make, run, fixture = driver
    controller = make("A+G")
    measurement = dict(fixture.confirmed, paired_blocks=[[10,2],[7,7],[12,3]])
    run(controller, "APPLY_DELTA", measurement)
    req = controller.request()
    for record in (req["active_state"], req["incumbent_state"], req["last_outcome"]):
        assert record["performance"] == dict(status="CONFIRMED", baseline_ms=10,
                                             candidate_ms=3, speedup=4)


def test_only_model_feedback_is_bounded(driver):
    make, _, _ = driver
    c = make("A+G")
    detail = "diagnostic"*500
    c.history.append(dict(parent_state_id=c.states[c.root].state_id,status="SCOPE_CONFLICT",
                          transition=dict(rolled_back=True,reason=detail,
                                          steps=[dict(action="comp01.Tile2D",compiler_receipt=dict(reason=detail))])))
    last = c.request()["last_outcome"]
    assert last["reason"].endswith("…") and len(last["reason"]) == 240
    assert last["native_reason"] == last["reason"]
    assert c.history[-1]["transition"]["reason"] == detail


@pytest.mark.parametrize(("reason","content","status"), [
    ("length",'{"control":"STOP"}',"TRUNCATED"),
    ("stop",'{"control":"RESET_ROOT"}',"PARSE_FAILED"),
    ("stop",'{"control":"STOP"}',"OK"),
])
def test_window_exact_boundary_and_raw_responses(reason, content, status):
    post = messages.WindowedPost(arm="D+G", program="program", bdouble=messages.read_bdouble(),
        tokenizer=SimpleNamespace(apply_chat_template=lambda *a,**k: [0]*20), base_url="http://127.0.0.1/v1",
        model="p0-qwen", seed=11, max_model_len=30, reserved_output_tokens=10,
        send=lambda payload: dict(id="archived-id", choices=[dict(finish_reason=reason,message=dict(content=content))],
                                  usage=dict(prompt_tokens=20,completion_tokens=5)))
    prepared = post.prepare({},post_index=4)
    result = post.send_prepared(prepared)
    assert prepared["payload"]["seed"] == 15
    assert result["status"] == status and result["input_tokens"] == 20 and result["output_tokens"] == 5
    assert result["raw_response"]["choices"][0]["message"]["content"] == content
    assert result["response"] == ({"control":"STOP"} if status=="OK" else None)
