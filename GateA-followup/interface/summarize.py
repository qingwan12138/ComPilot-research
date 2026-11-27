"""Produce auditable paired endpoints from saved model replies and native results."""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

HERE=Path(__file__).resolve().parent

def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def endpoints(event):
    return {
        "candidate":event["nonempty"],
        "parsed":event["parsed"],
        "legal":event["legal"],
        "novel_legal":event["legal"] and not event["seen_text_or_ast"],
    }

def main():
    contexts=load(HERE/"paired_contexts.json")
    events=load(HERE/"paired_results.json")
    pairs=defaultdict(dict)
    for event in events:
        arms=pairs[(event["run"],event["cid"])]
        assert event["arm"] not in arms
        arms[event["arm"]]=event
    assert len(pairs)==len(contexts)==20 and len(events)==40
    cross=defaultdict(Counter); kernels=defaultdict(Counter); strata=defaultdict(Counter)
    raw=HERE/"model_responses"
    rows=[]
    for item in contexts:
        run=item["run"]; cid=item["cid"]; kernel=run.split("-")[1]
        a,b=(pairs[run,cid][arm] for arm in ("A","B"))
        aa,bb=endpoints(a),endpoints(b)
        for name in aa:
            cross[name][f"{int(aa[name])}{int(bb[name])}"]+=1
        for e in (a,b):
            reply=load(raw/f"{run}_{cid}_{e['arm']}.json")
            assert reply["request_sha256"]==item["request_sha256"] if e["arm"]=="A" else "grammar" in reply["request"]["structured_outputs"]
            for name,value in endpoints(e).items():
                kernels[kernel][e["arm"]+"_"+name]+=int(value)
                strata[e["original"]][e["arm"]+"_"+name]+=int(value)
            rows.append(dict(kernel=kernel,run=run,p=cid,original=e["original"],arm=e["arm"],
                             finish=e["finish"],completion_tokens=reply["response"]["usage"]["completion_tokens"],
                             **endpoints(e),status=e["status"],action_prefix_count=len(e.get("bindings",[])),
                             native_calls=len(e.get("native_calls",[])),proposal=e["proposal"] or "",
                             reason=e.get("detail",""),raw_file=f"model_responses/{run}_{cid}_{e['arm']}.json"))
    with (HERE/"paired_ledger.csv").open("w",newline="",encoding="utf-8-sig") as fp:
        w=csv.DictWriter(fp,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    counts=defaultdict(Counter); statuses=defaultdict(Counter)
    for row in rows:
        statuses[row["arm"]][row["status"]]+=1
        for metric in ("candidate","parsed","legal","novel_legal"):
            counts[row["arm"]][metric]+=int(row[metric])
    (HERE/"paired_summary.json").write_text(json.dumps(dict(n_pairs=len(pairs),endpoints=counts,
        cross_A_B=cross,by_kernel=kernels,by_original=strata,statuses=statuses),indent=2)+"\n",encoding="utf-8")
if __name__=="__main__":
    main()
