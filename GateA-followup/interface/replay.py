"""P0-only paired model replay and original-response recovery. No kernel execution.

On the archived P0 server: source observed/p0env.sh, use its P0_PY interpreter.
Run phases separately; 'request' requires the archived P0 vLLM service.
"""
import argparse
import concurrent.futures
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import urllib.request

ROOT = Path("/root/ComPilot-research/feasibility-v1.1")
HERE = Path(__file__).resolve().parent

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False)+"\n", encoding="utf-8")
    tmp.replace(path)

def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()

def grammar(levels):
    """Bind computation IDs lexically, leave post-transform levels to runtime binding."""
    ids = " | ".join(f'"{c}"' for c in sorted(levels))
    return '''root ::= "<schedule>" (cmd ("+" cmd)* | "no_further_transformations") "</schedule>"
cmd ::= comp "." op
comp ::= ''' + ids + '''
op ::= ("Parallelize(" | "Reverse(") level ")" | ("Interchange(" | "Skew(") level "," level ")" | "Fuse(" comp "," level ")" | "Unroll(" level "," num ")" | "Tile2D(" level "," level "," num "," num ")" | "Tile3D(" level "," level "," level "," num "," num "," num ")"
level ::= "L" ("-1" | "0" | num)
num ::= [1-9] [0-9]*
'''

def payload(item, arm):
    request = read(ROOT/item["query"])["request"]
    assert digest(request)==item["request_sha256"]
    if arm == "A":
        return request
    request = copy.deepcopy(request)
    scope = ", ".join(f"{c}=L0..L{n}" for c,n in item["levels"].items())
    request["messages"][-1]["content"] += (
        "\n\nInterface instruction for this reply: Return only the complete <schedule> block, "
        "without prose. Initial loop-level ranges by computation: "+scope+
        ". Each later action refers to levels in the tree after the preceding actions. "
        "The stop token is allowed. Choose operations and parameters yourself.")
    request["structured_outputs"]={"grammar":grammar(item["levels"])}
    return request

def post(item, arm):
    request=payload(item, arm)
    url="http://127.0.0.1:17604/v1/chat/completions"
    message=urllib.request.Request(url, data=json.dumps(request).encode(),
                                   headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(message, timeout=180) as response:
        reply=json.load(response)
    return dict(run=item["run"],cid=item["cid"],original=item["original"],arm=arm,
                request_sha256=digest(request),request=request,response=reply)

def model_requests(data):
    contexts=read(data/"paired_contexts.json")
    out=data/"model_responses"
    out.mkdir(exist_ok=True)
    tasks=[]
    for i,item in enumerate(contexts):
        order=("A","B") if i%2==0 else ("B","A")
        for arm in order:
            dest=out/f"{item['run']}_{item['cid']}_{arm}.json"
            if dest.is_file():
                old=read(dest)
                assert old["request_sha256"]==digest(payload(item,arm))
            else:
                tasks.append((item,arm,dest))
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures={pool.submit(post,item,arm):dest for item,arm,dest in tasks}
        for future in concurrent.futures.as_completed(futures):
            dest=futures[future]
            write(dest,future.result())
            print(dest.name,flush=True)

def check(data, mode):
    result=[]
    with tempfile.TemporaryDirectory(prefix="p0-interface-") as temp:
        original_dir=Path.cwd()
        try:
            os.chdir(temp)
            import compilot_utils as cu
            from tiralib.config import BaseConfig
            from tiralib.tiramisu import TiramisuProgram, Schedule
            from tiralib.tiramisu.function_server import FunctionServer
            programs={}
            if mode=="recovery":
                events=[dict(**r,arm="casefold") for r in read(data/"case_recoveries.json")]
            else:
                events=[]
                for path in sorted((data/"model_responses").glob("*.json")):
                    record=read(path)
                    response=record["response"]["choices"][0]
                    events.append(dict(run=record["run"],cid=record["cid"],arm=record["arm"],
                                       original=record["original"],finish=response["finish_reason"],
                                       proposal=cu.extract_transformation_commands(response["message"]["content"])))
                assert len(events)==40
            for e in events:
                run=e["run"]; basedir=ROOT/"runs"/run
                if run not in programs:
                    setup=read(basedir/"30-setup.json"); spec=read(basedir/"30-program.json")
                    scratch=Path(temp)/run; scratch.mkdir()
                    ident=setup["ident"]; archived=Path(setup["scratch"]); bin_path=archived/(ident+"_server")
                    if not bin_path.is_file():
                        raise FileNotFoundError(bin_path)
                    for suffix in ["_server","_wrapper.h"]:
                        (scratch/(ident+suffix)).symlink_to(archived/(ident+suffix))
                    prog=TiramisuProgram.from_annotations(spec["annotations"],Path(spec["source"]).read_text())
                    prog.temp_files_identifier=ident
                    BaseConfig.base_config.workspace=str(scratch)
                    prog.server=FunctionServer(prog,reuse_server=True)
                    programs[run]=(prog,spec["ids"],scratch)
                prog,ids,scratch=programs[run]
                BaseConfig.base_config.workspace=str(scratch)
                proposal=e["proposal"]
                e.update(nonempty=bool(proposal and "no_further_transformations" not in proposal),
                         parsed=False,legal=False)
                if not e["nonempty"]:
                    e["status"]="stop" if proposal else "no_proposal"
                else:
                    bindings, native_calls = [], []
                    original_add, original_run = Schedule.add_optimizations, FunctionServer.run
                    def trace_add(s, actions):
                        entry=dict(before=str(s.tree), actions=[type(action).__name__ for action in actions])
                        bindings.append(entry)
                        try:
                            return original_add(s, actions)
                        finally:
                            entry.update(after=str(s.tree), params=[str(getattr(a,"params",None)) for a in actions])
                    def trace_native(server, operation="legality", schedule=None, *args, **kwargs):
                        assert operation=="legality", operation
                        entry=dict(operation=operation, schedule=str(schedule or ""))
                        native_calls.append(entry)
                        try:
                            result=original_run(server,operation,schedule,*args,**kwargs)
                            entry.update(legality=result.legality, actual_tree=result.isl_ast)
                            return result
                        except Exception as exc:
                            entry["error"]=type(exc).__name__
                            raise
                    Schedule.add_optimizations, FunctionServer.run = trace_add, trace_native
                    try:
                        schedule=cu.llm_sched_str_to_sched(proposal,prog,prog.annotations,ids)
                        e.update(parsed=True,canonical=str(schedule))
                        e["legal"]=bool(prog.server.run("legality",schedule).legality)
                        e["status"]="legal" if e["legal"] else "illegal"
                    except Exception as exc:
                        e.update(status="native_error" if e["parsed"] else "parse_or_bind_reject",
                                 detail=f"{type(exc).__name__}: {exc}")
                    finally:
                        Schedule.add_optimizations, FunctionServer.run = original_add, original_run
                        e.update(bindings=bindings, native_calls=native_calls)
                if e["parsed"]:
                    # How many of these legal candidates are actually new to THIS historical context?
                    prior=[read(p) for p in sorted(basedir.glob("p*/candidate.json"))
                           if p.parent.name<e["cid"]]
                    e["seen_text_or_ast"]=any(
                        (p.get("proposal") and "".join(p["proposal"].lower().split())=="".join(proposal.lower().split()))
                        or p.get("canonical")==e["canonical"] for p in prior)
                result.append(e)
                print(run,e["cid"],e["arm"],e["status"],flush=True)
        finally:
            os.chdir(original_dir)
    write(data/f"{mode}_results.json",result)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["request","recovery","paired"])
    parser.add_argument("--data",type=Path,default=HERE)
    args=parser.parse_args()
    data=args.data.resolve()
    if args.mode=="request":
        model_requests(data)
    else:
        check(data,args.mode)
