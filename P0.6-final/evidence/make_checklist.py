"""Index existing P0.6-final evidence. Run with Python 3; no experiment is started."""
import json
import os
from pathlib import Path
from urllib.parse import quote

EVIDENCE = Path(__file__).resolve().parent
FINAL = EVIDENCE.parent
ROOT = FINAL.parent
DATA = Path("/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.6-final")
OUTPUT = EVIDENCE / "checklist.md"
GATE = FINAL / "evidence/gate.json"
PLAN = FINAL / "interface/preregistration.json"
REQUESTS = FINAL / "interface/requests.jsonl"
ARM_NAMES = {"A", "B", "C", "D", "R", "R'"}
SEEDS = {11, 23}
PRESENT = "结果已存在"
WAITING = "等待"
GATED = "按门控未运行"


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def usable(path):
    return path.is_file() and path.stat().st_size > 0


def files(*relative_paths):
    return [FINAL / path for path in relative_paths]


def matches(base, *patterns):
    return sorted({path for pattern in patterns for path in base.glob(pattern) if usable(path)})


def href(path):
    relative = Path(os.path.relpath(path, EVIDENCE)).as_posix()
    label = Path(os.path.relpath(path, FINAL)).as_posix()
    if path.is_dir():
        label += "/"
    return f"[`{label}`]({quote(relative, safe='/')})"


def render(check, required, supporting=(), *, complete=True, gated=False, note=""):
    present = complete and all(usable(path) for path in required)
    status = GATED if gated else PRESENT if present else WAITING
    links = " · ".join(href(p) for p in dict.fromkeys([*required, *supporting])
                       if usable(p) or p.is_dir())
    missing = "" if gated else "、".join(f"`{Path(os.path.relpath(p, FINAL)).as_posix()}`"
                       for p in required if not usable(p))
    detail = "。".join(part for part in [links, f"等待 {missing}" if missing else "", note] if part)
    return f"| {check} | {status} | {detail or '尚无结果文件'} |"


def interface_coverage():
    plan = read_json(PLAN) or {}
    order = plan.get("order", [])
    cases = {item["context_id"] for item in plan.get("rows", [])}
    expected_cells = {(case, arm, seed) for case in cases for arm in ARM_NAMES for seed in SEEDS}
    cells = {(row["context_id"], row["arm"], row["seed"]) for row in order}
    plan_complete = len(cases) == 24 and len(order) == 288 and cells == expected_cells
    http = FINAL / "interface/http"
    first_count = sum(usable(http / (row["logical_id"] + ".attempt1.json")) for row in order)
    try:
        with REQUESTS.open(encoding="utf-8") as handle:
            judged = [json.loads(line) for line in handle if line.strip()]
    except (FileNotFoundError, UnicodeDecodeError, json.JSONDecodeError):
        judged = []
    receipts = {item["logical_id"] for item in judged
                if item.get("http_paths") and all(usable(FINAL / "interface" / p)
                                                 for p in item["http_paths"])}
    judged_complete = plan_complete and len(judged) == 288 and receipts == {row["logical_id"] for row in order}
    return plan_complete, first_count, judged_complete


def replay_outputs():
    evidence = []
    complete = False
    progress = []
    for summary in matches(FINAL, "replay/attempt-*/summary.json"):
        audit = summary.with_name("audit.json")
        ledger = summary.with_name("ledger.csv")
        evidence.extend([summary, audit, ledger])
        result = read_json(summary) or {}
        audited = read_json(audit) or {}
        if result.get("total") == 41 and audited.get("records_checked") == 41 and usable(ledger):
            complete = True
        progress.append(f"{summary.parent.name} 已记 {result.get('total', '未知')}/41，已审计 {audited.get('records_checked', '未出')}")
    return evidence, complete, "；".join(progress) or "等待 replay/attempt-*/summary.json 与 audit.json"


def formal_outputs(kernel):
    run = FINAL / "formal" / f"P06F-{kernel}-LARGE-s11"
    summary, checkpoint = run / "summary.json", run / "checkpoint.json"
    http, confirmation = run / "http.jsonl", run / "confirmation/result.json"
    raw = matches(run, "q*.json.zst")
    candidates = matches(run, "p*/candidate.json")
    confirmed = read_json(confirmation) or {}
    recorded_execution = any(
        {"object", "verification", "latency_ms"} <= (read_json(path) or {}).keys()
        for path in candidates
    )
    result = read_json(summary) or {}
    completed = (read_json(checkpoint) or {}).get("completed") is True
    required = [summary, http, confirmation]
    complete = completed and bool(raw) and all(usable(path) for path in required)
    started = bool(raw) or any(usable(path) for path in [checkpoint, *required])
    support = [run, checkpoint, *raw[:1], *candidates[:1]]
    detail = (f"摘要记录 T={result.get('T')}、E={result.get('E')}" if result
              else "等待完成摘要、HTTP 日志与终验")
    evidence = recorded_execution and {"selected_sha", "selected_verify", "latency_ms"} <= confirmed.keys()
    return required, support, complete, started, evidence, detail


def build():
    plan_complete, first_count, judged = interface_coverage()
    replay_links, replay_complete, replay_note = replay_outputs()
    gate = read_json(GATE) or {}
    closed = "winner" in gate and gate["winner"] is None
    runs = [formal_outputs(kernel) for kernel in ("gemm", "cholesky")]
    native_results = matches(FINAL, "vg/*.log", "vg/*report*.json", "vg/*report*.md",
                             "vg/*evidence*.json", "vg/*evidence*.md",
                             "evidence/*vg*.log", "evidence/*native*test*.log",
                             "evidence/*native*report*.json", "evidence/*binding*test*.log")
    native_text = {path: path.read_text(encoding="utf-8", errors="replace").lower()
                   for path in native_results}
    snapshots = [path for path, content in native_text.items()
                 if any(key in content for key in ("snapshot", "ownership", "coordinate", "快照"))]
    operations = ("parallelize", "reverse", "interchange", "skew", "fuse", "tile2d", "tile3d", "unroll")
    operation_reports = [path for path, content in native_text.items()
                         if all(op in content for op in operations)
                         or any(key in content for key in ("eight_operations", "eight_actions", "八类操作"))]
    native_sources = matches(FINAL, "vg/test*.py")
    native_probes = matches(DATA, "vg/probe-*.json")
    semantics = files("evidence/semantics-tests.log", "vg/test_semantics.py")
    role_outputs = files("evidence/role-stop-duplicates.csv", "evidence/role-stop-examples.csv")
    freeze = files("evidence/freeze-audit.json")
    output = [
        "# P0.6-final 18 项验收证据索引",
        "",
        "状态反映当前证据文件及记录覆盖情况，验收结论以原始证据和主报告为准。"
        "「等待」含仅有输入、历史基线或部分结果；「按门控未运行」引用决策文件。",
        "",
        "链接以本索引所在目录为基准，显示路径以 P0.6-final 为基准。",
        "",
    ]

    def section(name, rows):
        output.extend([f"## {name}", "", "| 验收项 | 证据状态 | 文件与记录 |",
                       "| --- | --- | --- |", *rows, ""])

    section("底层（4 项）", [
        render("01 Snapshot 身份与绑定", snapshots,
               native_sources + native_probes + files("vg/ownership.py"),
               complete=bool(snapshots), note="核对快照/坐标身份与原生绑定断言及其结果"),
        render("02 八类操作与组合", operation_reports,
               native_sources + native_probes + files("vg/vg_fixture_generator.cpp"),
               complete=bool(operation_reports), note="核对八类操作、混合序列与负例的原生断言及其结果"),
        render("03 截断重试同 seed", semantics[:1], semantics[1:] + files("vg/semantics.py"),
               note="test_logical_retry 覆盖 opt/init 各自两档预算、同 seed 和 HTTP ID"),
        render("04 四类决策", semantics[:1], semantics[1:],
               note="test_actions_and_decisions 覆盖 NEW_SKELETON、STRUCTURAL_MUTATE、TUNE_PARAMETERS、STOP"),
    ])
    section("接口（5 项）", [
        render("05 六臂原始 HTTP 请求与响应", [REQUESTS],
               [PLAN, FINAL / "interface/http", *files("interface/probe-status.json")],
               complete=judged and first_count == 288,
               note=f"首次尝试回执 {first_count}/288；逐请求台账引用每次尝试"),
        render("06 24 × 2 配对与 role", [PLAN, REQUESTS, *files("interface/stage-counts.json"), *role_outputs],
               files("interface/contexts", "interface/unit-tests.log"), complete=plan_complete and judged,
               note="每臂 24 个历史语境 × seeds 11、23；查 role/L、混合与首个未解析引用"),
        render("07 原始分母、McNemar、Bootstrap",
               files("evidence/funnel.csv", "evidence/paired-contrasts.csv", "evidence/context-counts.csv"),
               files("evidence/gate-policy.json", "evidence/gate.json") + [REQUESTS]),
        render("08 历史 41 条接口回归", [], files("replay/inventory.json", "evidence/preflight.json") + replay_links,
               complete=replay_complete, note=replay_note),
        render("09 STOP 与重复", [REQUESTS, *role_outputs],
               files("interface/judgments", "interface/stage-counts.json"), complete=judged,
               note="使用逐条见证、文本/规范 AST 去重字段核对"),
    ])
    formal_rows = []
    for item, kernel, (required, support, complete, started, _, note) in zip(
        ["11", "12"], ["gemm", "cholesky"], runs
    ):
        formal_rows.append(render(f"{item} {kernel}-LARGE 正式轨迹", required,
                                  [GATE, *support], complete=complete, gated=closed and not started,
                                  note="决策文件 winner=null" if closed and not started else note))
    section("真实链路（4 项）", [
        render("10 历史 41 条独立编译验对重放", [],
               files("replay/inventory.json", "replay/fixture.log") + replay_links,
               complete=replay_complete, note=replay_note),
        *formal_rows,
        render("13 真实模型 → 编译 → 验对 → 测速",
               [path for run in runs for path in run[0]],
               [GATE, *files("evidence/formal-watchdog.jsonl"), *(path for run in runs for path in run[1])],
               complete=all(run[2] for run in runs),
               gated=closed and not any(run[3] for run in runs),
               note=("两条轨迹均有候选编验测速记录，检查通过情况见各回执"
                     if all(run[4] for run in runs) else "候选编验测速覆盖情况见各轨迹回执")),
    ])
    qa_path = ROOT / "P0.5/verify/qa.json"
    qa = read_json(qa_path) or {}
    section("环境（5 项）", [
        render("14 target / execution 两份 profile",
               [ROOT / "target_profile.yaml", ROOT / "P0.5/execution_profile.yaml"],
               [ROOT / "execution_profile.yaml", *freeze],
               note="执行口径沿用 P0.5"),
        render("15 编译器、模型与 prompt 哈希",
               files("evidence/frozen-stack.sha256", "evidence/arm-inputs.sha256", "interface/SHA256SUMS.inputs")
               + freeze, files("evidence/reference-before.sha256", "evidence/P05-before.sha256")),
        render("16 24 个正例 + 15 个负例", [qa_path],
               [ROOT / "P0.5/verify/oracle-summary.csv", ROOT / "P0.5/verify/negative-controls.csv", *freeze],
               note=f"P0.5 QA 原始记录 valid={qa.get('valid', '未知')}、negative_rejected={qa.get('negative_rejected', '未知')}"),
        render("17 三档资源计划", files("resource_plan.md", "resources/stage-estimates.csv"),
               [ROOT / "P0.5/resources/measured-inputs.csv", *files("resources/calibration.json")]),
        render("18 M4 StaticOnly 与 perf 不可用",
               [ROOT / path for path in ("P0.5/config/review.yaml", "perf_capability_report.md",
                                        "analyses/P0/perf-raw.txt")],
               [ROOT / "target_profile.yaml", *freeze],
               note="分别复核冻结配置、能力结论和原始权限拒绝记录"),
    ])
    return "\n".join(output)


if __name__ == "__main__":
    temporary = OUTPUT.with_suffix(".md.tmp")
    temporary.write_text(build(), encoding="utf-8")
    temporary.replace(OUTPUT)
