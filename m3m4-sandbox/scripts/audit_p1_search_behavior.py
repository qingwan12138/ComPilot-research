"""Read-only P1 search audit. Run with project root on PYTHONPATH."""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import re

from m3_search.keys import BoundAction, KernelCodeKey, make_skeleton


def read(path):
    return json.loads(path.read_text())


def lines(path):
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def observed(value, seen):
    if value is None:
        return None
    repeat = value in seen
    seen.add(value)
    return repeat


def rate(n, d):
    return {"n": n, "d": d, "rate": n / d if d else None}


def workload(run):
    program = read(run / "program.json")
    annotations = program["annotations"]
    buffers = sorted(annotations["buffers"]["buffers_info"].values(), key=lambda b: b["buffer_id"])
    shape = tuple(int(x) for buf in buffers for x in buf["buffer_dimensions"])
    lineage = tuple(json.dumps([name, it["parent_iterator"]]) for name, it in annotations["iterators"].items())
    return (annotations["function_name"], read(run/"backend-setup.json")["generator_sha256"], shape,
            tuple(annotations["computations"]), lineage)


def bound_identity(row, context):
    actions = []
    for step in row["bindings"]:
        if "native_action" not in step:
            continue
        _, op, arguments = re.fullmatch(r"(\w+)\.(\w+)\((.*)\)", step["action"]).groups()
        # The frozen binder attaches stable transformed roles, including tile outer/inner.
        refs = tuple(json.dumps([b["node_id"][0], b["role"], sorted(b["members"])]) for b in step["bindings"])
        scopes = tuple(step["affected_computations"])
        params = tuple(int(x.strip()) for x in arguments.split(",") if re.fullmatch(r"-?\d+", x.strip()))
        if op == "Skew":
            solved = re.fullmatch(r"S\(L-?\d+,L-?\d+,((?:-?\d+,)+)comps=.*\)", step["native_action"])
            if solved is None:
                return None, None, actions
            params = tuple(int(x) for x in solved.group(1).rstrip(",").split(","))
        structure = tuple(step.get("fusion_statement_order", ()))
        if op == "Fuse":
            structure += ("shared-before" if step["shared_before"] else "distinct-before",)
        scope = json.dumps(sorted(scopes))
        actions.append(BoundAction(op, scopes, refs, scope, params, structure))
    if not row.get("canonical") or len(actions) != len(row["bindings"]):
        return None, None, actions
    sk = make_skeleton(*context, actions).digest
    return sk, digest([sk, row["canonical"]]), actions


def totals(rows):
    n = len(rows)
    return dict(P=n, **{k: sum(r[k] for r in rows) for k in ("T","A","S","B","V","E","prompt_tokens","completion_tokens")},
                legal_per_proposal=rate(sum(r["legal"] is True for r in rows), n),
                legal_per_assessed=rate(sum(r["legal"] is True for r in rows),sum(r["legal"] is not None for r in rows)),
                new_skeleton_per_proposal=rate(sum(r["repeat_skeleton"] is False for r in rows),n),
                repeat_skeleton_per_bound=rate(sum(r["repeat_skeleton"] is True for r in rows),sum(r["skeleton"] is not None for r in rows)),
                skeletons=len({(r["run"],r["skeleton"]) for r in rows if r["skeleton"]}),
                unique_states=len({(r["run"],r["state"]) for r in rows if r["state"]}),
                parameter_instances=len({(r["run"],r["parameter_instance"]) for r in rows if r["parameter_instance"]}),
                same_skeleton_new_parameter=sum(r["repeat_skeleton"] is True and r["repeat_parameters"] is False for r in rows),
                repeat_state=sum(r["repeat_state"] is True for r in rows),
                duplicate_actions=rate(sum(r["repeat_actions"] for r in rows),sum(r["bound_actions"] for r in rows)),
                duplicate_proposals=rate(sum(r["outcome"]=="duplicate" for r in rows),n),
                new_so_per_proposal=rate(sum(r["repeat_so"] is False for r in rows),n),
                improvements=rate(sum(r["improvement"] for r in rows),n),
                observed_H_interval_s=sum(r["H_interval_s"] or 0 for r in rows),
                H_interval_count=sum(r["H_interval_s"] is not None for r in rows))


def phases(rows):
    return {axis:{f"{lo}-{hi}":totals([r for r in rows if lo<=r[axis]<=hi and (axis!="T_after" or r["T"])])
                  for lo,hi in [(1,10),(11,20),(21,30),(15,30),(31,48)]} for axis in ("P","T_after")}


def artifact_cost(rows):
    builds = [r for r in rows if r["artifact"]]
    out = {"builds":len(builds),"absent_from_sealed_object_store":sum(not r["retained_at_seal"] for r in builds),"garbage_collected_or_unavailable_kernel":sum(r["kernel_key"] is None for r in builds),"charged_builds":sum(r["B"] for r in rows)}
    for kind in ("so","kernel"):
        known=[r for r in builds if r["repeat_"+kind] is not None]
        dup=[r for r in known if r["repeat_"+kind]]
        out[kind]={"duplicate":rate(len(dup),len(known)), "identity_coverage":rate(len(known),len(builds))}
        for stage in ("V","E"):
            def measured(group):
                values=[r[stage+"_s"] for r in group if r[stage+"_s"] is not None]
                charged=sum(r[stage] for r in group)
                return {"seconds":sum(values) if values or not charged else None, "observations":len(values), "charged":charged}
            out[kind][stage]={"duplicates":measured(dup),"identity_known":measured(known),"all_charged":measured(rows)}
            cost=out[kind][stage]
            wall=cost["all_charged"]["seconds"]
            cost["known_duplicate_fraction_of_measured_wall"]=cost["duplicates"]["seconds"]/wall if wall and cost["duplicates"]["seconds"] is not None else None
    return out


def audit(run, marker, index):
    summary=read(run/"summary.json")
    ctx=workload(run)
    if not read(run/"checkpoint.json")["completed"]:
        raise ValueError("sealed run has incomplete checkpoint")
    http=lines(run/"http.jsonl")
    base=read(run/"unscheduled/candidate.json")
    baseline=base["object"]
    retained=set(marker["audit"]["objects"])
    symbol=ctx[0]
    store=Path(marker["audit"]["physical_store"])/"objects"
    def recognized(sha):
        if not sha:
            return None
        lookup=(sha,symbol)
        if lookup not in index:
            from m4_static.binary_e1 import analyze
            options=[]
            if sha in retained:
                options.extend([run.parent.parent/"evaluator"/store.parent.name/"objects"/sha,store/sha])
            if sha==baseline:
                options.append(run.parents[2]/"P0.5"/"verify"/"bin"/(symbol+".so"))
            path=next((f for f in options if f.is_file()),None)
            key=None
            if path:
                rec=analyze(path,symbol)
                if rec["so_sha256"]!=sha:
                    raise ValueError(f"retained artifact SHA mismatch: {path}")
                if not rec["error"] and rec.get("scope_sha256"):
                    key=KernelCodeKey(symbol,rec["machine_sha256"],rec["normalized_sha256"],rec["scope_sha256"]).digest
            index[lookup]=key
        return index[lookup]
    sos={baseline}
    kernels={recognized(baseline)} if recognized(baseline) else set()
    seen_sk, seen_state, seen_action=set(),set(),set()
    text_cache={}
    seen_parameters=set()
    rows=[]
    best=float(base["paired_speedup"])
    best_p=0
    cumulative=0
    active=None
    for f in sorted(run.glob("p[0-9][0-9][0-9]/planner.json")):
        p=read(f)
        c=read(f.with_name("candidate.json"))
        count=p["record"]
        sk,state,actions=bound_identity(p,ctx)
        proposal=p.get("candidate_text")
        inferred=False
        param_key=digest([sk,[list(a.params) for a in actions if a.op in ("Tile2D","Tile3D","Unroll")]]) if sk else None
        if sk and proposal:
            text_cache[proposal]=(sk,state,param_key)
        elif c["outcome"]=="duplicate" and proposal in text_cache:
            sk,state,param_key=text_cache[proposal]
            inferred=True
        repeat_actions=sum(observed(digest(asdict(a)),seen_action) for a in actions)
        art=c.get("object") or c.get("verification",{}).get("library_sha256")
        kk=recognized(art)
        t=count["T"]
        cumulative+=t
        legal=c.get("legality")
        if c["outcome"]=="illegal":
            legal=False
        events=[e for e in http if p["q_prior"]<e["q"]<=p["q_after"]]
        walls=lines(f.with_name("stage-wall.jsonl"))
        def duration(name):
            samples=[w["wall_s"] for w in walls if w["stage"]==name and w.get("wall_s") is not None]
            return sum(samples) if samples else None
        valid=c.get("verification",{}).get("status")=="VALID"
        speed=c.get("paired_speedup") if valid else None
        better=speed is not None and speed>best
        if better:
            best,best_p=speed,p["p"]
        if p["p"]!=len(rows)+1:
            raise ValueError(f"non-consecutive proposals at {f}")
        if p.get("active_before") != (active["dsl"] if active else None):
            raise ValueError(f"active history mismatch at {f}")
        updated=bool(p.get("active_dsl"))
        r=dict(run=run.name,P=p["p"],T=t,T_after=cumulative,A=p["A"],S=count.get("S",0)+len(p["prefix_calls"]),
               B=count.get("B",0),V=count.get("V",0),E=count.get("E",0),V_s=duration("verification"),E_s=duration("search_timing"),
               H_s=None,H_interval_s=None,outcome=c["outcome"],first_failure=p.get("first_failure"),parse_error=p.get("parser_error"),
               parsed=not p.get("parser_error") and p.get("parser_form") is not None,bound=bool(p.get("canonical")),
               key_from_previous_identical_DSL=inferred,legal=legal,skeleton=sk,state=state,proposal=proposal,
               parameter_instance=param_key,repeat_parameters=observed(param_key,seen_parameters),
               repeat_skeleton=observed(sk,seen_sk),repeat_state=observed(state,seen_state),bound_actions=len(actions),
               repeat_actions=repeat_actions,retained_at_seal=art in retained if art else None, artifact=art,kernel_key=kk,repeat_so=observed(art,sos),repeat_kernel=observed(kk,kernels),
               speedup=speed,improvement=better,best_so_far_P=best_p,previous_active_P=active["p"] if active else 0,
               updates_active=updated,request_start=events[0]["started_unix"] if events else None,
               prompt_tokens=sum(e.get("prompt_tokens") or 0 for e in events),completion_tokens=sum(e.get("completion_tokens") or 0 for e in events),
               cumulative_distinct_skeletons=len(seen_sk),cumulative_distinct_states=len(seen_state),cumulative_distinct_artifacts=len(sos)-1)
        rows.append(r)
        if updated:
            active={"p":p["p"],"dsl":p["active_dsl"]}
    for a,b in zip(rows,rows[1:]):
        if None not in (a["request_start"],b["request_start"]):
            a["H_interval_s"]=b["request_start"]-a["request_start"]
    candidates=[r for r in rows if r["speedup"] is not None and r["artifact"]!=baseline]
    best_candidate=max(candidates,key=lambda r:r["speedup"],default=None)
    confirmed=summary["confirmation"]
    confirmed_p=0 if confirmed["selected_sha"]==baseline else next(r["P"] for r in rows if r["artifact"]==confirmed["selected_sha"])
    if confirmed["selected_verify"]["status"]!="VALID":
        confirmed_p=None
    best_row=rows[best_p-1] if best_p else None
    best_sk=best_row["skeleton"] if best_row else None
    overwrites=[r for r in rows[best_p:] if r["updates_active"] and r["state"]!=(best_row["state"] if best_row else None)]
    overwrite=overwrites[0]["P"] if best_p and overwrites else None
    revisit=[r["P"] for r in rows[overwrite:] if best_sk and r["skeleton"]==best_sk] if overwrite else []
    agg=totals(rows)
    for k in ("P","T","A","S","B","V","E"):
        if agg[k]!=summary[k]:
            raise ValueError(f"{run.name} {k} reconciliation {agg[k]} != {summary[k]}")
    init={k:sum(e.get(k) or 0 for e in http if e["kind"]=="init") for k in ("prompt_tokens","completion_tokens")}
    for k in init:
        if agg[k]+init[k]!=summary[k]:
            raise ValueError(f"{run.name} token reconciliation {k}")
    return dict(run=run.name, totals=agg,H_s=summary["H_s"],init_tokens=init,baseline_speedup=base["paired_speedup"],
                best_nonbaseline_valid={k:best_candidate[k] for k in ("P","T_after","speedup")} if best_candidate else None,
                best_valid=dict(P=best_p,T=best_row["T_after"] if best_row else 0,speedup=best),
                best_confirmed=dict(P=confirmed_p,T=(rows[confirmed_p-1]["T_after"] if confirmed_p else confirmed_p),
                                    speedup=confirmed.get("paired_speedup"),selected_folder=confirmed["selected_folder"]),
                backtracking=dict(original_best_P=best_p,first_overwrite_P=overwrite,post_overwrite_skeleton_proposals=revisit,
                                  opportunity=bool(best_p and overwrite and not revisit),baseline_best=not bool(best_p),
                                  later_unidentified_proposals=sum(r["skeleton"] is None for r in rows[overwrite:]) if overwrite else None),
                phases=phases(rows),artifact_cost=artifact_cost(rows),rounds=rows)


METHODS = [
    "Only runs named by evidence/completed markers are included. All novelty and duplicate counters reset at each run. Artifact identity sets start with the verified unscheduled baseline.",
    "P counts every planner transaction. T phases include only transactions that charge the frozen T budget. T=0 attempts remain visible on the P axis. The 15–30 interval overlaps the three primary phases.",
    "The best valid search score is the maximum measured paired speedup over the unscheduled program (P0/T0) and verified proposals. Confirmation is a separate measurement of the frozen selected artifact. Its discovery coordinates refer to the first matching whole-file SHA.",
    "Consecutive proven equal-scope parallel actions collapse in the shared skeleton key. Parameter instances pair that key with concrete tile/unroll tuples. The native canonical schedule remains in the state identity. Recorded already-shared fusion retains its witness and statement order. Whole-schedule binding witnesses feed the shared M3 SkeletonKey. Equality of a previously bound complete DSL recovers a key for a pre-bind duplicate. Unknown rows remain outside the skeleton denominator. Concrete states are identified by skeleton plus native canonical schedule. Duplicate actions count witnessed completed primitive actions, including ones preceding a later binding failure.",
    "Legality is true or false only for an explicit final native result or an illegal prefix. Unassessed proposals are included in the per-P yield and excluded from the assessed-only denominator.",
    "Search V/E costs are observed verification/search_timing stage-wall seconds. KernelCodeKey includes symbol, machine, normalized and reachable-scope hashes from matching A1 entries or static analysis of available sealed files. GC or absent inventory leaves kernel identity unknown. Unknown earlier kernels can hide further duplicates. Matching code alone does not authorize V/E reuse.",
    "H_s is the frozen run wall time including setup and confirmation. Per-proposal exact H was not archived. H_interval_s measures adjacent optimization request starts, including intervening search work. Initialization, the last proposal and confirmation lack separable H in that proxy. Token counts include HTTP retries, initialization is reported separately.",
    "Backtracking flags an incumbent final-best optimized state replaced in the active ledger with no subsequent identifiable proposal to its skeleton. Revisit means a bound or exactly recovered proposal, not proof of expansion. The ledger identifies active parents and known bindings. Backend/sampler random state, exact online continuation and unseen successors are unavailable. These trajectories cannot establish context rot, UCB benefit, or equal-budget performance."
]


def seconds(value):
    return f"{value:.4f}" if value is not None else "unavailable"


def markdown(report):
    runs=report["runs"]
    out=["# P1 offline search audit","",f"Sealed runs: {len(runs)}. Proposal transactions: {report['totals']['P']}. Frozen charged T: {report['totals']['T']}.","",
         "| Run | P/T | Best valid P/T | Search × | Confirmed artifact P/T | Confirmed × | Best overwritten at P | Later skeleton revisit |",
         "|---|---:|---:|---:|---:|---:|---:|---|"]
    for run in runs:
        a,b=run["best_valid"],run["best_confirmed"]
        t=run["totals"]
        back=run["backtracking"]
        out.append(f"| {run['run']} | {t['P']}/{t['T']} | {a['P']}/{a['T']} | {a['speedup']:.4f} | {b['P']}/{b['T']} | {b['speedup']:.4f} | {back['first_overwrite_P']} | {back['post_overwrite_skeleton_proposals']} |")
    def frac(value):
        return f"{value['n']}/{value['d']}"
    out.append("")
    for run in runs:
        back=run["backtracking"]
        if back["opportunity"]:
            out.append(f"{run['run']}: best overwritten at P{back['first_overwrite_P']}. Later proposals with unknown skeleton: {back['later_unidentified_proposals']}. No identified later proposal has the same skeleton.")
    for axis,ph in report["phases"].items():
        out.extend(["",f"## Phases by {axis}","", "| Window | Legal / proposals | New skeletons / proposals | Repeated / known skeletons | New parameter instances on repeated skeletons | Unique states | Duplicate proposals | New .so | Improved best | Input/output tokens |","|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"])
        for name,v in ph.items():
            out.append(f"| {name} | {frac(v['legal_per_proposal'])} | {frac(v['new_skeleton_per_proposal'])} | {frac(v['repeat_skeleton_per_bound'])} | {v['same_skeleton_new_parameter']} | {v['unique_states']} | {frac(v['duplicate_proposals'])} | {frac(v['new_so_per_proposal'])} | {frac(v['improvements'])} | {v['prompt_tokens']}/{v['completion_tokens']} |")
    out.extend(["","## Redundant verification and timing","","| Identity | Repeated / identifiable builds | Identity coverage | Repeat V seconds / all V seconds | Repeat E seconds / all E seconds |","|---|---:|---:|---:|---:|"])
    for kind in ("so","kernel"):
        v=report["artifact_cost"][kind]
        costs=[f"{seconds(v[k]['duplicates']['seconds'])}/{seconds(v[k]['all_charged']['seconds'])}" for k in ("V","E")]
        out.append(f"| {kind} | {frac(v['duplicate'])} | {frac(v['identity_coverage'])} | {costs[0]} | {costs[1]} |")
    out.extend(["","## Frozen resource ledger","","| Run | T | A | S | B | V | E | H seconds | Input / output tokens including init |","|---|---:|---:|---:|---:|---:|---:|---:|---:|"])
    for run in [*runs,report]:
        v=run["totals"]
        counts=" | ".join(str(v[k]) for k in ("T","A","S","B","V","E"))
        inp=v["prompt_tokens"]+run["init_tokens"]["prompt_tokens"]
        output=v["completion_tokens"]+run["init_tokens"]["completion_tokens"]
        out.append(f"| {run.get('run','Total')} | {counts} | {run['H_s']:.3f} | {inp}/{output} |")
    out.extend(["","## Kernel coverage and cost bounds",""])
    for kind in ("so","kernel"):
        v=report["artifact_cost"][kind]
        for k in ("V","E"):
            a=v[k]
            wall=a["all_charged"]["seconds"]
            known=a["identity_known"]["seconds"]
            dup=a["duplicates"]["seconds"]
            share=f"{100*dup/wall:.2f}%" if wall and dup is not None else "unavailable"
            out.append(f"- {kind} {k}: {seconds(dup)} s on observed repeats ({share} of {seconds(wall)} s); identity known for {seconds(known)} s. Measured {a['all_charged']['observations']}/{a['all_charged']['charged']} charged stages.")
    out.append(f"- {report['artifact_cost']['absent_from_sealed_object_store']}/{report['artifact_cost']['builds']} proposal artifacts absent from the run's sealed object store. The JSON distinguishes retained bytes, identity availability, and complete logged .so hashes.")
    out.extend(["","## Definitions and limits",""]+["- "+m for m in METHODS])
    return "\n".join(out)+"\n"


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch",required=True,type=Path)
    ap.add_argument("--a1",type=Path,help="optional M4 kernel identity inventory")
    ap.add_argument("--out",required=True,type=Path,help="output directory")
    ap.add_argument("--run",action="append",help="include named sealed run; default all sealed")
    args=ap.parse_args()
    root=args.batch.resolve()
    if args.out.resolve().is_relative_to(root) or (root.parent.name=="feasibility-v1.1" and args.out.resolve().is_relative_to(root.parent)):
        raise ValueError("output must be outside the frozen evidence tree")
    index={}
    for row in (read(args.a1)["rows"] if args.a1 else []):
        if row.get("error") or not row.get("scope_sha256"):
            continue
        key=KernelCodeKey(row["symbol"],row["machine_sha256"],row["normalized_sha256"],row["scope_sha256"]).digest
        if index.setdefault((row["so_sha256"],row["symbol"]),key)!=key:
            raise ValueError("one artifact has conflicting selected kernel identities")
    paths=sorted((root/"evidence/completed").glob("*.json"))
    chosen=set(args.run or (p.stem for p in paths))
    if not chosen or chosen-{p.stem for p in paths}:
        raise ValueError("no sealed runs or requested unsealed run")
    runs=[]
    for p in paths:
        if p.stem not in chosen:
            continue
        marker=read(p)
        if marker["run"]!=p.stem:
            raise ValueError("seal run name differs")
        result=audit(root/"runs"/p.stem,marker,index)
        if any(result["totals"][k]!=marker[k] for k in ("T","E")):
            raise ValueError("seal ledger mismatch")
        runs.append(result)
    rows=[r for s in runs for r in s["rounds"]]
    report=dict(schema="m3.p1-audit/1",run_count=len(runs),methods=METHODS,totals=totals(rows),
                phases=phases(rows),artifact_cost=artifact_cost(rows),runs=runs)
    report["H_s"]=sum(s["H_s"] for s in runs)
    report["init_tokens"]={k:sum(s["init_tokens"][k] for s in runs) for k in ("prompt_tokens","completion_tokens")}
    report["all_tokens"]={k:report["totals"][k]+report["init_tokens"][k] for k in report["init_tokens"]}
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/"p1-search-behavior.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    (args.out/"p1-search-behavior.md").write_text(markdown(report))


if __name__=="__main__":
    main()
