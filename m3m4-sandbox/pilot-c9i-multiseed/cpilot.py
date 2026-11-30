"""Online B-prime expansion using the unmodified M3 controller and frozen VG binding."""
import argparse
from collections import Counter
import csv
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import subprocess
import time
from unittest.mock import patch

from abpilot import CAP, SEED, HERE, FROZEN, Planner, M4, context_for, save
import nativepilot
from scripts import verify_real_vg_macro_edge as vg
from m3_search.controller import Config, Controller, derive_skeleton
from m3_search.keys import ArtifactCacheKey, KernelCodeKey, MeasurementCacheKey
from m3_search.state import SearchNode, fingerprint
from m4_static.binary_e1 import compare
from m4_static.schema import serialize
from semantics import parse_arm, precheck
import binding

def timing_receipt(rec):
    noise = abs(rec["paired_speedup"]-1) <= max(.01, 2*rec["scaled_MAD"])
    blocks = list(map(list, zip(rec["baseline_raw_ms"], rec["raw_ms"], strict=True)))
    assert len(blocks) == rec["blocks"]
    return dict(paired_blocks=blocks, noise_flagged=noise,
                measurement_status="UNCONFIRMED" if noise else "CONFIRMED",
                measurement_ref=rec["raw_file"])


class Hooks:
    def __init__(self, b, planner, base):
        self.b, self.planner, self.base = b, planner, base
        self.run = b.run
        self.workload = b.kernel + "-MEDIUM"
        self.m4 = M4(b, self.run)
        self.base_static = self.m4.observe_baseline()
        self.prior = []
        self.nodes = {}
        self.physical = Counter()
        with (FROZEN/"working_set_report.csv").open() as f:
            row, = [r for r in csv.DictReader(f) if (r["kernel"],r["size"]) == (b.kernel,"MEDIUM")]
        self.source = vg.sha(b.src)
        assert self.source == row["generator_sha256"]
        self.shape = tuple(int(x) for dims in re.findall(r'\[([^\]]+)\]',row["buffers"]) for x in dims.split(","))
        self.io = row["dtype"] + "/" + row["buffers"]
        self.compiler = vg.sha(b.server)
        libs = subprocess.check_output(["ldd",str(b.server)], text=True)
        self.libs = {name:vg.sha(Path(path)) for name,path in re.findall(r'^\s*(\S+) => (/\S+)',libs,re.M)
                     if any(word in name.lower() for word in ("llvm","halide","tiramisu"))}
        save(self.run/"compiler-libraries.json",self.libs)
        self.compiler = fingerprint([self.compiler,self.libs])
        self.target = fingerprint([vg.sha(FROZEN/"target_profile.yaml"),Path("/proc/cpuinfo").read_text().split("\n\n")[0].split("flags")[1].splitlines()[0]])
        self.execution = fingerprint([vg.sha(nativepilot.WORK/"execution_profile.yaml"),vg.sha(HERE/"stage1/pin.so")])
        self.protocol = fingerprint([vg.sha(Path(nativepilot.measure.__file__)),vg.sha(Path(nativepilot.__file__)),
                                     vg.sha(nativepilot.measure.VERIFY/"bin/time_kernel"),b.seed,"search",3])
        self.verifier = fingerprint([b.seed]+[vg.sha(nativepilot.measure.VERIFY/name) for name in ("verify.py","oracle.py","inputs.py","specs.json")])
        self.start(None, self.run/"unscheduled")

    def start(self, controller, folder):
        self.ctl, self.folder = controller, folder
        self.b.clean_folder(folder)
        self.rec = dict(S=0,B=0,V=0,E=0)

    def key(self, rec, static):
        k = KernelCodeKey(**serialize(static)["KernelCodeKey"])
        cpus = tuple(self.b.measure.cpus)
        if cpus != (4,2,6,0) or self.b.measure.primary != 4:
            raise ValueError(f"Unexpected configured placement {cpus}, primary={self.b.measure.primary}")
        def lib(part):
            hits = {name:digest for name,digest in self.libs.items() if part in name.lower()}
            if not hits:
                raise ValueError("missing dynamic compiler library identity "+part)
            return fingerprint(hits)
        key = MeasurementCacheKey(ArtifactCacheKey(rec["object"]),k,self.workload,self.source,self.shape,
            self.io,self.compiler,"LLVM embedded in Halide DSO:"+lib("halide"),lib("halide"),vg.sha(Path(__import__("tiralib.tiramisu.tiramisu_program",fromlist=["x"]).__file__)),
            (vg.sha(FROZEN/"configs/config.yaml"),vg.sha(FROZEN/"compiler_flags_report.md")),self.target,self.execution,
            len(cpus),cpus,self.protocol,self.base["object"],self.verifier)
        save(self.folder/"measurement-contract.json",dict(key=asdict(key),digest=key.digest,
             execution_contract_fingerprint=key.execution_contract_fingerprint))
        return key

    def request(self, context):
        messages = [dict(role="system",content=self.planner.system),dict(role="user",content=context)]
        return messages,str(self.run/f"q{self.planner.T+1:03}.intent.json")

    def propose(self, request):
        raw = self.planner.ask(request[-1]["content"])
        path = self.run/f"q{self.planner.T:03}.json"
        receipt = json.loads(path.read_text())
        if receipt["request"]["messages"] != request:
            raise RuntimeError("archived request differs from controller")
        return receipt["response"],str(path)

    def parse(self, raw):
        p,declared,_ = parse_arm(raw["choices"][0]["message"]["content"],"Bprime")
        precheck("Bprime",declared,p,True)
        if p.decision=="STOP" or declared=="STOP":
            return {"decision":"STOP"}
        return {"schedule":[x.render() for x in p.actions]}

    def bind(self, parent, schedule):
        original = binding.bind
        def capture(*args, **kwargs):
            result = original(*args, **kwargs)
            self.schedule = result[0]
            save(self.folder/"vg.json",dict(steps=result[2],calls=result[3],canonical=str(self.schedule)))
            return result
        with patch.object(binding,"bind",capture):
            bound = vg.bind_full(self.b.p,self.b.ids,self.source,list(self.shape),self.workload,
                                 "+".join(schedule),controller_state=True)
        bound["native_checks"] = len(bound["native_results"])
        self.physical["S"] += bound["native_checks"]
        return bound

    def legal(self, bound):
        return dict(ok=all(v is True for v in bound["native_results"]),native_checks=0)

    def build(self, bound):
        sched = self.schedule
        self.rec.update(canonical=str(sched),key="ast:"+str(sched),proposal="+".join(bound["active_schedule"]),
                        T=1,parallel=any(a.is_parallelization() for a in sched.optims_list))
        try:
            path = self.b.compile(sched,self.rec,"candidate")
        finally:
            for k in ("S","B"):
                self.physical[k] += self.rec[k]
        self.rec["object"] = vg.sha(path)
        self.path = path
        static = self.m4.analyze(self.rec)
        save(self.folder/"static.json",serialize(static))
        res = dict(ok=True,ref=str(self.b.artifact_dir/self.rec["object"]),static=static,
                   artifact_key=ArtifactCacheKey(self.rec["object"]))
        res["measurement_key"] = self.key(self.rec,static)
        return res

    def static(self, built):
        return serialize(built["static"])

    def m4_event(self,parent,built,intrinsic):
        cur = dict(built["static"],candidate_id=self.folder.name)
        row = serialize(compare(cur,self.base_static,self.prior))
        self.prior.append(cur)
        save(self.folder/"m4.json",row)
        return row

    def validate(self, built):
        self.physical["V"] += 1
        self.rec["V"] = 1
        with nativepilot.timing_lock():
            result = self.b.measure.verify(self.path,self.rec["parallel"],self.b.seed)
        self.rec["verification"] = result
        out = self.folder/"validation.json"
        save(out,result)
        return dict(validation_status=result["status"],validation_ref=str(out))

    def measure(self, built):
        self.physical["E"] += 1
        base = self.b.base_item()
        self.rec["baseline_sha256"] = base[1]
        with nativepilot.timing_lock():
            self.rec.update(self.b.measure.paired(self.folder,base,(self.path,self.rec["object"],self.rec["parallel"]),self.folder.name))
        self.rec.update(E=1,outcome="ran",feedback="Verified search measurement.")
        self.b.commit(self.rec,self.path,self.folder,False)
        return timing_receipt(self.rec)

def run(args):
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_file(str(HERE/"tokenizer/tokenizer.json"))
    count = lambda s:len(tokenizer.encode(s,add_special_tokens=False).ids)
    out = Path(args.out).resolve()
    out.relative_to(HERE)
    planner = Planner(args.kernel,"C",out)
    b = nativepilot.open_backend(args.kernel,SEED,out)
    try:
        base = b.baseline()
        if base["outcome"]!="ran":
            raise RuntimeError(base["feedback"])
        hooks = Hooks(b,planner,base)
        bound = hooks.bind(None,[])
        if not bound["ok"]:
            raise RuntimeError(bound)
        node = SearchNode("root",None,0,hooks.workload,[],[],bound["iterator_lineage"],bound["computation_scope"],{},"")
        derive_skeleton(node,bound,[])
        node.skeleton_key = bound["skeleton_key"]
        node.canonical_skeleton = bound["canonical_skeleton"]
        key = hooks.key(base,hooks.base_static)
        node.artifact_key,node.measurement_key = key.artifact.digest,key.digest
        node.validation_status = base["verification"]["status"]
        node.validation_ref = str(out/"unscheduled/candidate.json")
        for k,v in timing_receipt(base).items():
            setattr(node,k,v)
        ctl = Controller(node,Config(seed=SEED,budget_limit=CAP,run_id=str(out),source=hooks.source,compiler=hooks.compiler,target=hooks.target),baseline_key=key)
        original = context_for(b,base)
        if args.preflight:
            print(json.dumps(dict(root=node.skeleton_key,measurement_key=key.digest,context_tokens=count(original))),flush=True)
            return
        analysis = planner.ask(original+"\nAnalyze this loop nest and dependencies. Do not propose a schedule yet.",kind="init")
        context = original+"\nInitialization analysis:\n"+(analysis or "[truncated]")+"\nReturn the next full schedule, or STOP."
        ctl.ledger["T"] = planner.T
        ctl.save(out/"controller")
        save(out/"init.json",dict(analysis=analysis,T=planner.T))
        reason = "BUDGET"
        while planner.T<CAP:
            folder = out/f"p{len(ctl.tree.attempts)+1:03}"
            hooks.start(ctl,folder)
            before = planner.T
            a = ctl.step(hooks,required_input=context,token_count=count)
            if a is None:
                reason="FRONTIER_EXHAUSTED"
                break
            extra = planner.T-before-1
            if extra < 0:
                raise RuntimeError("controller/planner budget mismatch")
            ctl.ledger["T"] += extra
            a.ledger_delta["T"] += extra
            a.ledger_after["T"] = ctl.ledger["T"]
            assert ctl.ledger["T"]==planner.T
            hooks.rec.update(status=a.status)
            save(folder/"adapter.json",hooks.rec)
            b.cleanup()
            ctl.save(out/"controller")
            save(folder/"attempt.json",asdict(a))
            print(json.dumps(dict(T=planner.T,status=a.status,parent=a.parent_id,child=a.child_id,error=a.stages.get("ERROR"))),flush=True)
        best = ctl.tree.global_best
        chosen = ctl.tree.nodes[best["node_id"]] if best and best["reward"]>0 else node
        picked = out/"unscheduled"
        if chosen.parent_id is not None:
            picked = Path(chosen.measurement_ref).resolve().parent
            picked.relative_to(out)
        rec = json.loads((picked/"candidate.json").read_text())
        if ArtifactCacheKey(rec["object"]).digest != chosen.artifact_key:
            raise RuntimeError("Selected node and retained measurement ELF disagree")
        winner = dict(object=rec["object"],parallel=rec["parallel"],canonical=rec["canonical"],folder=picked.name,
                      selected_node=chosen.node_id,selected_schedule=chosen.active_schedule)
        totals = dict(seed=SEED, nodes=len(ctl.tree.nodes), edges=len(ctl.tree.edges),
                      skeleton_stats={k:asdict(v) for k,v in ctl.tree.skeleton_stats.items()},
                      artifact_hits=ctl.tree.artifact_hits,global_best=best,
                      cache_hits=sum(a.cache_source is not None for a in ctl.tree.attempts),
                      execution_contract_fingerprint=ctl.execution_contract_fingerprint,T=planner.T, logical_opt=planner.opt, optimization_requests=sum(e["kind"]=="opt" for e in planner.events),
                      stop=reason,ledger=ctl.ledger,physical_search=dict(hooks.physical),winner=winner,
                      noise_withheld=sum(a.stages.get("RESULT",{}).get("noise_flagged") is True for a in ctl.tree.attempts),
                      statuses=dict(Counter(a.status for a in ctl.tree.attempts)))
        save(out/"summary.json",totals)
        # Frozen confirmation verifies and times the M3 winner using the retained exact ELF.
        with patch.object(b,"winners",lambda:[winner]),patch.object(b,"objects",b.artifact_dir):
            conf=b.confirm()
        save(out/"summary.json",dict(totals,confirmation=conf))
    finally:
        b.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--kernel",required=True,choices=("3mm","gemm","fdtd-2d"))
    parser.add_argument("--out",required=True)
    parser.add_argument("--preflight",action="store_true")
    run(parser.parse_args())

