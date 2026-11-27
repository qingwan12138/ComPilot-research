"""Select the original P0 optimization candidates that actually ran and passed numerical verification."""
from pathlib import Path
import csv
import hashlib
import json
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def dump(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str, allow_nan=False) + "\n")
    tmp.replace(path)


def build():
    manifest = dict(line.split("  ", 1)[::-1] for line in (ROOT/"manifest.sha256").read_text().splitlines())
    ledger = list(csv.DictReader((ROOT/"analyses/P0/p0-run-ledger.csv").open()))
    selected = []
    for runrow in ledger:
        run = ROOT/"runs"/runrow["run"]
        checkpoint = read(run/"checkpoint.json")
        queries = sorted(p for p in run.glob("q*.json") if read(p)["kind"] == "opt")
        candidates = sorted(run.glob("p[0-9][0-9][0-9]/candidate.json"))
        count = 0
        for query, candidate in zip(queries, candidates, strict=True):
            c = read(candidate)
            q = read(query)
            assert q["status"] == 200 and q["retry"] == 0
            text = q["response"]["choices"][0]["message"]["content"]
            original = re.search(r"<schedule>(.*?)</schedule>", text.replace("\n", ""))
            extracted = original[1].replace(" ", "").replace(chr(96), "") if original else None
            assert extracted == c.get("proposal")
            if c.get("E", 0) != 1:
                continue
            mpath = candidate.with_name("measure.json")
            m = read(mpath)
            assert c["V"] == c["B"] == 1 and c["outcome"] == "ran"
            assert m["verification"]["status"] == m["status"] == "VALID" and m["verify_rc"] == 0
            assert c["object"] == m["library_sha256"] and m["verification"]["seed"] == checkpoint["seed"]
            files = {"candidate": candidate, "receipt": query, "measurement": mpath,
                     "program": run/"program.json", "generator": Path(read(run/"program.json")["source"])}
            fingerprints = {field: sha(path) for field, path in files.items()}
            for field in ("candidate", "receipt", "measurement", "program"):
                assert manifest[str(files[field].relative_to(ROOT))] == fingerprints[field]
            selected.append(dict(id=run.name+"-"+candidate.parent.name, kernel=checkpoint["kernel"],
                                 size="MEDIUM", seed=checkpoint["seed"], p=candidate.parent.name,
                                 q=query.stem, request_id=q["response"]["id"], original_dsl=extracted,
                                 original_canonical=c["canonical"], original_object_sha256=m["object_sha256"],
                                 original_library_sha256=m["library_sha256"], original_verified=m["status"],
                                 reply_sha256=digest(text), paths={k:str(v.relative_to(ROOT)) for k,v in files.items()},
                                 sha256=fingerprints))
            count += 1
        assert count == int(runrow["E"]) == int(runrow["V"])
    assert len(selected) == len({r["id"] for r in selected}) == 41
    return selected


if __name__ == "__main__":
    rows = build()
    dump(HERE/"inventory.json", rows)
    print(len(rows), "original raw request/reply, verified object and source tuples")
