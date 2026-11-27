"""Build the Chinese P0.6 review from existing evidence using only Python's standard library."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import runpy
from urllib.parse import quote

EVIDENCE = Path(__file__).resolve().parent
BASE = EVIDENCE.parent
REPORT = BASE / "GateA-P0.6_复验简报.md"
ARMS = ("A", "B", "C", "D", "R", "R'")
CHECK_LABELS = {
    "delta_at_least_10pp": "决策合规有效率较 A 的提升不足 10 个百分点",
    "paired_CI_positive": "决策合规有效率差的 95% CI 下界未高于 0",
    "novel_native_delta_at_least_10pp": "新颖原生合法率较 A 的提升不足 10 个百分点",
    "novel_native_CI_positive": "新颖原生合法率差的 95% CI 下界未高于 0",
    "cross_seed_unique_improves_10pp": "跨 seed 去重的新颖原生合法率较 A 的提升不足 10 个百分点",
    "cross_seed_unique_CI_positive": "跨 seed 去重的新颖原生合法率差的 95% CI 下界未高于 0",
    "parser_and_rebuild_all_41": "严格接口回归、同规范式原生合法或独立编译验对未全部达到 41/41",
    "retention_reaches_R": "有效保留分子为零或低于同配对 R",
    "no_proven_abnormal_stop": "存在有原生合法后续见证的异常 STOP",
}


def data(path):
    try:
        return json.loads((BASE / path).read_text(encoding="utf-8"))
    except (FileNotFoundError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def csv_rows(path):
    try:
        with (BASE / path).open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    except (FileNotFoundError, UnicodeDecodeError, csv.Error):
        return []


def cell(value):
    if value is None or value == "":
        return "—"
    return str(value).replace("|", "&#124;").replace("\n", " ")


def links(*paths):
    result = []
    for path in paths:
        if not path:
            continue
        path = BASE / path
        if path.exists():
            rel = Path(os.path.relpath(path, BASE)).as_posix()
            result.append(f"[`{cell(rel)}`]({quote(rel, safe='/')})")
    return " · ".join(dict.fromkeys(result))


def evidence(lines, *paths):
    available = links(*paths)
    if available:
        lines.extend([available, ""])


def table(lines, headings, records):
    lines.append("| " + " | ".join(headings) + " |")
    lines.append("| " + " | ".join("---" for _ in headings) + " |")
    for record in records:
        lines.append("| " + " | ".join(cell(value) for value in record) + " |")
    lines.append("")


def flag(value):
    return "通过" if value is True else "失败" if value is False else "缺证"


def number(value, decimals=2, signed=False):
    try:
        return format(float(value), f"{'+' if signed else ''}.{decimals}f")
    except (TypeError, ValueError):
        return "—"


def fraction(row, numerator, denominator):
    n, d = row.get(numerator), row.get(denominator)
    if n in (None, "") or d in (None, ""):
        return "—"
    try:
        return f"{n}/{d} ({int(n) / int(d):.1%})" if int(d) else f"{n}/{d}"
    except (ValueError, TypeError):
        return "—"


def interval(row, lower, upper):
    if row.get(lower) in (None, "") or row.get(upper) in (None, ""):
        return "—"
    return f"[{number(row[lower], signed=True)}, {number(row[upper], signed=True)}]"


def point_interval(row, point, lower, upper):
    return f"{number(row.get(point), signed=True)} {interval(row, lower, upper)}"


def gate_decision(lines, gate, preflight, sessions):
    if gate is None:
        session = sessions[-1][1] if sessions else {}
        if session.get("error"):
            lines.extend([f"会话记录在 `{cell(session.get('phase'))}` 阶段中止，"
                          f"原因为 `{cell(session['error'])}`。缺少六臂门控结果。", ""])
        elif preflight.get("replay_complete") is False:
            lines.extend(["预检记录未达到回放放行条件。六臂门控结果尚未生成。", ""])
        else:
            lines.extend(["六臂门控结果尚未生成，以下列出现有证据。", ""])
        evidence(lines, "evidence/preflight.json", *(path for path, _ in sessions))
        return None
    policy_path = BASE / "evidence/gate-policy.json"
    matches = policy_path.exists() and hashlib.sha256(policy_path.read_bytes()).hexdigest() == gate.get("policy_sha256")
    arms = gate.get("arms", {})
    winner = gate.get("winner")
    consistent = ("winner" in gate and gate.get("logical_requests") == 288 and
                  all(isinstance(arms.get(a, {}).get("pass_all"), bool) for a in ("B", "C", "D")) and
                  ((winner is None and all(arms[a]["pass_all"] is False for a in ("B", "C", "D"))) or
                   (winner in arms and arms[winner].get("pass_all") is True)))
    if not matches or not consistent:
        lines.extend(["门控文件的冻结策略指纹或决策字段需要复核。", ""])
        evidence(lines, "evidence/gate.json", "evidence/gate-policy.json")
        return None
    if winner is None:
        lines.extend(["**六臂门控未放行。B、C、D 均未满足全部门槛。**", ""])
    else:
        lines.extend([f"**{cell(winner)} 为门控记录中的胜出臂。**", ""])
    for arm in ("B", "C", "D"):
        row = arms[arm]
        failed = [CHECK_LABELS.get(k, f"`{cell(k)}`") for k, value in row.get("checks", {}).items()
                  if value is False]
        if failed:
            lines.append(f"- **{arm}** {'；'.join(failed)}。")
        elif row.get("pass_all") is True:
            lines.append(f"- **{arm}** 门控记录为通过，合规有效提案 {cell(row.get('effective'))} 条，"
                         f"配对 95% CI 下界 {number(row.get('lower_ci'), signed=True)} 个百分点。")
        else:
            lines.append(f"- **{arm}** 门控记录为未通过，具体字段见原始决策。")
    lines.append("")
    evidence(lines, "evidence/gate.json", "evidence/gate-policy.json", "evidence/preflight.json")
    return "closed" if winner is None else "open"


def native_and_replay(lines, native, preflight):
    lines.extend(["## 底层复核与历史 41 条回放", ""])
    if native:
        counts = Counter(item.get("outcome") for item in native.get("cases", []))
        lines.extend([f"原生测试报告记录 {len(native.get('cases', []))} 例，"
                      f"篡改负测 {len(native.get('tamper_tests', []))} 例，"
                      f"可执行检查 {cell(native.get('executable_checks'))} 例。报告状态为"
                      f"「{flag(native.get('passed'))}」。原生案例结果包括接受 {counts['accepted']}、"
                      f"要求重绑 {counts['rebind_required']}、原生非法 {counts['illegal']}。", ""])
    evidence(lines, "vg/native-test-summary.json", "vg/tamper-tests.json", "vg/native-tests.log",
             "vg/坐标核对说明.md", "evidence/semantics-tests.log", "interface/unit-tests.log")
    records, source_files = [], []
    audited = []
    for path in sorted(BASE.glob("replay/attempt-*/summary.json")):
        rel = path.relative_to(BASE).as_posix()
        summary = data(rel) or {}
        audit_path = path.with_name("audit.json").relative_to(BASE).as_posix()
        audit = data(audit_path) or {}
        outcomes = "、".join(f"`{cell(k)}` {v}" for k, v in summary.get("outcomes", {}).items())
        records.append([path.parent.name, summary.get("total"), summary.get("parsed"), summary.get("bound"),
                        summary.get("canonical_equal"), summary.get("native_legal"), summary.get("compiled"),
                        summary.get("valid"), audit.get("records_checked"), outcomes])
        source_files.extend([rel, audit_path, path.with_name("ledger.csv").relative_to(BASE)])
        if summary.get("total") == audit.get("records_checked") == 41:
            audited.append(summary)
    if records:
        table(lines, ["批次", "已入账", "解析", "绑定", "规范式一致", "原生合法", "编成", "验对有效",
                      "独立审计条数", "实际结果"], records)
    else:
        lines.extend(["历史回放结果尚未生成。", ""])
    if preflight:
        lines.extend([f"预检记录列明严格接口回归 {cell(preflight.get('parser_valid'))}/41，"
                      f"同规范式且原生合法 {cell(preflight.get('same_canonical_native'))}/41，"
                      f"独立重编译并验对 {cell(preflight.get('verified_rebuilds'))}/41。", ""])
    evidence(lines, "replay/inventory.json", *source_files, "evidence/preflight.json")
    return bool(audited)


def interface(lines):
    lines.extend(["## 六臂接口与配对统计", ""])
    plan = data("interface/preregistration.json") or {}
    rows, order = plan.get("rows", []), plan.get("order", [])
    if rows and order:
        seeds = sorted({item["seed"] for item in order})
        groups = Counter(item.get("group") for item in rows)
        names = {"initial": "初始", "after_legal": "先前合法", "after_failure": "先前失败", "multistep_changed": "多步且树变化"}
        group_text = "、".join(f"{names.get(k, k)} {n}" for k, n in groups.items())
        lines.extend([f"冻结计划含 {len(rows)} 个历史语境，分层为 {group_text}。"
                      f"每臂使用 seed {'、'.join(map(str, seeds))}，共有 {len(order)} 个预定逻辑请求。", ""])
    funnel = {r["arm"]: r for r in csv_rows("evidence/funnel.csv") if r.get("arm")}
    if funnel:
        pairs = (("complete_n", "logical_n"), ("parsed_n", "complete_den"), ("bound_n", "parsed_den"),
                 ("legal_n", "bound_den"), ("novel_native_n", "logical_den"), ("effective_n", "effective_den"),
                 ("retention_n", "retention_den"), ("historical_exact_n", "retention_den"))
        table(lines, ["臂", "完成/逻辑", "解析/完成", "绑定/解析", "原生合法/绑定", "新颖原生合法/逻辑",
                      "决策合规且有效/逻辑", "有效保留/成功历史子集", "原样复现/成功历史子集"],
              [[a, *(fraction(funnel.get(a, {}), n, d) for n, d in pairs)] for a in ARMS])
        lines.extend(["保留率的分母是同臂对原 P0 候选成功语境发出的逻辑请求数。"
                      "原样复现使用同一历史子集。", ""])
    else:
        lines.extend(["最终漏斗尚未生成。", ""])
    evidence(lines, "interface/preregistration.json", "interface/prompts", "interface/http",
             "interface/requests.jsonl", "interface/stage-counts.json", "evidence/funnel.csv")
    scores = {r["arm"]: r for r in csv_rows("evidence/paired-contrasts.csv")
              if r.get("reference") == "A" and r.get("arm") in ("B", "C", "D")}
    if scores:
        contrasts = []
        for arm in ("B", "C", "D"):
            row = scores.get(arm, {})
            p = lambda k: number(row.get(k), decimals=4)
            discordant = f"{cell(row.get('legal_discordant10_context'))}/{cell(row.get('legal_discordant01_context'))}"
            contrasts.append([arm,
                              point_interval(row, "effective_delta_pp", "ci95_lo_pp", "ci95_hi_pp"),
                              point_interval(row, "novel_legal_delta_pp", "novel_legal_ci95_lo_pp", "novel_legal_ci95_hi_pp"),
                              discordant, p("mcnemar_context_p"), p("mcnemar_p_seed11"), p("mcnemar_p_seed23")])
        table(lines, ["相对 A", "有效率差与 95% CI（百分点）", "新颖原生合法率差与 95% CI（百分点）",
                      "原生合法不一致配对 10/01", "McNemar p（语境）", "p（seed 11）", "p（seed 23）"], contrasts)
        policy = data("evidence/gate-policy.json") or {}
        lines.extend([f"配对 Bootstrap 按 workload 分层，以语境为重采样单位，"
                      f"同一语境的两个 seed 一起进入样本。策略记录 {cell(policy.get('cluster_bootstrap_n'))} 次重采样。"
                      "语境层 McNemar 用两个 seed 中至少一次原生合法定义配对结果，另列两个 seed 的精确双侧检验。"
                      "各对比为小样本探索性结果。", ""])
    cross_seed = any("unique_den" in r for r in funnel.values())
    if cross_seed:
        sensitivity = []
        for arm in ARMS:
            row = funnel.get(arm, {})
            contrast = scores.get(arm, {})
            unique_interval = (point_interval(contrast, "novel_legal_unique_delta_pp",
                                              "novel_legal_unique_ci95_lo_pp", "novel_legal_unique_ci95_hi_pp")
                               if contrast else None)
            sensitivity.append([arm, fraction(row, "novel_unique_n", "unique_den"),
                                fraction(row, "effective_unique_n", "unique_den"), unique_interval])
        table(lines, ["臂", "去重新颖原生合法/逻辑", "去重决策合规有效/逻辑",
                      "去重新颖原生合法率较 A 差与 95% CI（百分点）"], sensitivity)
        lines.extend(["同臂同语境内，两个 seed 产生的相同规范式计一次，分母保留全部逻辑请求。", ""])
    evidence(lines, "evidence/paired-contrasts.csv", "evidence/context-counts.csv", "evidence/gate-policy.json")
    role = {r["arm"]: r for r in csv_rows("evidence/role-stop-duplicates.csv") if r.get("arm")}
    if role:
        keys = ("L_only", "L_only_bound", "role_only", "mixed", "actual_role_mentions", "role_unresolved",
                "resolved_L_same_reply_bad_role", "same_context_seed_other_arm_L_only_valid_bad_role")
        table(lines, ["臂", "仅 L", "仅 L 且已绑定", "仅 role", "混合", "原文含 role", "首个未解引用为 role",
                      "同回复 L 已解", "配对他臂仅 L 合法"],
              [[a, *(role.get(a, {}).get(k) for k in keys)] for a in ARMS])
        keys = ("duplicate_text", "duplicate_ast", "either_duplicate", "confirmed_abnormal", "stop_unjudged")
        table(lines, ["臂", "文本重复", "AST 重复", "任一重复", "有见证异常 STOP", "STOP 未判定"],
              [[a, *(role.get(a, {}).get(k) for k in keys)] for a in ARMS])
        lines.extend(["异常 STOP 由同源、相对于当时历史未见过的原生合法后续见证支持。"
                      "逐条复核可从示例链接查看配对和见证路径。", ""])
    evidence(lines, "evidence/role-stop-duplicates.csv", "evidence/role-stop-examples.csv", "interface/judgments")


def runtime(lines, sessions, gate_state):
    lines.extend(["## 真实端点与正式闭环", ""])
    probe = data("interface/probe-status.json") or {}
    if probe:
        lines.extend([f"端点 `{cell(probe.get('endpoint'))}`，模型 `{cell(probe.get('model'))}`，"
                      f"传输探针状态为「{flag(probe.get('passed'))}」。", ""])
        if probe.get("checks"):
            table(lines, ["检查", "探针记录"], [(k, flag(v)) for k, v in probe["checks"].items()])
        receipts = probe.get("receipts")
        evidence(lines, "interface/probe-status.json", f"interface/{receipts}" if receipts else None,
                 probe.get("origin_log"))
    transport = data("evidence/transport-audit.json") or {}
    if transport.get("per_arm"):
        fields = ("logical", "http", "http_length", "logical_final_length", "input_tokens",
                  "output_tokens", "old_hardware_replies")
        groups = transport["per_arm"]
        rows = [[arm, *(groups.get(arm, {}).get(key, 0) for key in fields)]
                for arm in ARMS if arm in groups]
        if "total" in transport:
            rows.append(["合计", *(transport["total"].get(key, 0) for key in fields)])
        table(lines, ["臂", "逻辑请求", "HTTP 尝试", "HTTP 截断", "最终仍截断", "输入 token",
                      "输出 token", "回复含旧硬件引用"], rows)
        if "distinct_service_ids" in transport:
            lines.extend([f"传输审计记录 {transport['distinct_service_ids']} 个不同的服务请求 ID。", ""])
        total = transport.get("total", {})
        if total.get("http"):
            current = total.get("old_hardware_replies", 0)
            lines.extend([f"本次 P0.6-final 审计在 {total['http']} 次实际 HTTP 回复中匹配到 "
                          f"{current} 次旧硬件文本（{current}/{total['http']}）。"
                          f"所发系统消息命中 {total.get('old_hardware_in_system', 0)} 次，"
                          f"用户消息命中 {total.get('old_hardware_in_user', 0)} 次。", ""])
        evidence(lines, "evidence/transport-audit.json", "interface/http")
    history = csv_rows("../P0.5/evidence/request-metrics.csv")
    if history and all(r.get("old_hw_claim") in ("True", "False") for r in history):
        matches = sum(r["old_hw_claim"] == "True" for r in history)
        lines.extend([f"P0.5 原始闭环的历史台账记录旧硬件说法 {matches}/{len(history)}。"
                      "P0.6-final 本次观测使用自己的实际 HTTP 回复分母。", ""])
        evidence(lines, "../P0.5/evidence/request-metrics.csv", "../P0.5/GateA-P0.5_复验简报.md")
    if sessions:
        outcomes = {"STOP_AT_OFFLINE_GATE": "门控未放行后结束会话",
                    "FORMAL_COMPLETED": "两条正式驱动完成", "FORMAL_ERROR": "正式驱动报错"}
        table(lines, ["会话", "阶段", "记录结果", "服务退出码", "结束后端口仍开放"], [
            (links(path), s.get("phase"), outcomes.get(s.get("outcome"), s.get("outcome")) or s.get("error"),
             s.get("service_rc"), {True: "是", False: "否"}.get(s.get("port_open_after")))
            for path, s in sessions
        ])
    if not probe and not sessions:
        lines.extend(["尚无可复核的端点探针或会话文件。", ""])
    records, statuses = [], []
    for kernel in ("gemm", "cholesky"):
        run = f"formal/P06F-{kernel}-LARGE-s11"
        summary, checkpoint = data(run + "/summary.json") or {}, data(run + "/checkpoint.json") or {}
        interruption = data(run + "/interruption.json")
        jobs = [j for _, s in sessions for j in s.get("runs", []) if j.get("kernel") == kernel]
        rc = jobs[-1].get("rc") if jobs else None
        formal_paths = list((BASE / run).glob("q*.json.zst"))
        started = bool(jobs or checkpoint or formal_paths or summary or interruption)
        if rc not in (None, 0) or (interruption and checkpoint.get("completed") is not True):
            status = "运行失败"
        elif summary and checkpoint.get("completed") is True:
            status = "已完成"
        elif gate_state == "closed" and not started:
            status = "按门控未运行"
        elif started:
            status = "已启动，等待完成记录"
        else:
            status = "启动证据待查"
        statuses.append(status)
        finish = summary.get("confirmation", {})
        records.append([kernel + "-LARGE", status, rc, summary.get("stop"), summary.get("T"), summary.get("P"),
                        summary.get("Q"), summary.get("B"), summary.get("V"), summary.get("E"),
                        finish.get("median_selected_ms"), finish.get("paired_speedup"),
                        links(run + "/summary.json", run + "/http.jsonl", run + "/confirmation/result.json",
                              run + "/interruption.json", *formal_paths[:1])])
    table(lines, ["实例", "状态", "驱动退出码", "停止原因", "T", "P", "Q", "B", "V", "E",
                  "终验中位毫秒", "终验配对加速比", "记录"], records)
    if not all(s == "已完成" for s in statuses):
        lines.extend(["闭环计数和测速单元格仅填入轨迹摘要中已记录的值。", ""])
    evidence(lines, "evidence/formal-watchdog.jsonl", "evidence/watchdog-jobs.json", "evidence/gate.json")
    return statuses


def environment(lines):
    lines.extend(["## 冻结环境与三档资源", ""])
    freeze = data("evidence/freeze-audit.json") or {}
    if freeze:
        lines.extend([f"冻结复核状态为「{flag(freeze.get('pass'))}」。reference 版本为 "
                      f"`{cell(freeze.get('reference'))}`，模型修订为 `{cell(freeze.get('model_revision'))}`。", ""])
        groups = freeze.get("sha_evidence", {})
        if groups:
            table(lines, ["指纹组", "已核条目", "变化条目"], [
                (key, valued.get("checked"), len(valued["changed"]) if "changed" in valued else None)
                for key, valued in groups.items()
            ])
        if freeze.get("hardware"):
            lines.extend([f"CPU 为 {cell(freeze.get('hardware'))}，"
                          f"核绑定 `{cell(freeze.get('cpu_affinity'))}`，"
                          f"线程数 {cell(freeze.get('threads'))}，SIMD {cell(freeze.get('simd_B'))} 字节。"
                          f"M4 模式为 `{cell(freeze.get('M4'))}`，"
                          f"perf 计数器{ {True: '可用', False: '不可用'}.get(freeze.get('perf'), '状态待查') }。", ""])
    qa = data("../P0.5/verify/qa.json") or {}
    if qa:
        lines.extend([f"冻结 QA 记录 {cell(qa.get('valid'))} 项正例通过、"
                      f"{cell(qa.get('negative_rejected'))} 项负例被拒。", ""])
    evidence(lines, "evidence/freeze-audit.json", "evidence/frozen-stack.sha256", "evidence/arm-inputs.sha256",
             "../target_profile.yaml", "../P0.5/execution_profile.yaml", "../P0.5/verify/qa.json",
             "../P0.5/config/review.yaml", "../perf_capability_report.md")
    calibration = data("resources/calibration.json") or {}
    if calibration:
        lines.extend([f"资源校准记录 {cell(calibration.get('logical'))} 个逻辑请求和 "
                      f"{cell(calibration.get('http'))} 次 HTTP 尝试，"
                      f"服务窗口 {number(calibration.get('elapsed_s'), 1)} 秒，"
                      f"逻辑吞吐 {number(calibration.get('logical_ps'), 3)} 请求/秒。", ""])
        if calibration.get("e_over_t") is not None:
            lines.extend([f"正式轨迹校准 E/T 为 {number(100 * calibration['e_over_t'], 1)}%。", ""])
        elif calibration.get("proxy") is not None:
            lines.extend([f"离线代理为 {number(100 * calibration['proxy'], 1)}%。表中实测 E/T 缺值。", ""])
    by_scenario = {(r.get("stage"), r.get("scenario"), r.get("side")): r
                   for r in csv_rows("resources/stage-estimates.csv")}
    if by_scenario:
        def range_for(stage, scenario, field):
            low, high = [by_scenario.get((stage, scenario, side), {}).get(field) for side in ("lo", "hi")]
            return f"{number(low)}–{number(high)}" if low is not None and high is not None else "—"
        stages = ["P1 Batch 1", "P1 full", "P2-M2 3000 A", "P3 T30",
                  "P3 total k=2", "P3 total k=3", "P3 total k=4"]
        table(lines, ["阶段", "压力（小时）", "现实（小时）", "乐观（小时）", "数据盘现实（GiB）",
                      "系统盘现实（GiB）"], [
            [stage, *(range_for(stage, key, "elapsed_h") for key in ("pressure", "realistic", "optimistic")),
             range_for(stage, "realistic", "data_peak_gib"), range_for(stage, "realistic", "root_peak_gib")]
            for stage in stages if any(item[0] == stage for item in by_scenario)
        ])
    else:
        lines.extend(["最终阶段资源估计尚未生成。", ""])
    evidence(lines, "resource_plan.md", "resources/stage-estimates.csv", "resources/calibration.json",
             "../P0.5/resources/measured-inputs.csv")


def checklist(lines, native, preflight, audited, formal_status):
    lines.extend(["## 18 项验收表", ""])
    index = runpy.run_path(str(EVIDENCE / "make_checklist.py"))
    raw = index["build"]()
    overrides = dict(zip((11, 12), formal_status))
    if all(status == "按门控未运行" for status in formal_status):
        overrides[13] = "按门控未运行"
    elif any(status == "运行失败" for status in formal_status):
        overrides[13] = "正式轨迹有运行失败"
    if len(native.get("tamper_tests", [])) == 7 and isinstance(native.get("passed"), bool):
        overrides[1] = flag(native["passed"])
    if len(native.get("cases", [])) == 21 and isinstance(native.get("passed"), bool):
        overrides[2] = flag(native["passed"])
    if audited:
        strict, canonical = preflight.get("parser_valid"), preflight.get("same_canonical_native")
        if isinstance(strict, int) and isinstance(canonical, int):
            overrides[8] = ("通过（41/41）" if strict == canonical == 41
                            else f"未达门槛（严格 {strict}/41，同规范式 {canonical}/41）")
        rebuilt = preflight.get("verified_rebuilds")
        if isinstance(rebuilt, int):
            overrides[10] = "通过（41/41）" if rebuilt == 41 else f"未达门槛（{rebuilt}/41）"
    records = []
    for line in raw.splitlines():
        if re.match(r"^\| \d{2} ", line):
            check, status, detail = [part.strip() for part in line.strip("|").split("|", 2)]
            item = int(check[:2])
            detail = re.sub(r"\]\(([^()]*)\)",
                            lambda m: "](" + posixpath.normpath("evidence/" + m[1]) + ")", detail)
            if item in (1, 2):
                verified = links("vg/native-test-summary.json", "vg/tamper-tests.json", "vg/坐标核对说明.md")
                if verified:
                    detail = verified
            if overrides.get(item) == "按门控未运行":
                detail = links("evidence/gate.json")
            if item == 5:
                transport_link = links("evidence/transport-audit.json")
                if transport_link:
                    detail += "。" + transport_link
            records.append([check, overrides.get(item, status), detail])
    table(lines, ["验收项", "状态", "可复核证据"], records)
    evidence(lines, "evidence/checklist.md")


def build():
    lines = ["# GateA-P0.6 复验简报", ""]
    native = data("vg/native-test-summary.json") or {}
    preflight = data("evidence/preflight.json") or {}
    sessions = [(p.relative_to(BASE).as_posix(), data(p.relative_to(BASE)) or {})
                for p in sorted(EVIDENCE.glob("session-*.json"))]
    gate_state = gate_decision(lines, data("evidence/gate.json"), preflight, sessions)
    audited = native_and_replay(lines, native, preflight)
    interface(lines)
    formal_status = runtime(lines, sessions, gate_state)
    environment(lines)
    checklist(lines, native, preflight, audited, formal_status)
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stdout", action="store_true", help="preview without writing a report")
    args = parser.parse_args()
    result = build()
    if args.stdout:
        print(result)
    else:
        temporary = REPORT.with_suffix(".md.tmp")
        temporary.write_text(result, encoding="utf-8")
        temporary.replace(REPORT)


if __name__ == "__main__":
    main()
