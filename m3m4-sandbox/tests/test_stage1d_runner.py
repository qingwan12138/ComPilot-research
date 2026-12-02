"""End-to-end Stage 1D tests using an injected tokenizer, HTTP server and native worker."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from phase2_g.runner import execute, parser
from m3_search.controller import Config
from m3_search.state import SearchNode
import test_stage1a_cache as cache_fixtures
from phase2_g.transition import Engine
from phase2_stage1a.evidence import extracted_runs
from scripts.verify_phase2_stage1bc import components
from test_stage1bc_transition import base, prefix


class Tokenizer:
    def apply_chat_template(self, messages, **options):
        return list(range(128))


@pytest.fixture(scope="module")
def record(tmp_path_factory):
    archive = Path(__file__).resolve().parents[1]/"phase1-45-20261202/phase1-45runs-evidence.tar"
    with extracted_runs(archive,tmp_path_factory.mktemp("3mm"),{"3mm-MEDIUM-s11-D"}) as (runs,_):
        return json.loads((runs/"3mm-MEDIUM-s11-D/p015/vg.json").read_bytes())


@pytest.fixture
def harness(record):
    fixture = cache_fixtures.CacheTests()
    fixture.setUp()
    root = base(record,0)
    node = SearchNode("root", None, 0, "w", [], [], {}, {}, {}, "root")
    counts = dict(native=0, build=0, verify=0, measure=0)

    def certified(proposal):
        actions = [a.render() for a in proposal.actions]
        count = len(actions)
        assert actions == [s["action"] for s in record["steps"][:count]]
        counts["native"] += count
        proof = prefix(record,count)
        proof["skeleton_shape"] = [a.structure() for a in proposal.actions]
        return type(root).issued(root.program, 1, proof["steps"][-1]["after"], proof,
                                 prefix=tuple(actions), base_state_id=root.state_id)

    def counted(key, value):
        def call(*args):
            counts[key] += 1
            return value
        return call

    def native(state,dsl):
        count = len(state.prefix)
        assert dsl == record["steps"][count]["action"]
        counts["native"] += 1
        return prefix(record,count+1)

    runtime = SimpleNamespace(root_state=root,root_node=node,scope=fixture.scope,
        config=Config(run_id="run",seed=11,budget_limit=5),baseline=None,
        program_description="3mm annotated loop nest",computation_ids=tuple(root.tree),
        scope_prompt="Initial loop tree and action scope\nMock initial scope from frozen fixture",
        finalize=lambda c: dict(status="PASS", evidence_kind="MOCK", search_incumbent_speedup=1., final_confirmed_speedup=1.),
        engine=Engine(native),certify_complete=certified,
        build=counted("build",fixture.art),verify=counted("verify",fixture.valid),
        measure=counted("measure",fixture.confirmed))
    yield runtime, counts
    fixture.doCleanups()


def options(tmp_path, arm):
    return parser().parse_args(["--arm",arm,"--kernel","gemm","--seed","11","--out",str(tmp_path/"run"),
                                "--budget-limit","5","--tokenizer",str(tmp_path),"--run-id","run"])


@pytest.mark.parametrize("arm",["A+","A+G","D+G"])
def test_five_posts_with_resume_and_physical_receipts(tmp_path, harness, record, arm):
    runtime, counts = harness
    args = options(tmp_path, arm)
    posts = []

    def send(payload):
        req = json.loads(payload["messages"][1]["content"].split("\n\n",1)[1])
        if arm != "A+":
            import re
            assert "program" not in req and "parent_state_id" not in req
            assert not re.search(r"[a-f0-9]{64}", json.dumps(req))
            assert req["state_id"] == f"S{req['state_version']}"
        posts.append(payload)
        number = len(posts)
        if number == 5:
            content = "STOP" if arm == "A+" else '{"control":"STOP"}'
        elif arm == "A+":
            count = 1 if number == 1 else 2
            dsl = "+".join(s["action"] for s in record["steps"][:count])
            content = "invalid syntax" if number == 3 else "<schedule>"+dsl+"</schedule>"
        else:
            step = record["steps"][len(req["active_prefix"])]
            comp,op,refs,other,factors = components(step["action"])
            roles = [r for group in req["SCOPE_GROUPS"] for r in group["roles"]]
            axes = [next(r["id"] for r in roles if r["receiver"]==comp and
                         r["computation"]==b["comp"] and r["level"]==b["level"])
                    for b in step["bindings"][:len(refs)]]
            args_dsl = ([other] if other else []) + axes + list(map(str,factors))
            delta = f"{comp}.{op}({','.join(args_dsl)})"
            content = json.dumps(dict(control="APPLY_DELTA",
                base_state_id="stale" if number==3 else req["state_id"],
                state_version=req["state_version"],deltas=[delta]))
        return dict(choices=[dict(finish_reason="stop",message=dict(content=content))],
                    usage=dict(prompt_tokens=128,completion_tokens=12))

    for index in range(5):
        args.resume = index > 0
        controller = execute(args,runtime,Tokenizer(),send=send,round_limit=1)
        row = controller.history[-1]
        if index in (0,1,3):
            assert row["status"] == "CONFIRMED", (row["status"], row.get("error"), row.get("transition"))
        elif index == 2:
            assert row["ledger_delta"]["atomic_native_check"] == 0
            if arm == "A+":
                assert row["status"] == "LEXICALLY_REJECTED"
            else:
                assert row["status"] == "STALE_STATE" and row["transition"]["rolled_back"]
        else:
            assert row["status"] == "STOP"
    assert len(posts) == controller.ledger["http_post"] == 5
    assert controller.ledger["input_tokens"] == 640
    assert controller.request() is None
    assert all(r["transport_receipts"][0]["raw_request"] for r in controller.history)
    assert counts["build"] == controller.ledger["B"]
    assert counts["native"] == controller.ledger["atomic_native_check"]
    assert counts["verify"] == counts["measure"] == 1
    if arm == "A+":
        assert counts["native"] == 3 and counts["build"] == 2
        again = controller.history[3]
        assert again["certificate_source"] == "r2"
        assert again["request"]["active_schedule"] == [s["action"] for s in record["steps"][:2]]


def test_ambiguous_post_cannot_be_reissued(tmp_path,harness):
    runtime,_ = harness
    args = options(tmp_path,"A+")
    def die(payload):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        execute(args,runtime,Tokenizer(),send=die)
    args.resume = True
    with pytest.raises(ValueError,match="ambiguous"):
        execute(args,runtime,Tokenizer(),send=lambda p:pytest.fail("second physical POST"))

def test_run_settings_cannot_drift_between_posts(tmp_path,harness):
    runtime,_ = harness
    args = options(tmp_path,"A+")
    execute(args,runtime,Tokenizer(),send=lambda p:pytest.fail("unexpected POST"),round_limit=0)
    args.resume = True
    args.temperature = .2
    with pytest.raises(ValueError, match="frozen run configuration"):
        execute(args,runtime,Tokenizer(),send=lambda p:pytest.fail("POST after drift"))


def test_token_window_blocks_without_any_post_or_ledger_charge(tmp_path,harness):
    from phase2_g.messages import WindowExceeded
    from m3_search.state import recover
    args = options(tmp_path,"A+")
    args.max_model_len = 639
    with pytest.raises(WindowExceeded):
        execute(args,harness[0],Tokenizer(),send=lambda p:pytest.fail("POST on window failure"))
    assert recover(args.out/"controller")["ledger"]["http_post"] == 0
    record = json.loads((args.out/"controller"/"window_failure.json").read_bytes())
    assert "639" in json.dumps(record) and "512" in json.dumps(record)


def test_cli_size_and_frozen_output_preflight(tmp_path):
    from phase2_g.runner import _check_output
    repo = Path(__file__).resolve().parents[1]
    args = parser().parse_args(["--arm","A+G","--kernel","3mm","--size","LARGE","--seed","11",
        "--out",str(repo/"pilot-c9i-multiseed"/"would-create-stage1d"),"--tokenizer",str(tmp_path/"tok")])
    assert args.size == "LARGE" and args.base_url == "http://127.0.0.1:17604/v1"
    with pytest.raises(ValueError,match="frozen"):
        _check_output(args)
    assert not args.out.exists()
    args.out = tmp_path/"separate-new-run"
    assert _check_output(args) == args.out.resolve() and not args.out.exists()
    args.out.mkdir()
    (args.out/"unrelated.txt").write_text("existing")
    with pytest.raises(ValueError,match="empty"):
        _check_output(args)

def test_normal_cli_entry_point_uses_one_transport_and_native_runtime(tmp_path,harness,monkeypatch,capsys):
    from contextlib import nullcontext, contextmanager
    from phase2_g import messages,native_runner,runner
    from io import BytesIO
    runtime,_ = harness
    calls = []
    tokenizer_dir = tmp_path/"tok"
    tokenizer_dir.mkdir()
    endpoint = options(tmp_path,"A+").base_url
    revision = options(tmp_path,"A+").revision

    def endpoint_open(url,timeout):
        assert url == endpoint+"/models"
        data = {"data":[dict(id="p0-qwen",root="/models/"+revision,max_model_len=8192)]}
        return BytesIO(json.dumps(data).encode())

    def emit_stop(_,payload):
        calls.append(payload)
        return dict(choices=[dict(finish_reason="stop",message=dict(content="STOP"))],
                    usage=dict(prompt_tokens=128,completion_tokens=1))

    monkeypatch.setattr(runner,"build_opener",lambda *_:SimpleNamespace(open=endpoint_open))
    monkeypatch.setattr(runner,"_verify_tokenizer",lambda args:None)
    monkeypatch.setattr(runner,"_exclusive_native_run",lambda path:nullcontext())
    monkeypatch.setattr(messages,"load_tokenizer",lambda path:Tokenizer())
    monkeypatch.setattr(messages.WindowedPost,"_http",emit_stop)
    wall_clock = [0.]
    @contextmanager
    def opened(args):
        try:
            yield runtime
        finally:
            wall_clock[0] += 4.  # NativeBackend.close scratch cleanup belongs to process wall time.
    monkeypatch.setattr(runner.time,"monotonic",lambda:wall_clock[0])
    monkeypatch.setattr(native_runner,"open_native",opened)
    argv = ["--arm","A+","--seed","11","--kernel","3mm","--size","LARGE","--out",str(tmp_path/"run"),
            "--tokenizer",str(tokenizer_dir),"--budget-limit","5","--run-id","run"]
    runner.main(argv)
    result = json.loads(capsys.readouterr().out)
    assert result["ledger"]["process_wall_seconds"] >= 4.
    assert result["rounds"] == result["ledger"]["http_post"] == len(calls) == 1
    runner.main([*argv,"--resume"])
    resumed = json.loads(capsys.readouterr().out)
    assert resumed["ledger"].pop("process_wall_seconds") >= result["ledger"].pop("process_wall_seconds")
    assert resumed == result
    assert len(calls) == 1
@pytest.mark.parametrize("custom",[False,True])
def test_standalone_launcher_resolves_sibling_or_custom_frozen_snapshot(tmp_path,custom):
    import os
    import shutil
    import subprocess
    import sys
    repo = Path(__file__).resolve().parents[1]
    sandbox = tmp_path/"stage"/"m3m4-sandbox"
    frozen = tmp_path/"external"/"snapshot" if custom else sandbox.parent/"feasibility-v1.1"
    for directory in ("m3_search","m4_static","phase2_stage1a","phase2_g"):
        shutil.copytree(repo/directory,sandbox/directory,ignore=shutil.ignore_patterns("__pycache__"))
    for rel in ("P0.5/planner/protocol.py","P0.6-final/vg/binding.py","P0.6-final/vg/ownership.py"):
        target = frozen/rel
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(repo.parent/rel,target)
    script = sandbox/"scripts"/"run_phase2_stage1d.py"
    script.parent.mkdir(parents=True)
    shutil.copyfile(repo/"scripts"/script.name,script)
    flags = ["--snapshot",str(frozen)] if custom else []
    env = dict(os.environ)
    env.pop("PHASE2_FROZEN_ROOT",None)
    result = subprocess.run([sys.executable,"-B",str(script),*flags,"--help"],cwd=tmp_path,
                            env=env,capture_output=True,text=True,timeout=60)
    assert result.returncode == 0,result.stderr
    assert "--reserved-output-tokens" in result.stdout

def test_tokenizer_digest_comes_from_selected_snapshot(tmp_path):
    import hashlib
    from phase2_g.runner import _verify_tokenizer
    args = options(tmp_path,"A+")
    args.snapshot = tmp_path/"external-snapshot"
    (args.snapshot/"configs").mkdir(parents=True)
    digests = {}
    for name in ("tokenizer.json","tokenizer_config.json","vocab.json","merges.txt"):
        raw = name.encode()
        (args.tokenizer/name).write_bytes(raw)
        digests[name] = hashlib.sha256(raw).hexdigest()
    (args.snapshot/"configs"/"model_profile.yaml").write_text(json.dumps(
        dict(revision=args.revision,weight_sha256=digests)))
    _verify_tokenizer(args)
    (args.tokenizer/"merges.txt").write_text("changed")
    with pytest.raises(ValueError,match="merges.txt"):
        _verify_tokenizer(args)


def test_native_cache_guard_installed_on_fresh_and_resumed_controller(tmp_path,harness):
    runtime,_ = harness
    args = options(tmp_path,"A+")
    guards = []
    def guard(cache):
        wrapped = SimpleNamespace(attempt=cache.attempt)
        guards.append(wrapped)
        return wrapped
    runtime.guard_cache = guard
    for resumed in (False,True):
        args.resume = resumed
        controller = execute(args,runtime,Tokenizer(),round_limit=0)
        assert guards and controller.cache is guards[-1]
    assert len(guards) == 2


def test_branch_state_numbers_survive_revisit_and_resume(tmp_path,harness):
    from copy import deepcopy
    from phase2_g.controller import GroundedController
    from phase2_g.state import State
    from m3_search.state import recover
    rt,_ = harness
    ctl = execute(options(tmp_path,"A+G"),rt,Tokenizer(),send=lambda _:pytest.fail("unexpected POST"),round_limit=0)
    root = rt.root_state
    assert ctl.request()["state_id"] == "S0"
    siblings = [State.issued(root.program,1,root.tree,dict(root.receipt["calls"][0],test_id=i),
                             base_state_id=root.state_id) for i in (1,2)]
    for i,s in enumerate(siblings, 1):
        node = deepcopy(ctl.tree.nodes[ctl.root])
        node.node_id, node.parent_id, node.depth = f"r{i}",ctl.root,1
        ctl.tree.nodes[node.node_id] = node
        ctl.states[node.node_id] = s
        ctl.history.append(dict(round_id=node.node_id,status="CONFIRMED",parent_state_id=root.state_id,
                                child_state_id=s.state_id,transition=dict(new_state_id=s.state_id)))
    ctl.active="r2"
    req=ctl.request()
    assert req["state_id"]=="S2" and req["state_version"]==2
    assert req["active_state"]["state_id"]=="S2" and req["incumbent_state"]["state_id"]=="S0"
    assert req["last_outcome"]["new_state_id"]=="S2" and req["last_outcome"]["base_state_id"]=="S0"
    assert not any(s.state_id in json.dumps(req) for s in [root,*siblings])
    ctl.active="r1"
    left=ctl.request()
    assert left["state_id"]=="S1" and left["state_version"]==1
    stale=left["SCOPE_GROUPS"][0]["roles"][0]
    from phase2_g.transition import Rejection, native_submission
    with pytest.raises(Rejection):
        native_submission(siblings[1],2,dict(base_state_id="S2",state_version=2,
                          deltas=[f"{stale['receiver']}.Parallelize({stale['id']})"]))
    ctl._save()
    snap=recover(ctl.directory)
    assert snap["states"]["r2"]["state_digest"] == siblings[1].state_id.removeprefix("state-")
    restored=GroundedController.resume(ctl.directory)
    assert restored.request()==left
    axis=req["SCOPE_GROUPS"][0]["roles"][0]
    for bad_id, role, status in [("S2",stale["id"],"STALE_STATE"),
                                 ("S1",axis["id"],"STALE_ROLE"),
                                 ("S1","@v1.comp00.invented","STALE_ROLE")]:
        row=restored.step(dict(control="APPLY_DELTA",base_state_id=bad_id,state_version=1,
                          deltas=[f"comp00.Reverse({role})"]),engine=None,build=None,verify=None,measure=None)
        assert row["status"]==status and row["transition"]["rolled_back"]
        assert row["parent_state_id"]==siblings[0].state_id and row["child_id"] is None
        assert row["ledger_delta"]["atomic_native_check"]==0 and restored.active=="r1"
