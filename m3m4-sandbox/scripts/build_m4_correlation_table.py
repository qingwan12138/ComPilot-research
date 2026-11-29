"""Left join sealed P1 proposals (including failures) to static A1 evidence by run and ELF SHA."""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
NA = "UNAVAILABLE"
METRICS = ("XMM_DELTA", "YMM_DELTA", "ZMM_DELTA", "STATIC_VECTOR_INSN_COUNT_DELTA",
           "STATIC_VECTOR_LOAD_COUNT_DELTA", "STATIC_VECTOR_STORE_COUNT_DELTA",
           "STATIC_VECTOR_ARITH_COUNT_DELTA", "STACK_FRAME_BYTES_DELTA", "STACK_MEMORY_OP_COUNT_DELTA")


def read(path: Path) -> Any:
    return json.loads(path.read_bytes())


def relative_mad(blocks: list[float]) -> float | None:
    if not blocks:
        return None
    center = statistics.median(blocks)
    return 100 * statistics.median(abs(value - center) for value in blocks) / center if center > 0 else None


def rows_for(batch: Path, seal: Path, static: dict[tuple[str,str],dict], flags: dict[str,str]) -> list[dict]:
    marker = read(seal)
    run = batch / "runs" / seal.stem
    assert marker["run"] == run.name and read(run / "checkpoint.json")["completed"]
    def sealed(path: Path) -> Any:
        data = path.read_bytes()
        # Exported archives can be relocated; use the original absolute receipt key.
        key = str(Path(marker["audit"]["run"]) / path.relative_to(run))
        if hashlib.sha256(data).hexdigest() != marker["files"][key]:
            raise ValueError(f"Sealed file mismatch: {path}")
        return json.loads(data)
    confirmation = sealed(run / "confirmation/result.json")
    selected = confirmation["selected_folder"]
    baseline = sealed(run / "unscheduled/candidate.json")["object"]
    result = []
    for path in [run / "unscheduled", *sorted(run.glob("p[0-9][0-9][0-9]"))]:
        candidate = sealed(path / "candidate.json")
        plan = {} if path.name == "unscheduled" else sealed(path / "planner.json")
        proposal = plan.get("candidate_text") or candidate.get("proposal")
        artifact = candidate.get("object") or (candidate.get("verification") or {}).get("library_sha256")
        a = static.get((run.name, artifact))
        is_final = selected == path.name
        if is_final and (not artifact or artifact != confirmation["selected_sha"]):
            raise ValueError(f"Confirmation SHA mismatch: {path}")
        vs = candidate.get("verification") or {}
        speed = candidate.get("paired_speedup") if vs.get("status") == "VALID" else None
        noise = confirmation.get("noise_flagged") if is_final else candidate.get("noise_flagged")
        independent = noise if type(noise) is bool else NA
        note = "archived Boolean" if type(noise) is bool else NA
        if is_final and run.name in flags:
            independent, note = True, flags[run.name]
        result.append(dict(run_id=run.name,proposal_id=path.name,outcome=candidate["outcome"],
            schedule=proposal if proposal else ("[]" if not plan else NA),
            planner_ref=str(path.relative_to(batch) / "planner.json") if plan else None,
            raw_response_files=[f"q{i:03d}.json.zst" for i in range(plan.get("q_prior",0)+1,plan.get("q_after",0)+1)],
            so_sha256=artifact or NA, static_source=a["label"] if a else NA,
            static_coverage="JOINED" if a else ("NO_ARCHIVED_KERNEL" if artifact else "NO_MACHINE_ARTIFACT"),
            KernelCodeKey=a["KernelCodeKey"] if a else NA,
            identity=a["IDENTITY_STATUS"] if a else ("SO_IDENTICAL_TO_BASELINE" if artifact==baseline else "KERNEL_IDENTITY_UNKNOWN"),
            **{k:a[k] if a else NA for k in METRICS},
            parallel=a["PARALLEL_CODEGEN"] if a else "PARALLEL_CODEGEN_UNKNOWN",
            search_speedup=speed, final_speedup=confirmation["paired_speedup"] if is_final else None,
            noise_flagged=independent,noise_evidence=note,noise_phase="confirmation" if is_final else "search",
            confirmation_rel_mad_pct=relative_mad([b/c for b,c in zip(confirmation["baseline_raw_ms"],confirmation["raw_ms"],strict=True)]) if is_final else None))
    if sum(r["final_speedup"] is not None for r in result)!=1:
        raise ValueError(f"Expected a single confirmation in {run.name}")
    return result


def main() -> None:
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch",type=Path,default=ROOT.parent/"feasibility-v1.1/P1-Batch1")
    ap.add_argument("--a1",type=Path,default=ROOT/"reports/a1.json")
    ap.add_argument("--noise-review",type=Path,default=ROOT/"reports/p1-confirmation-noise-review.json")
    ap.add_argument("--output",type=Path,default=ROOT/"reports")
    args=ap.parse_args()
    if args.output.resolve().is_relative_to(args.batch.resolve().parent):
        raise ValueError("Output overlaps frozen project")
    static={(r["run_id"],r["SO_SHA256"]):r for r in read(args.a1)["rows"]}
    if any(not a["KernelCodeKey"].get("abi") or not a["KernelCodeKey"].get("architecture") for a in static.values()):
        raise ValueError("A1 evidence lacks ABI-qualified keys")
    flags=read(args.noise_review)["flagged_runs"]
    seals=sorted((args.batch/"evidence/completed").glob("*.json"))
    if not seals:
        raise ValueError("No sealed receipts")
    rows=[row for seal in seals for row in rows_for(args.batch,seal,static,flags)]
    counts=dict(Counter(r["static_coverage"] for r in rows))
    out=dict(schema="m4-p1-correlation/1",sealed_runs=len(seals),proposals=len(rows)-len(seals),coverage=counts,rows=rows)
    args.output.mkdir(exist_ok=True,parents=True)
    (args.output/"m4-p1-correlation.json").write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
    lines=["# M4 × P1 · 逐提案静态证据关联","",
           f"{len(seals)} 条封存轨迹，{out['proposals']} 条提案和 {len(seals)} 个未调度基线。每条终验只归给实际选中的文件夹。",
           "缺失静态证据和缺失独立噪声标记均保留为未知。简表缩短调度，JSON 保留提案文本、请求索引、完整 SHA 和全部向量分类。",
           "", "|run / 提案|调度摘要|Kernel 身份 / 架构|Δ X/Y/Z|Δ 帧 B / 栈访问|并行|搜索 ×|终验 ×|噪声|",
           "|---|---|---|---|---|---|---:|---:|---|"]
    for r in rows:
        key=r["KernelCodeKey"]; code=(key["architecture"]+" "+key["scope_sha256"][:10]) if isinstance(key,dict) else NA
        raw=str(r["schedule"]).replace("|","&#124;").replace("\n"," ")
        sched=raw if len(raw)<=90 else raw[:87]+"…"
        ratios=[f"{r[k]:.4f}" if r[k] is not None else "—" for k in ("search_speedup","final_speedup")]
        show=lambda k: "?" if r[k]==NA else str(r[k])
        lines.append("| "+" | ".join([r["run_id"]+"/"+r["proposal_id"],sched,code,"/".join(show(k+"_DELTA") for k in ("XMM","YMM","ZMM")),
            show("STACK_FRAME_BYTES_DELTA")+"/"+show("STACK_MEMORY_OP_COUNT_DELTA"),r["parallel"],*ratios,str(r["noise_flagged"])])+" |")
    (args.output/"m4-p1-correlation.md").write_text("\n".join(lines)+"\n")
    print(f"{len(seals)} runs / {len(rows)} rows / {counts}")


if __name__=="__main__":
    main()
