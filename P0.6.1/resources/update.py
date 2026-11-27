"""Recompute P0.6.1 planning ranges from frozen costs and recorded evidence."""
from argparse import ArgumentParser
from collections import Counter
import csv
from importlib.util import module_from_spec, spec_from_file_location
import json
from math import isclose
from pathlib import Path

P = Path(__file__).resolve().parents[1]
R = P.parent
D = P / 'resources'
HISTORY = R / 'P0.6-final'
P05 = R / 'P0.5/resources'
ARMS = ('B', 'Bprime')
KERNELS = ('gemm', 'cholesky')
SCENARIOS = {
    'pressure': (.10, .20),
    'realistic': (.05, .30),
    'optimistic': (.20, .35),
    'ideal': (.50, .70),
    'realistic_center': (.15, .15),
}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def read_csv(path):
    with path.open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]


def write_csv(path, rows):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def write_text(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(value, encoding='utf-8')
    tmp.replace(path)


def frozen_model():
    spec = spec_from_file_location('p061_cost', HISTORY / 'resources/scenario_cost.py')
    model = module_from_spec(spec)
    spec.loader.exec_module(model)
    return model


def offline_service():
    events = sorted(
        (read(path) for path in (P / 'interface/http').glob('*.attempt*.json')
         if not path.name.endswith('.intent.json')),
        key=lambda row: row['started_unix'],
    )
    prereg = read(P / 'interface/preregistration.json')
    n = len({row['logical_id'] for row in events})
    assert {row['logical_id'] for row in events} == {row['logical_id'] for row in prereg['order']}
    assert n == len(prereg['order']) == 48 and len({row['context_id'] for row in prereg['order']}) == 24
    assert all(row['arm'] == 'Bprime' and row['seconds'] > 0 for row in events)
    assert all(a['started_unix'] + a['seconds'] <= b['started_unix']
               for a, b in zip(events, events[1:]))
    window = events[-1]['started_unix'] + events[-1]['seconds'] - events[0]['started_unix']
    return dict(logical=n, http=len(events), elapsed_s=window, logical_ps=n/window,
                http_ps=len(events)/window, summed_http_s=sum(e['seconds'] for e in events))


def formal_evidence():
    binary_rows = read(P / 'evidence/binaries/P061.json')
    binary_by_run = {row['run']: row for row in binary_rows}
    paths = sorted((P / 'formal').glob('P061-*/summary.json'))
    if len(paths) != 4 or len(binary_rows) != 4 or set(binary_by_run) != {p.parent.name for p in paths}:
        raise SystemExit(f'等待四条正式 summary 和一致的二进制审计，目前 {len(paths)} / {len(binary_rows)}。')
    runs = []
    totals = Counter()
    all_nonbase_digests = set()
    for path in paths:
        data = read(path)
        binary = binary_by_run[path.parent.name]
        events = jsonl(path.with_name('http.jsonl'))
        assert 0 <= data['E'] <= data['T'] <= 10
        assert data['E'] == binary['measured_candidates'] == len(binary['candidates'])
        assert len(events) == data['Q_http'] and all(e['seconds'] > 0 for e in events)
        assert set(e['kind'] for e in events) <= {'init', 'opt'}
        digests = {c['candidate_so'] for c in binary['candidates']
                   if c['candidate_so'] != c['baseline_so']}
        noop = sum(c['candidate_so'] == c['baseline_so'] for c in binary['candidates'])
        assert len(digests) == binary['unique_nonbaseline_binaries']
        assert noop == binary['noop_identical_binary']
        all_nonbase_digests.update(digests)
        row = {key: data[key] for key in ('arm', 'kernel', 'T', 'E', 'P', 'Q', 'Q_http', 'H_s', 'stop')}
        row.update(run=path.parent.name, unique_nonbaseline_binaries=len(digests),
                   noop_identical_binary=noop)
        for kind in ('init', 'opt'):
            subset = [e for e in events if e['kind'] == kind]
            row[f'{kind}_http'] = len(subset)
            row[f'{kind}_http_s'] = sum(e['seconds'] for e in subset)
        row['http_s'] = row['init_http_s'] + row['opt_http_s']
        assert row['http_s'] <= row['H_s']
        totals.update({key: row[key] for key in ('E', 'T', 'Q_http', 'http_s', 'init_http_s', 'opt_http_s',
                       'unique_nonbaseline_binaries', 'noop_identical_binary')})
        runs.append(row)
    assert {(row['arm'], row['kernel']) for row in runs} == {(a, k) for a in ARMS for k in KERNELS}
    assert totals['T'] > 0
    totals['globally_distinct_nonbaseline_digests'] = len(all_nonbase_digests)
    return runs, dict(totals)


def rate_label(executed, attempts):
    return f'{executed}/{attempts}（{executed/attempts:.1%}）' if attempts else f'{executed}/{attempts}（无可算比率）'


def cost_rows(model, measurements, cache, prior, offline, formal):
    rates = SCENARIOS.copy()
    if formal:
        runs, totals = formal
        rate = totals['E'] / totals['T']
        rates['formal_pooled'] = (rate, rate)
        for arm in ARMS:
            arm_runs = [row for row in runs if row['arm'] == arm]
            denominator = sum(row['T'] for row in arm_runs)
            if denominator:
                rate = sum(row['E'] for row in arm_runs) / denominator
                rates[f'formal_{arm}'] = (rate, rate)

    service_models = ['P06_mixed_concurrent', 'P061_offline_serial']
    if formal:
        service_models.append('P061_formal_http_profile')
    rows = []
    for stage, groups in model.old.stages.items():
        is_offline = all(group.mix == 'map' for group in groups)
        for service in service_models:
            for scenario, (low_rate, high_rate) in rates.items():
                for high, rate in ((False, low_rate), (True, high_rate)):
                    margin = .60 if high else .90
                    logical = sum(group.runs + (2 if high else 1.56)*group.units
                                  for group in groups if group.mix != 'map')
                    if service == 'P06_mixed_concurrent':
                        qps = prior['logical_ps'] * margin
                    elif service == 'P061_offline_serial':
                        qps = offline['logical_ps'] * margin
                    elif is_offline:
                        qps = prior['logical_ps'] * margin
                    else:
                        expected = sum(group.runs*totals['init_http_s']/len(runs)
                                       + group.units*totals['opt_http_s']/totals['T']
                                       for group in groups)
                        qps = logical / expected * margin
                    cost = model.stages(groups, high, measurements, cache, qps, rate)
                    startup = (2 if len(groups) > 1 else 1) * (
                        (.25 if high else .10) if is_offline else (.50 if high else .25))
                    components = sum(cost[k] for k in ('search_h', 'confirmation_h', 'service_h', 'cpu_budget_h'))
                    assert isclose(cost['elapsed_h'], startup + (1.25 if high else 1.10)*components)
                    assert isclose(cost['service_h'], logical/qps/3600)
                    expected_runs = sum(g.runs + (30 if g.mix == 'map' else 0) for g in groups)
                    winners = expected_runs * 3 * (256 if high else 144)*1024 / 2**30
                    evidence = cost['units'] * (256 if high else 64)*1024 / 2**30
                    assert isclose(cost['winners_gib'], winners) and isclose(cost['root_evidence_gib'], evidence)
                    assert isclose(cost['data_peak_gib'], cache/2**30 + winners + (.90 if high else .35))
                    assert isclose(cost['root_peak_gib'], evidence + (.25 if high else .125))
                    rows.append(dict(stage=stage, scenario=scenario, service_model=service,
                                     side='hi' if high else 'lo',
                                     equivalent_logical_ps=qps if logical else None, **cost))
    return rows


def render(rows, prior, offline, formal, historical_et, offline_funnel):
    lines = [
        '# P0.6.1 资源计划',
        '',
        '阶段规模和成本公式沿用 P0.6-final，使用 P0.5 冻结的 24 项进程和独立验对实测。'
        '模型按单机、独占验对和测速槽估算，墙钟由服务、构建和驱动、独立验对、配对测速、终验及启动构成。'
        '常规和保守两侧分别加 10% 和 25% 调度余量。'
        '线上按 T 计预算，P2-M2 按离线尝试 A 计预算，在线服务费用为零。',
        '',
        '中央现实初值取 15%，宽幅区间取 5%–30%。该区间是会与相邻情景重叠的规划假设，统计置信区间需由后续数据估计。'
        'P1 Batch 1 后应使用分臂和分规模的 E/T、HTTP 成本和实际磁盘峰值重算，再决定后续预算。'
        'E 计完成编译、独立数值验对和真实测速的候选，T 计正式试验分母。固定 T 时，提高 E/T 会使更多候选占用执行槽。',
        '',
        f'历史 P0.6 混合并发采集共 {prior["logical"]} 个逻辑请求、{prior["http"]} 个 HTTP 尝试，'
        f'观测吞吐为 {prior["logical_ps"]:.3f} 逻辑请求/s（{prior["http_ps"]:.3f} HTTP/s）。'
        '主表常规和保守侧分别使用历史逻辑吞吐的 90% 和 60%，每个 run 预留 1 个初始化逻辑请求，'
        '每 T 预留 1.56 或 2 个优化逻辑请求。阶段迁移时吞吐依赖提示长度、输出和并发。',
        '',
        f'P0.6.1 的离线 B′ 采集以串行处理 {offline["logical"]} 个逻辑请求和 {offline["http"]} 个 HTTP 尝试，'
        f'请求窗口 {offline["elapsed_s"]:.1f} s，吞吐 {offline["logical_ps"]:.3f} 逻辑请求/s'
        f'（{offline["http_ps"]:.3f} HTTP/s）。窗口包括请求间隙，HTTP 尝试耗时合计 {offline["summed_http_s"]:.1f} s。'
        'CSV 中按串行观测吞吐计算的结果用于排期敏感性。',
        '',
        '## 阶段预算',
        '',
        '|阶段|预算|run 数|压力 10%–20% h|现实 5%–30% h|现实中央 15% h¹|乐观 20%–35% h|理想 50%–70% h|数据盘新增 GiB|系统盘新增 GiB|',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|',
    ]
    main_rows = [row for row in rows if row['service_model'] == 'P06_mixed_concurrent']
    for stage in dict.fromkeys(row['stage'] for row in main_rows):
        by_stage = [row for row in main_rows if row['stage'] == stage]
        lookup = {(row['scenario'], row['side']): row for row in by_stage}

        def span(scenario, field):
            return '–'.join(f'{lookup[scenario, side][field]:.2f}' for side in ('lo', 'hi'))

        first = by_stage[0]
        unit = 'A' if stage.startswith('P2-M2') else 'T'
        label = 'P1 full（含 16 次 N/C 校准）' if stage == 'P1 full' else stage
        values = [span(scenario, 'elapsed_h') for scenario in SCENARIOS]
        lines.append('|' + '|'.join([label, f'{first["units"]:,} {unit}', str(first['runs']),
                     values[0], values[1], values[4], values[2], values[3],
                     span('realistic', 'data_peak_gib'), span('realistic', 'root_peak_gib')]) + '|')

    lines += [
        '',
        '¹ 两端都固定 E/T=15%，分别代入常规和保守成本。P1 Batch 1 含于 P1 full。每个 P3 合计含 T30 主矩阵及对应 T75 子集。',
        '',
        '数据盘按一份共享输入（1.059 GiB）、每个 run 最多 3 份按内容寻址的保留二进制及编译和服务暂存预留。'
        'P2 另按 30 次基线初始化计入耗时和产物配额。系统盘按每 T/A 64/256 KiB 证据和 0.125/0.25 GiB 临时开销预留。'
        '已产生的缓存和新测磁盘余量应按同一基准核算。数据盘保护线为 3 GiB。',
        '',
        '## 执行率和二进制复核',
        '',
        f'历史 P0.6 两条正式轨迹合计 E/T 为 {rate_label(*historical_et)}。'
    ]
    if formal:
        runs, totals = formal
        lines += [
            '',
            '|臂|内核|E/T|运行内唯一非基线二进制|与基线 SHA 相同的测速项|闭环墙钟 s|HTTP 尝试 / 实耗 s|',
            '|---|---|---:|---:|---:|---:|---:|',
        ]
        for row in sorted(runs, key=lambda row: (row['arm'], row['kernel'])):
            lines.append(f'|{row["arm"]}|{row["kernel"]}|{rate_label(row["E"], row["T"])}|'
                         f'{row["unique_nonbaseline_binaries"]}|{row["noop_identical_binary"]}|'
                         f'{row["H_s"]:.1f}|{row["Q_http"]} / {row["http_s"]:.1f}|')
        for arm in ARMS + ('合计',):
            arm_runs = [row for row in runs if row['arm'] == arm or arm == '合计']
            e = sum(row['E'] for row in arm_runs)
            t = sum(row['T'] for row in arm_runs)
            unique = sum(row['unique_nonbaseline_binaries'] for row in arm_runs)
            noop = sum(row['noop_identical_binary'] for row in arm_runs)
            wall = sum(row['H_s'] for row in arm_runs)
            q = sum(row['Q_http'] for row in arm_runs)
            http_s = sum(row['http_s'] for row in arm_runs)
            lines.append(f'|{arm}|小计|{rate_label(e, t)}|{unique}|{noop}|{wall:.1f}|{q} / {http_s:.1f}|')

        lines += [
            '',
            '唯一非基线二进制以各运行自身未调度基线 SHA 为参照，先按运行内 SHA 去重再加总。'
            f'四条轨迹跨运行合并后有 {totals["globally_distinct_nonbaseline_digests"]} 个不同的非基线 SHA。'
            '命中基线 SHA 的候选也占用验对和测速资源，所以在 E 内计费。',
            '',
            f'正式 HTTP 敏感性以每 run 初始化 HTTP 累计 {totals["init_http_s"]/len(runs):.2f} s，'
            f'每 T 优化 HTTP 累计 {totals["opt_http_s"]/totals["T"]:.2f} s 外推，两侧继续使用 90%/60% 吞吐折减。'
            '累积时间含重试，闭环墙钟还包含程序初始化、验证、测速和终验。'
            '正式结果限于两种 LARGE 内核和固定种子，表中实测 E/T 仅供独立敏感性计算。',
        ]
    else:
        lines += ['', 'P0.6.1 正式执行率、二进制审计及正式 HTTP 实耗等待四条轨迹齐备后更新。']

    if offline_funnel:
        lines += [
            '',
            '## 匹配离线面板',
            '',
            '|臂|原生合法未见 / 48|同上下文内跨种子去重 / 48|去重且满足决策契约 / 48|',
            '|---|---:|---:|---:|',
        ]
        for row in offline_funnel:
            assert int(row['logical_den']) == 48
            lines.append(f'|{row["arm"]}|{row["novel_legal"]}/48|{row["novel_legal_unique"]}/48|'
                         f'{row["effective_unique"]}/48|')
        lines += ['', '离线指标止于原生合法性和决策契约，闭环 E/T 还要求独立数值验对和实际测速。']

    lines += [
        '',
        '[分阶段成本及吞吐敏感性](resources/stage-estimates.csv) · [证据摘要](resources/calibration.json) · '
        '[冻结实测输入](../P0.5/resources/measured-inputs.csv) · [成本复算脚本](resources/update.py)',
    ]
    return '\n'.join(lines) + '\n'


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--planning-only', action='store_true', help='只出规划预算和已齐备的离线证据')
    args = parser.parse_args()
    formal = None if args.planning_only else formal_evidence()
    prior = read(HISTORY / 'resources/calibration.json')
    old_runs = [read(path) for path in (HISTORY / 'formal').glob('P06F-*/summary.json')]
    historical_et = tuple(sum(row[k] for row in old_runs) for k in ('E', 'T'))
    assert len(old_runs) == 2 and historical_et == (3, 20)
    offline = offline_service()
    funnel_path = P / 'interface/funnel.csv'
    offline_funnel = read_csv(funnel_path) if funnel_path.exists() else []
    if not args.planning_only:
        assert {row['arm'] for row in offline_funnel} == {'A', "R'", *ARMS}
    measurements = {
        (row['kernel'], row['size']): {k: float(row[k]) for k in ('k', 'p90k', 'wall', 'p90wall', 'verify')}
        for row in read_csv(P05 / 'measured-inputs.csv')
    }
    assert len(measurements) == 24
    cache = read(P05 / 'resource-settings.json')['shared_input_bytes']
    model = frozen_model()
    assert len(model.old.stages) == 12
    assert sum(g.units for g in model.old.stages['P1 full']) == 5430
    assert [(g.units, g.runs) for g in model.old.stages['P1 full'] if g.mix == 'cal'] == [(480, 16)]
    rows = cost_rows(model, measurements, cache, prior, offline, formal)
    report = render(rows, prior, offline, formal, historical_et, offline_funnel)
    calibration = dict(
        planning_only=args.planning_only, planning_execute_rates=SCENARIOS,
        P06_mixed_concurrent={k: prior[k] for k in ('logical', 'http', 'elapsed_s', 'logical_ps', 'http_ps')},
        P061_offline_serial=offline, historical_formal=dict(E=historical_et[0], T=historical_et[1]),
        formal_runs=formal[0] if formal else None, formal_total=formal[1] if formal else None,
    )
    write_csv(D / 'stage-estimates.csv', rows)
    write_text(D / 'calibration.json', json.dumps(calibration, ensure_ascii=False, indent=2) + '\n')
    write_text(P / 'resource_plan.md', report)
    print(f'{len(rows)} 条预算，{len(formal[0]) if formal else 0} 条正式证据')


if __name__ == '__main__':
    main()
