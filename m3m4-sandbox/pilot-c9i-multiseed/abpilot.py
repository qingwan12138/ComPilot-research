"""Billable request ledger and P1 B-prime pilot on the ECS native backend."""
import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
FROZEN = HERE.parent.parent / "feasibility-v1.1"
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE/"deps")]
CAP = 30
SEED = int(os.environ["PILOT_SEED"])
if SEED not in (11, 23):
    raise ValueError("PILOT_SEED must be 11 or 23")


def save(path, data):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    tmp.replace(path)


class BudgetExhausted(RuntimeError):
    pass


class Planner:
    def __init__(self, kernel, condition, outdir, resume=False):
        self.run = Path(outdir).resolve()
        self.run.relative_to(HERE)
        self.run.mkdir(parents=True, exist_ok=True)
        if not resume and list(self.run.glob("q*.intent.json")):
            raise RuntimeError("run already has HTTP intents; refusing to resample")
        self.resume = resume
        self.kernel, self.condition = kernel, condition
        self.T = self.opt = 0
        self.events = []
        self.system = (FROZEN/"P0.6.1/interface/Bprime.txt").read_text()
        (self.run/"system-prompt.txt").write_bytes((FROZEN/"P0.6.1/interface/Bprime.txt").read_bytes())
        os.environ.update(BASE_URL="http://127.0.0.1:17604/v1", LLM_ID="p0-qwen")

    def ask(self, user_text, kind="opt"):
        import nativepilot
        from semantics import request_model
        from protocol import post
        if kind == "opt":
            self.opt += 1
        seq = self.opt if kind == "opt" else 0
        logical_id = f"{self.kernel}/{kind}/{seq}"
        def next_id():
            if self.T >= CAP:
                raise BudgetExhausted("30 billable requests reached")
            self.T += 1
            return self.T
        replay_event = None
        sending = False
        recorded_error = None
        self.last_failure = None
        def send(payload):
            nonlocal replay_event, sending, recorded_error
            replay_event = None
            receipt_path = self.run/f"q{self.T:03}.json"
            intent_path = self.run/f"q{self.T:03}.intent.json"
            if intent_path.exists() or receipt_path.exists():
                if not self.resume or not intent_path.is_file() or not receipt_path.is_file():
                    raise RuntimeError(f"Unresolved HTTP intent or missing partner at q{self.T}: manual reconciliation required")
                intent = json.loads(intent_path.read_text())
                old = json.loads(receipt_path.read_text())
                if any(x.get("logical_id")!=logical_id or x.get("request")!=payload or x.get("q")!=self.T for x in (intent,old)):
                    raise RuntimeError(f"Stored request mismatch at q{self.T}")
                replay_event = old
                if old.get("error"):
                    recorded_error = old["error"]
                    raise RuntimeError("Archived HTTP failure: "+old["error"])
                return old["http_status"],old["response_headers"],old["response"]
            save(self.run/f"q{self.T:03}.intent.json",
                 dict(q=self.T, logical_id=logical_id, started_unix=time.time(), request=payload))
            sending = True
            return post(payload)
        def persist(event):
            if replay_event is not None:
                self.events.append({k:v for k,v in replay_event.items() if k not in ("request","response","response_headers")})
                return
            if (self.run/f"q{self.T:03}.json").exists() or (event.get("error") and "manual reconciliation required" in event["error"]):
                return
            event["finished_unix"] = time.time()
            save(self.run/f"q{self.T:03}.json", event)
            meta = {k:v for k,v in event.items() if k not in ("request","response","response_headers")}
            self.events.append(meta)
            with (self.run/"http.jsonl").open("a") as fd:
                fd.write(json.dumps(meta) + "\n")
        messages = [dict(role="system",content=self.system), dict(role="user",content=user_text)]
        try:
            return request_model(messages,kind,SEED+seq,send,persist,next_id,logical_id=logical_id)
        except BudgetExhausted:
            self.last_failure = "length_at_http_cap"
            return None
        except Exception as exc:
            if not sending and recorded_error is None:
                raise
            self.last_failure = recorded_error or repr(exc)
            return None


def context_for(b, base):
    import nativepilot
    from binding import snapshot, visible
    from scope_summary import scope_prompt
    origin = visible(snapshot(b.p.tree,b.ids))
    return (f"Original loop nest:\n{b.nest}\nInitial comp IDs, levels and roles: {json.dumps(origin)}"
            f"\nVerified unscheduled median: {base['latency_ms']} ms.\n\n" + scope_prompt(b.p.tree,b.ids))


class M4:
    def __init__(self, backend, run):
        from m4_static.frontend_diag import IllegalPrefixMemory
        self.b, self.run = backend, Path(run)
        self.memory = IllegalPrefixMemory()
        from tokenizers import Tokenizer
        self.tokenizer = Tokenizer.from_file(str(HERE/"tokenizer/tokenizer.json"))
        self.prior = []
        self.setup = json.loads((self.run/"backend-setup.json").read_text())
        self.target = os.uname().machine
        self.config = self.setup["execution_profile_sha256"]

    def analyze(self, rec):
        from m4_static.binary_e1 import analyze
        path = (self.run/"native-artifacts") / rec["object"]
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != rec["object"]:
            raise RuntimeError(f"Missing or mismatched native artifact {path}")
        return analyze(path, target=self.target, config=self.config)

    def observe_baseline(self):
        from m4_static.schema import serialize
        folder = self.run/"unscheduled"
        self.base = self.analyze(json.loads((folder/"candidate.json").read_text()))
        save(folder/"m4.json", serialize(self.base))
        return self.base

    def observe(self, folder, row):
        from m4_static.binary_e1 import compare
        from m4_static.schema import serialize
        from m4_static.formatter import CodegenEvent, append_feedback
        from m4_static.frontend_diag import LegalityAdapter, PrefixContext, ScopeConflict, VGScopeConflictAdapter
        folder = Path(folder)
        rec, event, record = row["record"], None, None
        if rec.get("object"):
            cur = self.analyze(rec)
            cur["candidate_id"] = folder.name
            record = serialize(compare(cur,self.base,self.prior))
            self.prior.append(cur)
            event = CodegenEvent.from_record(record)
        elif rec.get("outcome") == "illegal":
            event = LegalityAdapter.from_receipt(row)
            if event:
                context = PrefixContext(str(self.run), self.b.kernel,
                                        self.setup["generator_sha256"], self.setup["server_sha256"],
                                        self.target, str(row.get("parent_skeleton_id") or "root"))
                event = self.memory.observe(context,event,folder.name)
        elif rec.get("outcome") == "rebind_required":
            parsed = VGScopeConflictAdapter.from_receipt(row)
            if isinstance(parsed, ScopeConflict):
                event = parsed
        original = row.get("feedback",rec.get("feedback",""))
        count = lambda text: len(self.tokenizer.encode(text,add_special_tokens=False).ids)
        feedback = append_feedback(original,event,token_count=count)
        evidence = dict(record=record, event_type=type(event).__name__ if event else None,
                        event=asdict(event) if event else None, feedback=feedback,
                        suffix=feedback[len(original):], suffix_tokens=count(feedback[len(original):]), extra_S=0, extra_B=0, extra_E=0)
        save(folder/"m4.json", evidence)
        return evidence


def run_one(condition,kernel,run,resume=False):
    import nativepilot
    driver = nativepilot.driver
    run = Path(run).resolve()
    run.relative_to(HERE)
    run.mkdir(parents=True,exist_ok=resume)
    if resume and (run/"summary.json").exists():
        return
    planner = Planner(kernel,condition,run,resume=resume)
    started = time.time()
    state = dict(arm="Bprime", T=0, P=0, A=0, S=0, B=0, E=0, V=0, seen=[], history=[],
                 analysis=None,current=None,current_skeleton=None,stop_attempts=[],continuation=None)
    rows = []
    b = None
    try:
        b = nativepilot.open_backend(kernel,SEED,run,size="MEDIUM")
        base = b.baseline()
        if base["outcome"] != "ran":
            raise RuntimeError("baseline failed: " + str(base["feedback"]))
        m4 = M4(b,run) if condition=="B" else None
        if m4:
            m4.observe_baseline()
        context = context_for(b,base)
        (run/"initial-context.txt").write_text(context)
        state["analysis"] = planner.ask(context+"\nAnalyze this loop nest and dependencies. Do not propose a schedule yet.",
                                        kind="init") or "[initial analysis truncated twice; no completed analysis]"
        while planner.T < CAP and not state.get("stop"):
            seq = state["P"] + 1
            folder = run/f"p{seq:03}"
            folder.mkdir(exist_ok=resume)
            q_prior = planner.T
            msg = planner.ask(driver.next_content(context,state))
            archived = folder/"planner.json"
            if archived.exists():
                row = json.loads(archived.read_text())
                if (row["q_prior"],row["q_after"],row["p"])!=(q_prior,planner.T,seq):
                    raise RuntimeError("Archived planner row conflicts with HTTP ledger")
            else:
                row = driver.candidate(b,folder,msg,state)
                if msg is None and planner.last_failure:
                    row["first_failure"] = planner.last_failure
                    reason = ("The last response reached its length limit at the request cap."
                              if planner.last_failure=="length_at_http_cap" else "The last HTTP request failed.")
                    row["feedback"] = row["feedback"].replace("Both optimization responses ended at their length limit.",reason)
                    row["record"]["feedback"] = reason
                    save(folder/"candidate.json",row["record"])
            rec = row["record"]
            state["feedback"] = m4.observe(folder,row)["feedback"] if m4 else row["feedback"]
            row.update(p=seq,q_prior=q_prior,q_after=planner.T,delivered_feedback=state["feedback"])
            save(folder/"planner.json",row)
            state["P"] = seq
            state["T"] += rec["T"]
            state["A"] += row["A"]
            for key in ("S","B","V","E"):
                state[key] += rec.get(key,0)
            state["S"] += len(row["prefix_calls"])
            state["history"].append([row["candidate_text"],row.get("stop_attempt",{}).get("outcome",rec["outcome"]),
                                     rec.get("latency_ms"),rec.get("paired_speedup")])
            state["seen"] = sorted(set(state["seen"]).union(row["newkeys"]))
            if row.get("active_dsl"):
                state.update(current=row["active_dsl"],current_skeleton=row["skeleton_id"],current_canonical=row["canonical"])
            state["continuation"] = None
            if row.get("stop_attempt"):
                event = row["stop_attempt"]
                state["stop_attempts"].append(event)
                state["continuation"] = event["continuation"]
                if event["accepted"]:
                    state["stop"] = "MODEL_STOP"
            rows.append(row)
            save(run/"checkpoint.json",dict(state,T_native=state["T"],T_http=planner.T))
            print(f"{condition}/{kernel} q{planner.T} p{seq} {rec['outcome']}",flush=True)
        if not (run/"confirmation/result.json").is_file():
            b.confirm()
        conf = json.loads((run/"confirmation/result.json").read_text())
        nopt = sum(e["kind"]=="opt" for e in planner.events)
        from scripts.audit_p1_search_behavior import bound_identity, workload
        identity_context = workload(run)
        skeletons = {bound_identity(r,identity_context)[0] for r in rows if r.get("canonical")}
        skeletons.discard(None)
        def native_legal(row):
            checked = row["record"].get("legality")
            if isinstance(checked,bool):
                return checked
            return bool(row.get("canonical") and row.get("bindings") and row["prefix_calls"]
                        and row["prefix_calls"][-1].get("legality") is True
                        and row["bindings"][-1].get("after"))
        nlegal = sum(native_legal(r) for r in rows)
        m4_records = [json.loads(path.read_text()) for path in sorted(run.glob("p*/m4.json"))]
        summary = dict(group=condition,kernel=kernel,size="MEDIUM",seed=SEED,T=planner.T,T_native=state["T"],
                       **{k:state[k] for k in ("P","A","S","B","V","E")},Q_init=planner.T-nopt,Q_opt=nopt,
                       unique_skeletons=len(skeletons), skeleton_keys=sorted(skeletons),
                       bprime_unique_skeletons=len({r["skeleton_id"] for r in rows if r.get("skeleton_id")}),
                       repeat_prefix_recognized=sum(bool((ev.get("event") or {}).get("repeat")) for ev in m4_records),
                       repeat_prefix_intercepted_pre_native=0,
                       native_legal_proposals=nlegal,native_legal_denominator=nopt,native_legal_rate=nlegal/nopt if nopt else None,
                       stop=state.get("stop","HTTP_REQUEST_CAP"),stop_attempts=state["stop_attempts"],
                       outcomes=Counter(r["record"]["outcome"] for r in rows),
                       prompt_tokens=sum(e["prompt_tokens"] or 0 for e in planner.events),
                       completion_tokens=sum(e["completion_tokens"] or 0 for e in planner.events),
                       retries=sum(e["attempt"]>1 for e in planner.events),
                       truncated_http=sum(e["finish_reason"]=="length" for e in planner.events),
                       started_unix=started,finished_unix=time.time(),baseline=base["latency_ms"],
                       confirmation=conf, final_speedup=conf.get("paired_speedup"),
                       m4_appends=sum(r["feedback"]!=r["delivered_feedback"] for r in rows))
        save(run/"summary.json",summary)
    except BaseException:
        save(run/"interruption.json",dict(T=planner.T,P=state["P"],unix=time.time(),error=traceback.format_exc()))
        raise
    finally:
        if b:
            b.close()


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--group","--condition",dest="condition",choices=["A","B"],required=True)
    parser.add_argument("--kernel",choices=["3mm","gemm","fdtd-2d"],required=True)
    parser.add_argument("--out",type=Path)
    parser.add_argument("--resume",action="store_true")
    args = parser.parse_args()
    run_one(args.condition,args.kernel,args.out or HERE/"runs"/args.condition/(f"{args.kernel}-MEDIUM-s{SEED}"),resume=args.resume)

