"""Read sealed multiseed measurements without executing planner or native binaries."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import statistics
import sys

P = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(P.parent / "pilot-c9i-quick"), str(P.parent)]
from report_pilot import attempts
import subprocess

ARMS = ("unscheduled_1t", "unscheduled_4t", "optimized_4t")
RATIOS = ("optimized_vs_1t", "optimized_vs_4t")
def read(path):
    return json.loads(path.read_bytes())

def lines(path):
    return [json.loads(x) for x in path.read_bytes().splitlines() if x.strip()]

def physical(run, search):
    n = Counter()
    for path in run.rglob("native.jsonl.zst"):
        for line in subprocess.check_output(["zstd","-dc","--",str(path)]).splitlines():
                ev = json.loads(line)
                argv = ev.get("argv") or []
                if ev["event"] == "native" and argv[1:2] == ["execution_no_check"]:
                    n["B"] += 1
                n["V"] += ev["event"] == "verification"
                n["baseline_rebuild"] += ev["event"] == "rebuilt_same_run_baseline"
    n["E"] = sum("three-tier" not in path.parts for path in run.rglob("times.jsonl"))
    assert n["B"]==search["B"]+1+n["baseline_rebuild"] and n["V"]==search["V"]+3 and n["E"]==search["E"]+2, (run,n,search)
    n["S"] = search["S"] + read(run/"unscheduled/candidate.json")["S"] + n["baseline_rebuild"]
    return n

def c_stats(run):
    items = [read(f) for f in sorted(run.glob("p*/attempt.json"))]
    by_id = {it["attempt_id"]: it for it in items}
    compiles, hits = defaultdict(list), []
    for it in items:
        comp = it["stages"].get("COMPILE", {})
        ref = comp.get("ref") if isinstance(comp, dict) else None
        if not ref or not comp.get("ok"):
            continue
        elf = Path(ref).name
        artifact = run/"native-artifacts"/elf
        if elf not in compiles and hashlib.sha256(artifact.read_bytes()).hexdigest() != elf:
            raise ValueError(str(artifact))
        compiles[elf].append(it["attempt_id"])
        if it["stages"].get("CACHE") == "DUPLICATE_ARTIFACT":
            source_id = it["cache_source"]
            source = by_id.get(source_id)
            if source:
                source_hash = Path(source["stages"]["COMPILE"]["ref"]).name
                same_result = it["stages"]["RESULT"] == source["stages"]["RESULT"]
                different = it["proposal"] != source["proposal"]
            else:
                source_hash = read(run/"unscheduled/candidate.json")["object"] if source_id in ("root","unscheduled","baseline") else None
                same_result = None
                different = None
            hits.append(dict(attempt=it["attempt_id"],source=source_id,elf=elf,same_elf=elf==source_hash,
                             same_result=same_result,different_proposal=different))
    tree=read(run/"controller/state.json")["tree"]
    derived={it["child_id"] for it in items if it.get("child_id") and it["stages"].get("CACHE")=="DUPLICATE_ARTIFACT"}
    nodes=tree["nodes"]
    if any("duplicate_artifact" in n for n in nodes.values()):
        derived={k for k,n in nodes.items() if n.get("duplicate_artifact")}
    visits=sum(nodes[n]["N_expand"] for n in derived)
    penalized=set(); post_penalty=[]; fresh_successors=[]
    known={read(run/"unscheduled/candidate.json")["object"]}
    for it in items:
        parent=it["parent_id"]
        comp=it["stages"].get("COMPILE",{})
        digest=Path(comp["ref"]).name if comp.get("ref") and comp.get("ok") else None
        if parent in penalized: post_penalty.append(it["attempt_id"])
        if parent in derived and it.get("child_id") and digest and digest not in known:
            fresh_successors.append(it["child_id"])
        if digest: known.add(digest)
        if it["stages"].get("CACHE")=="DUPLICATE_ARTIFACT" or comp.get("identical_to_prior"):
            penalized.add(parent)
    elf_by_node={it["child_id"]:Path(it["stages"]["COMPILE"]["ref"]).name for it in items if it.get("child_id") and isinstance(it["stages"].get("COMPILE"),dict) and it["stages"]["COMPILE"].get("ref")}
    successors=[it["child_id"] for it in items if it["parent_id"] in derived and it.get("child_id") in elf_by_node and elf_by_node[it["parent_id"]]!=elf_by_node[it["child_id"]]]
    node_keys={n["skeleton_key"] for n in nodes.values() if n.get("parent_id") is not None and n.get("skeleton_key")}
    return dict(node_skeleton_keys=sorted(node_keys),node_skeleton_count=len(node_keys),derived_node_visits={k:nodes[k]["N_expand"] for k in sorted(derived)},derived_nodes=len(derived),mean_visits=visits/len(derived) if derived else None,discounted_node_expansions=visits,reexpansions=len(post_penalty),penalized_parent_reexpansion_ids=post_penalty,globally_new_elf_children=fresh_successors,new_elf_children=len(successors),new_elf_child_ids=successors,statuses=Counter(it["status"] for it in items),parse_failed=sum(it["status"]=="PARSE_FAILED" for it in items),
                proposal_present=sum("DIFF" in it["stages"] for it in items),stop_decisions=sum(it["status"]=="STOP" for it in items),compiled_elf_attempts=compiles,cache_hits=hits)

def collect(run, arm, kernel, seed):
    s = read(run/"summary.json")
    confirm = read(run/"confirmation/result.json")
    assert all(confirm[k]["status"]=="VALID" for k in ("base_verify","selected_verify"))
    assert confirm["seed"] == seed and s["confirmation"] == confirm
    h = lines(run/"http.jsonl")
    assert 0 < len(h) == s["T"] <= 30 and [e["q"] for e in h] == list(range(1,len(h)+1))
    prompt = (P.parent.parent/"feasibility-v1.1/P0.6.1/interface/Bprime.txt").read_bytes()
    assert (run/"system-prompt.txt").read_bytes()==prompt
    for e in h:
        q=read(run/f"q{e['q']:03}.json")
        assert q["request"]["messages"][0]["content"].encode()==prompt
    opt = [e for e in h if e["kind"]=="opt"]
    search = {k:s.get("physical_search",s).get(k,0) for k in "SBVE"}
    st = attempts(run,arm)
    r = dict(arm=arm,kernel=kernel,seed=seed,stop=s["stop"],T=len(h),Q_init=len(h)-len(opt),Q_opt=len(opt),
             retry=sum(e["attempt"]>1 for e in h),truncated=sum(e.get("finish_reason")=="length" for e in h),
             A=s.get("ledger",s)["A"],search=search,full_run=physical(run,search),**st,
             prompt_tokens=sum(e.get("prompt_tokens") or 0 for e in h),
             completion_tokens=sum(e.get("completion_tokens") or 0 for e in h),
             unknown_usage=sum(e.get("prompt_tokens") is None or e.get("completion_tokens") is None for e in h),
             same_selected_elf=confirm["selected_sha"]==confirm["base_sha"],confirmed_raw_speedup=confirm["paired_speedup"],
             selected_folder=confirm["selected_folder"],system_sha256=hashlib.sha256(prompt).hexdigest())
    if arm=="C":
        r["controller"]=c_stats(run)
        r["controller_ledger"]=s["ledger"]
    t=run/"three-tier/result.json"
    if t.exists():
        tier=read(t)
        tr=lines(t.parent/"times.jsonl")
        assert tier["selected_sha"]==confirm["selected_sha"] and tier["base_sha"]==confirm["base_sha"]
        verified=read(t.parent/"verification.json")
        assert all(verified[a]["status"]=="VALID" for a in ARMS)
        measured={a:{x["block"]:x["ms"] for x in tr if x["phase"]=="measured" and x["arm"]==a} for a in ARMS}
        for a,blocks in measured.items():
            assert len(blocks)==tier["blocks"] and statistics.median(blocks.values())==tier["median_ms"][a]
        for key,a in zip(RATIOS,ARMS):
            ratios=[v/measured["optimized_4t"][i] for i,v in measured[a].items()]
            assert statistics.median(ratios)==tier["paired_speedup"][key]
        counts={a:sorted({x["actual_threads"] for x in tr if x["arm"]==a}) for a in ARMS}
        assert all(counts.values()), (run,counts)
        r["three_tier"]=dict(median_ms=tier["median_ms"],paired_speedup=tier["paired_speedup"],actual_threads=counts,
                             blocks=tier["blocks"],warmups_per_arm=tier["warmups_per_arm"],three_tier_verifications=len(verified),three_tier_batches=1,
                             samples=Counter(x["arm"] for x in tr),file=str(t.relative_to(P)))
    return r

def timing(runs):
    samples = {}
    mismatches = []
    phases = Counter()
    by_cpu=Counter(); by_run=Counter(); observed_bounds={}
    n = 0
    for run in runs:
        for f in sorted(run.rglob("times.jsonl")):
            for i,x in enumerate(lines(f),1):
                n += 1
                actual = sorted(x.get("actual_cpus_after",x.get("thread_cpus_after",{}).values()))
                allowed = sorted(x["allowed_cpus"])
                expected = [4] if x['configured_threads']==1 else [0,2,4,6]
                actual_expected = expected if x['schedule_parallel'] else [4]
                name = str(f.relative_to(P))+f":{i}"
                # A serial ELF may launch one worker under a four-CPU allocation.
                if (allowed != expected or actual != actual_expected or x['actual_threads'] != len(actual)
                        or x['main_cpu_before']!=4 or x['main_cpu_after']!=4):
                    mismatches.append(name)
                start,end = x["kernel_start_unix"], x["kernel_end_unix"]
                if end < start: raise ValueError(name)
                key=(start,end,tuple(actual))
                if key not in samples:
                    samples[key]=name
                    phases[(x["phase"],len(actual))]+=1
                    by_cpu[",".join(map(str,actual))]+=1
                    rid=str(run.relative_to(P/"runs"))
                    by_run[rid]+=1
                    prev=observed_bounds.get(rid,(start,end))
                    observed_bounds[rid]=(min(start,prev[0]),max(end,prev[1]))
    active=[]
    overlap=[]
    for (start,end,_),name in sorted(samples.items()):
        active=[(t,nm) for t,nm in active if t>start]
        overlap.extend((nm,name) for _,nm in active)
        active.append((end,name))
    return dict(raw_rows=n,distinct_intervals=len(samples),duplicate_rows=n-len(samples),affinity_mismatch_rows=mismatches,actual_placement=by_cpu,per_run=by_run,observed_bounds=observed_bounds,
                overlaps=overlap,phase_and_actual_threads={str(k):v for k,v in phases.items()})

def aggregate(rows):
    groups=defaultdict(list)
    for r in rows:
        if "three_tier" in r:
            for key in (f"seed={r['seed']} arm={r['arm']}", f"kernel={r['kernel']} arm={r['arm']}", f"arm={r['arm']}"):
                groups[key].append(r)
    result={}
    for key,group in groups.items():
        ratios={k:statistics.geometric_mean([r["three_tier"]["paired_speedup"][k] for r in group]) for k in RATIOS}
        pairs=[r["relative_vs_A"] for r in group if "relative_vs_A" in r]
        result[key]=dict(n=len(group),geomean=ratios,matched_A=len(pairs),
            rel_geomean={k:statistics.geometric_mean([item[k] for item in pairs]) for k in RATIOS} if pairs else {},
            sums={k:sum(r[k] for r in group) for k in ("T","Q_opt","proposals","A","full_native_legal","prompt_tokens","completion_tokens")},
            search={k:sum(r["search"][k] for r in group) for k in "SBVE"},
            full_run={k:sum(r["full_run"][k] for r in group) for k in "SBVE"},
            wall_s=sum(r["wall_s"] for r in group if "wall_s" in r),
            wall_n=sum("wall_s" in r for r in group))
    return result

def write_report():
    rows=[]; waiting=[]; paths=[]
    serial=P/"stage2/serial.jsonl"
    events=lines(serial) if serial.is_file() else []
    intervals=[]; starts={}
    for e in events:
        key=e["run_id"]
        if e["event"]=="start":
            if key in starts: raise ValueError("Multiple incomplete starts "+key)
            starts[key]=e["unix"]
        elif e["event"]=="end":
            intervals.append(dict(run_id=key,start=starts.pop(key),end=e["unix"],rc=e["rc"]))
    for seed in (11,23):
        for kernel in ("3mm","gemm","fdtd-2d"):
            for arm in "ABC":
                key=f"{arm}/{kernel}-MEDIUM-s{seed}"
                run=P/"runs"/key
                if not (run/"summary.json").exists() or "confirmation" not in read(run/"summary.json"):
                    waiting.append(key)
                    continue
                r=collect(run,arm,kernel,seed)
                complete=[e for e in intervals if e["run_id"]==key and e["rc"]==0]
                if complete:
                    r["wall_s"]=complete[-1]["end"]-complete[-1]["start"]
                rows.append(r)
                if "three_tier" in r and complete: paths.append(run)
    for r in rows:
        ref=next((a for a in rows if a["arm"]=="A" and (r["seed"],r["kernel"])==(a["seed"],a["kernel"])),None)
        if "three_tier" in r and ref and "three_tier" in ref:
            r["relative_vs_A"]={k:r["three_tier"]["paired_speedup"][k]/ref["three_tier"]["paired_speedup"][k] for k in RATIOS}
        if r.get("relative_vs_A"):
            r["relative_gain_vs_A_percent"]={k:100*(x-1) for k,x in r["relative_vs_A"].items()}
    stage=P/"stage2/integrity.json"
    integrity=read(stage) if stage.exists() else None
    ta=timing(paths)
    inter=sorted(intervals,key=lambda x:x["start"])
    overlaps=[(a["run_id"],b["run_id"]) for i,a in enumerate(inter) for b in inter[i+1:] if b["start"]<a["end"]]
    outside=[]
    for rid,(start,end) in ta["observed_bounds"].items():
        if not any(e["run_id"]==rid and e["start"]<=start<=end<=e["end"] for e in inter): outside.append(rid)
    result=dict(preregistration=read(P/"stage2/prereg.json"),runs=rows,missing_runs=waiting,aggregation=aggregate(rows),timing=ta,serial_intervals=inter,
                timing_outside_run_window=outside,serial_overlaps=overlaps,open_starts=starts,integrity=integrity,integrity_file="stage2/integrity.json",
                frozen_prompt_verified_requests=sum(r["T"] for r in rows),
                serial_elapsed_s=(max(x["end"] for x in inter)-min(x["start"] for x in inter)) if inter else None)
    md=["# C9i 双种子串行试验","",f"搜索完成 {len(rows)}/18，三档测量及串行结束回执齐备 {len(paths)}/18。A 使用冻结 B′，B 加入 M4，C 再加入 M3。","",
        "## 三档交错计时","","每格显示中位毫秒与实测线程数。两个加速比分别以未调度 1T 和 4T 为分子、优化 4T 为分母，取区组内比值的中位数。相对 A 按同算子同种子逐项相除。","",
        "|种子|算子|组|未调度 1T ms (线程)|未调度 4T ms (线程)|优化 4T ms (线程)|对 1T ×|对 4T ×|相对 A 对 1T / 对 4T|","|---|---|---|---:|---:|---:|---:|---:|---:|"]
    def row(cells): md.append("|"+"|".join(map(str,cells))+"|")
    def fmt(x): return "待核" if x is None else f"{x:.4f}"
    for r in rows:
        t=r.get("three_tier",{}); rel=r.get("relative_vs_A",{})
        row([r["seed"],r["kernel"],r["arm"],*[fmt(t.get("median_ms",{}).get(a))+" ("+"/".join(map(str,t.get("actual_threads",{}).get(a,[])))+")" for a in ARMS],
             *[fmt(t.get("paired_speedup",{}).get(k)) for k in RATIOS],"/".join(fmt(rel.get(k)) for k in RATIOS)])
    md+=["","## 分种子、分算子与跨种子汇总","","每个已完成的算子与种子组合等权，速度比和匹配 A 的速度比均取几何平均。相对 A 的百分比增益可由（相对倍数 − 1）× 100% 取得。完整情况下每个种子每组 3 项，每个算子每组 2 项，每组共 6 项。","",
         "|汇总范围|样本|对 1T ×|对 4T ×|匹配 A 数|相对 A 对 1T / 对 4T|","|---|---:|---:|---:|---:|---:|"]
    for key,g in result["aggregation"].items():
        row([key,g["n"],*[fmt(g["geomean"][k]) for k in RATIOS],g["matched_A"],"/".join(fmt(g["rel_geomean"].get(k)) for k in RATIOS)])
    md+=["","## 模型与原生调用账本","","T 为全部 HTTP 请求，含初始化、优化和重试。P 为逻辑优化提案。A/B 的 A 为提取到候选文本的提案数，C 的 A 沿用控制器记账。合法数要求每步完整绑定且原生检查通过。合法率的分母为优化 HTTP 请求数（含重试）。S/B/V/E 依次表示原生检查、构建、数值验证、成对计时批次。含公共开销的计数包含基线、重建与独立确认。每个成功完成的三档另增加 3 次验证及 1 批三路交错计时。墙钟取串行启动到成功结束，含搜索、确认及三档附加测量。","",
         "|种子|算子|组|T (初始化/优化)|P/A|合法数/优化请求|唯一骨架|重复前缀识别/提前拦截|搜索 S/B/V/E|含公共开销 S/B/V/E|输入/输出 token|重试|墙钟 s|停止原因|",
         "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        row([r["seed"],r["kernel"],r["arm"],f"{r['T']} ({r['Q_init']}/{r['Q_opt']})",f"{r['proposals']}/{r['A']}",f"{r['full_native_legal']}/{r['Q_opt']}",
             r["unique_skeleton_count"],f"{r['repeat_prefix_recognized']}/{r['repeat_prefix_skipped_before_native']}",*["/".join(str(r[field][k]) for k in "SBVE") for field in ("search","full_run")],
             f"{r['prompt_tokens']}/{r['completion_tokens']}",r["retry"],fmt(r.get("wall_s")),r["stop"]])
    md+=["","### 分组成本合计","","合计按该组的已完成三档 run 计算。墙钟为各成功任务用时之和。有效率分子为完整原生合法提案，分母为优化 HTTP。","",
         "|范围|run|T|A|合法/优化 HTTP|搜索 S/B/V/E|含公共开销 S/B/V/E|输入/输出 token|墙钟 s (run 数)|","|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for key,g in result["aggregation"].items():
        v=g["sums"]
        row([key,g["n"],v["T"],v["A"],f"{v['full_native_legal']}/{v['Q_opt']}",*["/".join(str(g[k][q]) for q in "SBVE") for k in ("search","full_run")],
             f"{v['prompt_tokens']}/{v['completion_tokens']}",f"{fmt(g['wall_s'])} ({g['wall_n']})"])
    md+=["","## C 组树搜索","","同 ELF 衍生节点由树中 duplicate_artifact 标志识别。访问为作为父节点被选择的次数。分别列出衍生节点带探索折扣后的扩展，以及父节点已累积重复惩罚后再次被选择的次数；两列允许重叠。新 ELF 后继先按直接子节点与父节点 ELF 不同统计，再按本 run 此前从未编译过的 ELF 统计。","",
         "|种子|算子|已建非根骨架 / BIND 骨架|同 ELF 衍生节点|平均访问|折扣节点扩展/惩罚父节点再扩展|异于父 ELF / 此前未见 ELF 后继|有效 DSL / 提案 / 优化 HTTP|解析失败|实际候选计时批次|","|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        if r["arm"]=="C":
            c=r["controller"]
            row([r["seed"],r["kernel"],f"{c['node_skeleton_count']}/{len(r['controller_skeleton_keys'])}",c["derived_nodes"],fmt(c["mean_visits"]),f"{c['discounted_node_expansions']}/{c['reexpansions']}",f"{c['new_elf_children']}/{len(c['globally_new_elf_children'])}",
                 f"{c['proposal_present']}/{r['proposals']}/{r['Q_opt']}",c["parse_failed"],r["search"]["E"]])
    md+=["","## 计时隔离及冻结区核验","",f"成功结束回执覆盖 {len(paths)} 个三档 run。计时原始记录 {ta['raw_rows']} 行，去重后 {ta['distinct_intervals']} 段，重复记录 {ta['duplicate_rows']} 行。内核重叠 {len(ta['overlaps'])} 对，落核不符 {len(ta['affinity_mismatch_rows'])} 行。串行任务重叠 {len(overlaps)} 对，计时超出任务窗口 {len(outside)} 个 run。实际 CPU 组合及观测次数为 {dict(ta['actual_placement'])}。","",
         f"逐请求核对冻结 B′ 系统提示词 {result['frozen_prompt_verified_requests']} 次，SHA-256 见 JSON。总串行跨度 {fmt(result['serial_elapsed_s'])} 秒，覆盖最早启动至最后一个已结束任务。","",
         "双端冻结哈希回执见 `stage2/integrity.json`。","", "```json",json.dumps(integrity,ensure_ascii=False,indent=2) if integrity is not None else "待核验","```"]
    dest=P/"reports/multiseed-pilot-c9i"
    for ext,data in (("json",json.dumps(result,ensure_ascii=False,indent=2)),("md","\n".join(md))):
        out=dest.with_suffix("."+ext)
        tmp=out.with_suffix("."+ext+".tmp")
        tmp.write_text(data+"\n",encoding="utf-8")
        tmp.replace(out)
    return result

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-complete",action="store_true",help="require all 18 sealed runs, timing windows and integrity file")
    args=parser.parse_args()
    result=write_report()
    if args.require_complete:
        t=result["timing"]
        assert len(result["runs"])==len(t["per_run"])==18
        assert result["integrity"] and not result["open_starts"] and not result["timing_outside_run_window"]
        assert not result["serial_overlaps"] and not t["affinity_mismatch_rows"] and not t["overlaps"]
        assert all(r.get("three_tier") and r.get("wall_s",0)>0 and r.get("relative_vs_A") for r in result["runs"])
        assert all(x["same_elf"] for r in result["runs"] for x in r.get("controller",{}).get("cache_hits",[]))
