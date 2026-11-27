"""Extract 2mm timing evidence from the immutable Gate A archive."""
import csv
import hashlib
import io
import json
from pathlib import Path
import statistics as st
import sys
import tarfile

here = Path(__file__).resolve().parent
archive = Path(sys.argv[1]) if len(sys.argv) > 1 else here.parents[1] / "ComPilot-P0-evidence.tar.gz"
rows = []
summary = {}
sources = {
    "native": "analyses/P0/native/paired.csv",
    "native-current": "analyses/P0/native-current/paired.csv",
    "s11": "runs/P0-2mm-MEDIUM-s11/confirmation/times.csv",
    "s23": "runs/P0-2mm-MEDIUM-s23/confirmation/times.csv",
}
with tarfile.open(archive, "r:gz") as tar:
    for key, path in sources.items():
        items = list(csv.DictReader(io.StringIO(tar.extractfile(path).read().decode())))
        for row in items:
            if row.get("kernel", "2mm") != "2mm":
                continue
            method = row.get("toolchain", row.get("label"))
            rows.append(dict(series=key, block=row["block"], order=row["order"], method=method,
                             ms=row["ms"], wall_s=row.get("wall_s", ""), source=path))
        subset = [r for r in rows if r["series"] == key and r["method"] in ("tiramisu","base")]
        values = [float(r["ms"]) for r in subset]
        m = st.median(values)
        summary[key] = dict(n=len(values), median_ms=m, scaled_mad_ms=1.4826*st.median(abs(x-m) for x in values),
                            min_ms=min(values), max_ms=max(values), order_medians={
                                str(i): st.median(float(r["ms"]) for r in subset if r["order"] == str(i))
                                for i in (1, 2)})
    native_current = list(csv.DictReader(io.StringIO(tar.extractfile(sources["native-current"]).read().decode())))
    context = []
    for kernel in ("gemm","2mm","jacobi2d","cholesky"):
        native = st.median(float(r["ms"]) for r in native_current if r["kernel"]==kernel and r["toolchain"]=="tiramisu")
        for seed in (11,23):
            path=f"runs/P0-{kernel}-MEDIUM-s{seed}/confirmation/times.csv"
            pairs = list(csv.DictReader(io.StringIO(tar.extractfile(path).read().decode())))
            base = st.median(float(r["ms"]) for r in pairs if r["label"]=="base")
            context.append(dict(kernel=kernel,seed=seed,standalone_ms=native,confirmation_base_ms=base,
                                delta_percent=100*(base/native-1),source=path))
    with (here/"other_kernels.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=context[0].keys());w.writeheader();w.writerows(context)
    for seed in (11, 23):
        for path in (f"runs/P0-2mm-MEDIUM-s{seed}/unscheduled/measure.json",
                     f"runs/P0-2mm-MEDIUM-s{seed}/confirmation/result.json"):
            raw = json.load(tar.extractfile(path))
            summary[path] = {k: v for k,v in raw.items() if k in
                             {"raw_ms","object_sha256","library_sha256","verification","base_verify","base_sha","selected_sha","median_paired_speedup"}}
with (here/"historical_raw.csv").open("w", newline="") as f:
    w=csv.DictWriter(f,fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
summary["archive_sha256"]=hashlib.sha256(archive.read_bytes()).hexdigest()
(here/"historical_summary.json").write_text(json.dumps(summary,indent=2)+"\n")

