"""Offline summary of a normalized evidence export; never launches experiments.

Input: {mode: real|synthetic, runs: [...], evidence: [{path,sha256}],
        historical_reference: [... optional ...]}.
Run/attempt schema and missing-data policy are in reports/r2-evaluation-spec.md.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r2.evaluation import summarize


def sha(data):return hashlib.sha256(data).hexdigest()


def render(report):
    def fmt(x):return 'UNKNOWN' if x is None else f'{x:.6g}'
    lines=['# R2 统一评价汇总', '',f"证据模式：**{report['mode']}**；状态：{report['status']}。",
        '性能来自独立 Finalizer；@30 为冻结双上限终点。三种子仅报告中位数和 Best-of-3。',
        '', '| 臂 | 算子 | 中位数 @30 | Best-of-3@30 | 已确认/预注册 |', '|---|---|---:|---:|---:|']
    for arm,kernels in report['performance'].items():
        for kernel,row in kernels.items():
            lines.append(f"| {arm} | {kernel} | {fmt(row['median_at30'])} | {fmt(row['best_of_3_at30'])} | {row['n_confirmed']}/3 |")
        row=report['geomeans'][arm]
        lines.append(f"| {arm} | 跨算子几何均值 | {fmt(row['median_at30'])} | {fmt(row['best_of_3_at30'])} | — |")
    lines+=['','| 相对提升 | 中位数口径 | Best-of-3口径 |','|---|---:|---:|']
    for name,row in report['relative'].items():
        lines.append(f"| {name} | {fmt(row['median_at30'])} | {fmt(row['best_of_3_at30'])} |")
    lines+=['','## 实际搜索开销（失败/重复均包含）','',
        '| 臂 | 尝试/去重调度/HTTP | Token | G3/原生调用/前缀步数 | B/V/E | 认证秒/搜索墙钟秒 |',
        '|---|---|---:|---|---|---|']
    for arm,c in report['costs'].items():
        group=lambda keys:'/'.join(fmt(c[k]) for k in keys)
        lines.append(f"| {arm} | {group(('candidate_attempts','distinct_schedules','http_requests'))} | {fmt(c['total_tokens'])} | "
            f"{group(('g3_binder_calls','native_legality_calls','native_prefix_replay_steps'))} | {group(('B','V','E'))} | "
            f"{group(('state_cert_seconds','search_wall_seconds'))} |")
    lines+=['','## 辅助诊断','', '| 臂 | 原生合法率（已检查） | 认证率（全部候选） | 原生合法性未知数 |', '|---|---:|---:|---:|']
    for arm,d in report['diagnostics'].items():
        lines.append(f"| {arm} | {fmt(d['native_legality_rate']['value'])} | {fmt(d['certification_rate']['value'])} | {d['native_legality_unknown']} |")
    lines+=['','## 历史最大值（辅助，非同机可比结论）','']
    lines += [f'- {k}: {fmt(v)}×' for k,v in report['historical_reference']['max_by_kernel'].items()] or ['未提供历史参照；不推测。']
    lines+=['','预算曲线在 JSON 中分列 `distinct_schedules`、`http_requests`；另列收费轴 `candidate_attempts`。',
        'D 的 HTTP 曲线为 null。每条曲线包含 0–30 点、实际观测/终止后保持标记；中断未知尾部为 null。',
        '曲线只使用当时搜索 CONFIRMED+VALID 的结果，不使用未来终验数据。缺失终验不补成 1×，不剔除失败 seed。',
        '本报告不生成置信区间或显著性结论；D 的三个 seed 是确定性策略的测量重复。','']
    return '\n'.join(lines)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--check',action='store_true',help='compare existing outputs byte-for-byte, no writes')
    args=p.parse_args();source=args.input.resolve();data=json.loads(source.read_bytes())
    if data.get('mode') not in ('real','synthetic'):raise ValueError('explicit real/synthetic mode required')
    refs=data.get('evidence',[])
    if data['mode']=='real' and not refs:raise ValueError('real input requires raw evidence fingerprints')
    names=set()
    for ref in refs:
        relative=Path(ref['path'])
        if relative.is_absolute() or '..' in relative.parts:raise ValueError('evidence paths must be portable relative paths')
        target=(source.parent/relative).resolve()
        if not target.is_relative_to(source.parent):raise ValueError('evidence outside input directory')
        if sha(target.read_bytes())!=ref['sha256']:raise ValueError('evidence fingerprint mismatch')
        names.add(ref['path'])
    if data['mode']=='real':
        for run in data['runs']:
            if not run.get('evidence_paths') or not set(run['evidence_paths'])<=names:
                raise ValueError('each real run requires registered raw evidence paths')
    smoke=data.get('experiment_mode')=='smoke'
    if smoke:
        from r2.export import smoke_summary
        report=smoke_summary(data['runs'])
    else:report=summarize(data['runs'],data.get('historical_reference'))
    if 'experiment_result' in data:
        report['experiment_result']=data['experiment_result']
        if data['experiment_result'].get('status')!='PASS':report['status']='INCOMPLETE'
    report.update(mode=data['mode'],input_sha256=sha(source.read_bytes()),evidence=refs,
                  provenance_note='normalized export statistics; raw exporter schema='+str(data.get('export_schema')))
    if smoke:
        lines=['# R2 Smoke 汇总','',f"模式：{data['mode']}；状态：{report['status']}。仅 smoke，不报告 @30/Best-of-3。",'',
               '| Run | HTTP | 候选 | Finalizer | 终验加速比 |','|---|---:|---:|---|---:|']
        lines += [f"| {r['id']} | {r['http_requests']} | {len(r['attempts'])} | {r['finalizer_status']} | {r['final_confirmed_speedup']} |" for r in report['runs']]
        markdown='\n'.join(lines)+'\n'
    else:markdown=render(report)
    waiver=data.get('experiment_result',{}).get('smoke_waiver')
    if waiver is not None:
        report['smoke_waiver']=waiver
        markdown+='\n## Smoke UNKNOWN + 补充功能验收 PASS（组合放行审计）\n\n```json\n'+json.dumps(waiver,ensure_ascii=False,indent=2)+'\n```\n'
    outputs={'r2-evaluation.json':(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode(),
             'r2-evaluation.md':markdown.encode()}
    if args.check:
        for name,raw in outputs.items():
            if (args.out/name).read_bytes()!=raw:raise ValueError('output differs: '+name)
    else:
        args.out.mkdir(parents=True,exist_ok=False)
        for name,raw in outputs.items():(args.out/name).write_bytes(raw)
    print('PASS: offline summary '+('checked' if args.check else 'written')+'; mode='+data['mode'])


if __name__=='__main__':main()
