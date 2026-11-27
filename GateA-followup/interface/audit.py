"""Attribute original P0 events and select deterministic paired-replay contexts.

Usage: python audit.py [archive] [output_directory]
"""
import collections
import csv
import hashlib
import json
import re
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parents[1] / "ComPilot-P0-evidence.tar.gz"

INVALID = [
    ("Loop level L", "level_out_of_range"),
    ("Cannot update the loop tree", "native_prefix_illegal"),
    ("Malformed command", "command_form"),
    ("Parallelization in", "parallel_level_policy"),
    ("Interchange requires perfectly nested", "interchange_nesting"),
    ("Unknown computation ID", "unknown_computation"),
    ("Unknown transformation", "unknown_operation"),
    ("No valid skewing factors", "skew_solver_empty"),
    ("Tiling needs adjacent", "tiling_nonadjacent"),
    ("Unrolling factor", "unroll_exceeds_extent"),
    ("Invalid loop level", "level_token"),
    ("Wrong number of arguments", "arity"),
]

def extract(text, flags=0):
    match = re.search(r"<schedule>(.*?)</schedule>", text.replace("\n", ""), flags)
    return match.group(1).replace(" ", "").replace("`", "") if match else None

def digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True).encode()
    return hashlib.sha256(raw).hexdigest()

def classify(outcome, candidate, reply, stderr, driver):
    text = reply["message"]["content"]
    if outcome == "invalid":
        for prefix, label in INVALID:
            if candidate["feedback"].startswith(prefix):
                return label
        raise ValueError(candidate["feedback"])
    if outcome == "no_proposal":
        if not text.strip():
            return "empty_response"
        if reply["finish_reason"] == "length":
            return "length_limit"
        if extract(text, re.I):
            return "case_only_tags"
        if "</schedule>" in text.lower():
            return "unpaired_closer"
        if "<schedule>" in text.lower():
            return "unpaired_opener"
        if re.search(r"comp\d+\.(?:Parallelize|Tile|Interchange|Reverse|Unroll|Skew|Fuse)", text, re.I):
            return "no_tag_pair_dsl_mention"
        return "no_tag_pair_no_dsl_mention"
    if outcome == "crash":
        if "returned non-zero exit status 134" in candidate.get("exception", ""):
            assert "compute_recursively_max_AST_depth" in driver and "index out of bounds" in driver
            assert "legality" in candidate["native_calls"][-1]["operation"]
            return "legality_ast_abort"
        if "Symbol not found: c7" in stderr and candidate["rc"] == -6:
            return "halide_codegen_symbol"
        raise ValueError(candidate)
    return outcome

def save_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def main(archive, out):
    out.mkdir(exist_ok=True, parents=True)
    with tarfile.open(archive) as tf:
        files = {m.name: tf.extractfile(m).read() for m in tf if m.isfile()
                 and m.name.startswith("runs/") and
                 re.search(r"(candidate\.json|q\d+\.json|server\.stderr|driver-\d+\.log|30-program\.json)$", m.name)}
    runs = sorted({n.split("/")[1] for n in files})
    rows, samples, case_recoveries, query_shapes = [], [], [], collections.Counter()
    init = http = 0
    for run in runs:
        base = f"runs/{run}/"
        _, kernel, _, seedstr = run.split("-")
        program = json.loads(files[base + "30-program.json"])
        depths = {cid: len(program["annotations"]["computations"][names[0]]["iterators"])-1
                  for cid, names in program["ids"].items()}
        queries = sorted(n for n in files if n.startswith(base) and re.search(r"/q\d+\.json$", n))
        candidates = sorted(n for n in files if n.startswith(base) and re.search(r"/p\d+/candidate.json$", n))
        opts = []
        for n in queries:
            q = json.loads(files[n])
            http += 1
            query_shapes[tuple(sorted(q["request"]))] += 1
            assert q["status"] == 200 and q["retry"] == 0
            if q["kind"] == "opt":
                opts.append((n, q))
            elif q["kind"] == "init":
                init += 1
            else:
                raise ValueError(q["kind"])
        used = set()
        for (qn, q), cn in zip(opts, candidates, strict=True):
            candidate = json.loads(files[cn])
            cid = cn.split("/")[-2]
            reply = q["response"]["choices"][0]
            text = reply["message"]["content"]
            original = extract(text)
            assert original == candidate.get("proposal")
            status = candidate["outcome"]
            stderr = files.get(cn.replace("candidate.json", "server.stderr"), b"").decode(errors="replace")
            drivers = [n for n in files if n.startswith(base+"driver-")]
            exc = candidate.get("exception", "")
            log = ""
            if "returned non-zero exit status 134" in exc:
                log, = [n for n in drivers if candidate["canonical"] in files[n].decode(errors="replace")
                        or candidate["legality_ast"] in files[n].decode(errors="replace")]
            code = classify(status, candidate, reply, stderr, files.get(log,b"").decode(errors="replace"))
            relaxed = extract(text, re.I)
            event = {"kernel": kernel, "seed": int(seedstr[1:]), "P": int(cid[1:]),
                     "Q": int(Path(qn).stem[1:]), "outcome": status, "subclass": code,
                     "T": candidate.get("T", 0), "finish_reason": reply["finish_reason"],
                     "completion_tokens": q["response"]["usage"]["completion_tokens"],
                     "chars":len(text), "open_exact":text.count("<schedule>"),
                     "close_exact":text.count("</schedule>"), "open_casefold":text.lower().count("<schedule>"),
                     "close_casefold":text.lower().count("</schedule>"),
                     "has_dsl_mention":bool(re.search(r"comp\d+\.(?:Parallelize|Tile|Interchange|Reverse|Unroll|Skew|Fuse)",text,re.I)),
                     "relaxed_extract":relaxed if status=="no_proposal" else "",
                     "prefix_bindings":len(candidate.get("bindings",[])), "S":candidate.get("S",0),
                     "B":candidate.get("B",0), "V":candidate.get("V",0), "E":candidate.get("E",0),
                     "proposal": original or "", "reason": candidate.get("feedback",""),
                     "stderr":stderr[:650] if status=="crash" else "", "driver_log":log,
                     "query_path":qn, "candidate_path":cn, "request_sha256":digest(q["request"])}
            rows.append(event)
            if status=="no_proposal" and relaxed:
                case_recoveries.append(dict(run=run, cid=cid, proposal=relaxed))
            # Per kernel: 2 failure types x 2 seeds, plus 1 successful control (s11).
            if status not in used and (status in ("invalid","no_proposal") or
                                       (status=="ran" and seedstr=="s11")):
                used.add(status)
                samples.append(dict(run=run, cid=cid, query=qn, original=status,
                                    request_sha256=event["request_sha256"], levels=depths))
    assert len(rows)==373 and len(samples)==20 and len(case_recoveries)==31
    totals=collections.Counter(r["outcome"] for r in rows)
    assert dict(totals)==dict(ran=41,invalid=176,crash=4,duplicate=16,no_proposal=114,stop=3,illegal=19)
    save_csv(out/"events.csv", rows)
    for name, obj in (("paired_contexts",samples), ("case_recoveries",case_recoveries),
                     ("audit_summary",dict(queries=http, init=init, P=len(rows), T=sum(r["T"] for r in rows),
                         outcomes=totals, subclasses=collections.Counter(r["subclass"] for r in rows),
                         request_fields=[{"fields":list(k),"count":v} for k,v in query_shapes.items()],
                         archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest()))):
        (out/(name+".json")).write_text(json.dumps(obj, indent=2, ensure_ascii=False)+"\n",encoding="utf-8")

if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv)>1 else ARCHIVE,
         Path(sys.argv[2]) if len(sys.argv)>2 else HERE)
