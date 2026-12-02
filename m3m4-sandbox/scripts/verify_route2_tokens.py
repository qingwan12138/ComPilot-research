"""Offline size audit of complete Qwen requests; never opens a transport or native runtime."""
from __future__ import annotations

import argparse
from copy import deepcopy
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import types
import unicodedata as ud

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from m3_search.controller import Config
from m3_search.state import SearchNode, fingerprint
from phase2_g.controller import GroundedController
from phase2_g.messages import read_bdouble, WindowedPost, WindowExceeded
from phase2_g.native_runner import shared_program
from phase2_g.state import State
from phase2_stage1a.cache import Scope
from phase2_stage1a.evidence import ARCHIVE_SHA256, digest, extracted_runs
from scripts.verify_phase2_stage1bc import ARCHIVE, trace

OLD = "c5e7d10cb276b2adc5ceec7ae66385a12a80428a"
CASES = [("gemm-MEDIUM-s53-A", "p027", 0), ("3mm-MEDIUM-s11-D", "p015", 0),
         ("3mm-MEDIUM-s11-D", "p015", 3), ("fdtd-2d-MEDIUM-s11-D", "p022", 0),
         ("3mm-MEDIUM-s11-E", "p004", 6)]


def read(path):
    return json.loads(path.read_bytes())


def unicode_class(prefix):
    # Translate the pinned Unicode properties for Python's stdlib regex engine.
    ranges, start = [], None
    for cp in range(sys.maxunicode + 2):
        present = cp <= sys.maxunicode and ud.category(chr(cp)).startswith(prefix)
        if present and start is None:
            start = cp
        if not present and start is not None:
            ranges.append(chr(start) if cp == start + 1 else chr(start) + "-" + chr(cp - 1))
            start = None
    return "".join(ranges)


class OfflineQwen:
    """Only supports the pinned NFC, Unicode split, ByteLevel BPE and two-message ChatML."""
    def __init__(self, tokenizer):
        spec = read(tokenizer)
        split, bytelevel = spec["pre_tokenizer"]["pretokenizers"]
        if (spec["normalizer"]["type"], split["type"], bytelevel["type"], spec["model"]["type"]) != (
                "NFC", "Split", "ByteLevel", "BPE"):
            raise ValueError("unexpected tokenizer architecture")
        pattern = split["pattern"]["Regex"]
        for code in ("L", "N"):
            prop = r"\p{" + code + "}"
            chars = unicode_class(code)
            # Replace the single negated-class occurrences and standalone terms separately.
            pattern = pattern.replace(prop + r"\p{N}]", chars + r"\p{N}]") if code == "L" else pattern
            pattern = pattern.replace(prop + "]", chars + "]")
            pattern = pattern.replace(prop, "[" + chars + "]")
        self.pattern = re.compile(pattern)
        initial = list(range(33, 127)) + list(range(161, 173)) + list(range(174, 256))
        others = [i for i in range(256) if i not in initial]
        self.alphabet = {i: chr(i) for i in initial}
        self.alphabet.update({v: chr(256+i) for i, v in enumerate(others)})
        merges = spec["model"]["merges"]
        self.rank = {tuple(row.split() if isinstance(row, str) else row): n for n, row in enumerate(merges)}
        self.vocab = spec["model"]["vocab"]
        self.special = {row["content"]: row["id"] for row in spec["added_tokens"]}
        self.parts = re.compile("(" + "|".join(re.escape(x) for x in sorted(self.special,key=len,reverse=True)) + ")")

    @lru_cache(maxsize=131072)
    def piece(self, word):
        symbols = [self.alphabet[b] for b in word.encode()]
        while len(symbols) > 1:
            pairs = zip(symbols, symbols[1:])
            best = min(pairs, key=lambda pair: self.rank.get(pair, float("inf")))
            if best not in self.rank:
                break
            result, i = [], 0
            while i < len(symbols):
                if i+1 < len(symbols) and (symbols[i], symbols[i+1]) == best:
                    result.append(symbols[i] + symbols[i+1])
                    i += 2
                else:
                    result.append(symbols[i])
                    i += 1
            symbols = result
        return tuple(self.vocab[s] for s in symbols)

    def apply_chat_template(self, messages, *, tokenize=True, add_generation_prompt=True,
                            enable_thinking=False, return_dict=False):
        if (not tokenize or not add_generation_prompt or enable_thinking or return_dict
                or [m["role"] for m in messages] != ["system", "user"]):
            raise ValueError("expected an archived two-message non-thinking request")
        content = "".join("<|im_start|>" + m["role"] + "\n" + m["content"] + "<|im_end|>\n" for m in messages)
        content += "<|im_start|>assistant\n"
        ids = []
        for chunk in self.parts.split(ud.normalize("NFC", content)):
            if chunk in self.special:
                ids.append(self.special[chunk])
            else:
                for match in self.pattern.finditer(chunk):
                    ids.extend(self.piece(match.group()))
        return ids


def calibrate(tok, archive):
    if digest(archive) != ARCHIVE_SHA256:
        raise ValueError("unexpected archive identity")
    total = 0
    with tarfile.open(archive) as bundles:
        for item in bundles:
            if not item.name.endswith(".tgz"):
                continue
            with tarfile.open(fileobj=bundles.extractfile(item), mode="r|gz") as records:
                for entry in records:
                    if not re.fullmatch(r"[^/]+/q\d{3}\.json", entry.name):
                        continue
                    row = json.load(records.extractfile(entry))
                    if row["request"]["chat_template_kwargs"].get("enable_thinking") is not False:
                        raise ValueError("unexpected archival ChatML settings")
                    tokens = len(tok.apply_chat_template(row["request"]["messages"]))
                    if tokens != row["prompt_tokens"]:
                        raise ValueError(f"{entry.name}: {tokens} differs from billed {row['prompt_tokens']}")
                    total += 1
    if total != 1350:
        raise ValueError(f"missing calibration receipts: {total}")
    return total



def historical_module(name):
    ref = f"{OLD}:m3m4-sandbox/phase2_g/{name}.py"
    source = subprocess.check_output(["git", "show", ref], cwd=ROOT)
    full_name = "phase2_g._route2_reference_" + name
    module = types.ModuleType(full_name)
    module.__file__, module.__package__ = ref, "phase2_g"
    sys.modules[full_name] = module
    exec(compile(source, ref, "exec"), module.__dict__)
    return module


def archived_performance(folder, canonical):
    files = [folder / "unscheduled/candidate.json"] if not canonical else sorted(folder.glob("p*/candidate.json"))
    for path in files:
        c = read(path)
        if c.get("canonical") != canonical or not c.get("raw_ms"):
            continue
        if c["verification"]["status"] != "VALID" or c["verification"]["library_sha256"] != c["object"]:
            raise ValueError("candidate lacks matching VALID receipt")
        paired = {}
        for line in path.with_name("times.jsonl").read_bytes().splitlines():
            r = json.loads(line)
            if r["phase"] == "measured":
                if r["sha256"] != c["object" if r["arm"] == "candidate" else "baseline_sha256"]:
                    raise ValueError("timing object mismatch")
                paired.setdefault(r["block"], {})[r["arm"]] = r["ms"]
        blocks = [[paired[k]["baseline"], paired[k]["candidate"]] for k in sorted(paired)]
        if blocks != list(map(list, zip(c["baseline_raw_ms"], c["raw_ms"], strict=True))):
            raise ValueError("candidate receipt differs from raw blocks")
        noisy = abs(c["paired_speedup"] - 1) <= max(.01, 2 * c["scaled_MAD"])
        ref = folder.name + "/" + path.parent.name + "/"
        return dict(validation_status="VALID", validation_ref=ref+"candidate.json", paired_blocks=blocks,
                    measurement_status="UNCONFIRMED" if noisy else "CONFIRMED", noise_flagged=noisy,
                    measurement_ref=ref+"times.jsonl", latency_ms=c["latency_ms"], paired_speedup=c["paired_speedup"])
    raise ValueError(f"no paired receipt for {canonical}")


def state_chain(identity, steps, calls, depth):
    states = []
    for i in range(depth+1):
        logs = steps[:i]
        selected = calls[:(logs[-1]["native_call_indices"][-1]+1 if i else 1)]
        tree = logs[-1]["after"] if i else steps[0]["before"]
        receipt = dict(status="CERTIFIED", state=tree, steps=logs, calls=selected,
                       canonical=logs[-1]["canonical_prefix"] if i else "")
        states.append(State.issued(identity, i, tree, receipt, prefix=[s["action"] for s in logs],
                                   base_state_id=states[-1].state_id if states else None))
    return states


def request_at(controller, arm, folder, states, timings):
    """Rebuild a controlled selected-parent and incumbent context, with genuine native evidence."""
    root, selected = states[0], states[-1]
    scope = Scope(folder.name, int(folder.name.rsplit("-s", 1)[1].split("-")[0]),
                  folder.name.split("-MEDIUM")[0], "sealed-phase1", root.program)
    with tempfile.TemporaryDirectory() as temp:
        node = SearchNode("root", None, 0, scope.operator, [], [], {}, {}, {}, "archive-root")
        ctl = controller(arm, node, root, scope, Config(run_id=scope.run,seed=scope.seed), temp)
        node = ctl.tree.nodes["root"]
        def set_receipt(node, receipt):
            for key, value in receipt.items():
                if hasattr(node,key):
                    setattr(node,key,value)
        set_receipt(node, timings[0])
        if selected.version:
            node.status = "TERMINAL"
            child = deepcopy(node)
            child.node_id, child.parent_id, child.depth = f"a{selected.version:06d}", "root", selected.version
            child.status, child.active_schedule = "EXPANDABLE", list(selected.prefix)
            # Frozen VG binding.py returns this structure for the complete-schedule key.
            structure = []
            for step in selected.receipt["steps"]:
                receiver, operation = step["action"].split(".", 1)
                structure.append([receiver, operation.partition("(")[0],
                                  [(b["comp"], b["role"]) for b in step["bindings"]]])
            child.skeleton_key = fingerprint(structure)
            set_receipt(child, timings[-1])
            ctl.tree.nodes[child.node_id] = child
            ctl.states[child.node_id] = selected
            ctl.active = child.node_id
            if timings[-1]["measurement_status"] == "CONFIRMED" and timings[-1]["paired_speedup"] > 1:
                ctl.incumbent = child.node_id
            # Reproduce the issuance order along this controlled history, including
            # intermediate ancestors. The complete-schedule arm keeps its original history.
            if controller is GroundedController:
                ctl.history.extend(dict(child_state_id=s.state_id) for s in states[1:-1])
            ctl.history.append(dict(status=timings[-1]["measurement_status"],child_state_id=selected.state_id,
                            canonical_schedule="+".join(selected.prefix),
                            measurement_status=timings[-1]["measurement_status"], measurement=timings[-1],
                            parent_state_id=states[-2].state_id,
                            transition=dict(transition_status="CERTIFIED", rolled_back=False,
                                            new_state_id=selected.state_id)))
        request = ctl.request()
        if request["parent_id"] != ctl.active:
            raise ValueError("selector did not return the audited parent")
        return request


def message_digest(messages):
    return hashlib.sha256(json.dumps(messages, ensure_ascii=False, separators=(",",":")).encode()).hexdigest()


def measure(path, archive):
    from phase2_g.runner import CompleteController
    tok = OfflineQwen(path)
    calibration = calibrate(tok, archive)
    baseline_state = historical_module("state").State
    baseline_ctl = historical_module("controller").GroundedController
    bdouble = read_bdouble()
    rows, excerpt = [], None
    with extracted_runs(archive, wanted={r for r, _, _ in CASES}) as (runs, _):
        for run, pick, depth in CASES:
            folder = runs / run
            program_data = read(folder / "program.json")
            program = shared_program(program_data["nest"], program_data["ids"], program_data["renamed_loops"])
            contract = folder / "unscheduled/measurement-contract.json"
            identity = read(contract)["execution_contract_fingerprint"] if contract.exists() else digest(folder/"program.json")
            _, steps, calls = trace(folder/pick)
            states = state_chain(identity, steps, calls, depth)
            legacy = [baseline_state.from_dict(s.to_dict()) for s in states]
            timings = [archived_performance(folder, "")]
            if depth:
                timings.append(archived_performance(folder, steps[depth-1]["canonical_prefix"]))
            data = dict(run=run, pick=pick, depth=depth, program_sha256=hashlib.sha256(program.encode()).hexdigest(),
                        timings=[r["measurement_ref"] for r in timings], arms={})
            for arm in ("A+", "A+G", "D+G"):
                ctl = CompleteController if arm == "A+" else GroundedController
                request = request_at(ctl, arm, folder, states, timings)
                wrapper = WindowedPost(arm=arm, program=program, bdouble=bdouble, tokenizer=tok,
                                       base_url="http://offline.invalid", model="p0-qwen", seed=11)
                try:
                    prepared = wrapper.prepare(request)
                except WindowExceeded as overflow:
                    prepared = overflow.evidence
                messages = prepared["payload"]["messages"]
                new = prepared["input_tokens"]
                row = dict(input_tokens=new, reserve=512, total=new+512, fits=new+512<=8192,
                           messages_sha256=message_digest(messages))
                if arm != "A+":
                    old_request = request_at(baseline_ctl, arm, folder, legacy, timings)
                    old_messages = [
                        {"role":"system","content":bdouble},
                        {"role":"user","content":program+"\n\n"+json.dumps(
                            old_request, ensure_ascii=False, separators=(",",":"), allow_nan=False)}]
                    row.update(reference_input=len(tok.apply_chat_template(old_messages)),
                               reference_sha256=message_digest(old_messages))
                data["arms"][arm] = row
                if arm == "A+G" and depth == 3:
                    lines = messages[-1]["content"].splitlines()
                    start = next(i for i,line in enumerate(lines) if line.startswith('"state_id":')) - 1
                    excerpt = dict(source=run+"/"+pick, arm=arm, start_line=start+1,
                                   lines=lines[start:start+18], messages_sha256=message_digest(messages))
            rows.append(data)
    return dict(archive_sha256=ARCHIVE_SHA256, tokenizer_sha256=digest(path), archive_billing_exact=calibration,
                reference_revision=OLD, window=8192, reserve=512, cases=rows, model_visible_excerpt=excerpt)


def markdown(report):
    lines = ["# Route 2 完整请求 Token 核验", "",
             "每格为完整 ChatML 输入计数。箭头左侧为 c5e7d10 的实际控制器请求加完整 B″，右侧为当前入口。"
             "两版均含同一原生程序描述，包括 annotated nest、计算 ID 和重命名循环。模型窗口为 8,192，另预留 512 输出。",
             "", "| 归档状态 | A+ | A+G 旧 → 新 | D+G 旧 → 新 |",
             "|---|---:|---:|---:|"]
    for c in report["cases"]:
        cells = []
        for arm, row in c["arms"].items():
            val = f'{row["input_tokens"]:,}'
            cells.append(f'{row["reference_input"]:,} → {val}' if "reference_input" in row else val)
        lines.append("| " + f'{c["run"]}/{c["pick"]}，前 {c["depth"]} 步' + " | " + " | ".join(cells) + " |")
    worst = max(row["total"] for c in report["cases"] for row in c["arms"].values())
    lines += ["", f"五个状态、三组入口共 15 个完整请求。最大输入加预留输出为 {worst:,}，"
              f"距 {report['window']:,} 上限尚余 {report['window'] - worst:,}。"]
    e = report["model_visible_excerpt"]
    lines += ["", "旧版没有 Stage 1D 发送器。比较端重载旧版 State 与 GroundedController.request()，用完整 B″ "
              "和紧凑 JSON 封装。新版走 WindowedPost.prepare()，使用运行时的 make_messages() 生成实际待发送消息。"
              "A+ 使用当前 CompleteController.request()。各状态使用相同的真实所有权树、认证前缀与计时依据。",
              "", "夹具按指定父节点重建控制器选择。初态只有 unscheduled，非根状态展示最近一次已认证结果和同一 run、"
              "相同 canonical 的原始配对计时；比较的 incumbent 在该受控上下文中为最快的已确认节点。"
              "夹具未重演完整搜索历史。旧版既有数字未含程序描述，此表按完整消息重新计数。",
              "", f'逐条比对 Phase 1 的 {report["archive_billing_exact"]:,} 个实际 POST 的 prompt_tokens 均相同。'
              "重放使用本地 Qwen 的 NFC、Unicode 预切分、ByteLevel BPE 及非思考模式 ChatML。"
              "本轮产生的新 POST、编译和测速均为零。",
              "", "## 三次分块后的实际模型输入节选", "",
              f'{e["source"]} 的 A+G 用户消息，第 {e["start_line"]} 行起连续 18 行。', "",
              "\x60\x60\x60text", *e["lines"], "\x60\x60\x60", ""]
    lines.extend(["", "在沙盒根目录复算，令 TOKENIZER 指向本地 model_latency_1epoch/tokenizer.json。", "",
                  "`python -B scripts/verify_route2_tokens.py --tokenizer TOKENIZER`", ""])
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tokenizer", required=True, type=Path, help="local Qwen tokenizer.json")
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    result = measure(args.tokenizer, args.archive)
    target = ROOT / "reports/phase2-route2-tokens"
    target.with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf8", newline="\n")
    target.with_suffix(".md").write_text(markdown(result), encoding="utf8", newline="\n")
