"""Offline audit and descriptive summary of the frozen 30-run experiment."""
from pathlib import Path
from collections import Counter
from statistics import geometric_mean, median
from datetime import datetime, timezone, timedelta
import hashlib, json, sys

root=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else Path.cwd()/'stage2a-recomputed'
out.mkdir(parents=True,exist_ok=False)
def read(path): return json.loads(path.read_bytes())
def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def local(path): return root/Path(path).relative_to('/root/compilot-stage2a-eed7d67-20261202')
state=read(root/'status.json')
manifest=read(root/'stage2a_manifest.frozen.json')
assert sha(root/'stage2a_manifest.frozen.json')=='8fe1b7c7d28e60fbf7114f85fd3b4e11c78a71c56dc35a5168da7e5f01c93572'
assert state['status']=='COMPLETE' and len(state['completed'])==len(manifest['runs'])==30
assert (root/'exit-code.txt').read_text().strip()=='0'
rows=[]
for case,finished in zip(manifest['runs'],state['completed'],strict=True):
    assert all(case[k]==finished[k] for k in case)
    folder=local(finished['directory'])
    assert sha(folder/'run-summary.json')==finished['summary_sha256']
    summary=read(folder/'run-summary.json')
    ctl=read(folder/'controller/state.json')
    config=read(folder/'run-config.json')
    assert config['config']['budget_axis']=='T' and config['config']['budget_limit']==30
    assert config['config']['seed']==case['seed']
    assert summary['search_finished'] is True
    history=ctl['history']
    receipts=[t for h in history for t in h.get('transport_receipts',[])]
    ledger=summary['ledger']
    assert ledger['http_post']==len(receipts)==finished['http_post'] and len(receipts)<=30
    assert ledger['input_tokens']==sum(t['input_tokens'] for t in receipts)
    assert ledger['output_tokens']==sum(t['output_tokens'] for t in receipts)
    final=summary['finalization']
    assert final['status']=='PASS' and final['independent_validation_seed']==case['seed']+47000
    for key in ['selected','baseline']:
        assert sha(local(final[key+'_path']))==final[key+'_sha256']
        proof=final[key+'_confirmation']
        assert proof['validation_status']=='VALID' and proof['measurement_status']=='CONFIRMED'
        for ref,hashed in [('validation_ref','validation_sha256'),('measurement_ref','paired_raw_sha256'),('measurement_record_ref','measurement_record_sha256')]:
            assert sha(local(proof[ref]))==proof[hashed]
    statuses=Counter(h['status'] for h in history)
    denominator=ledger['independent_schedule_attempt']
    rows.append(dict(**case,http_post=ledger['http_post'],rounds=len(history),
        outer_protocol_ok=sum(t['status']=='OK' for t in receipts),
        max_total_tokens=max((t['input_tokens']+t['output_tokens'] for t in receipts),default=0),
        certified_transition=ledger['certified_transition'],schedule_attempts=denominator,
        effective_certification_rate=ledger['certified_transition']/denominator if denominator else None,
        scope_conflict=statuses['SCOPE_CONFLICT'],batch_not_independent=statuses['BATCH_NOT_INDEPENDENT'],
        stale_role=statuses['STALE_ROLE'],unconfirmed_rounds=sum(h.get('measurement_status')=='UNCONFIRMED' or h['status']=='UNCONFIRMED' for h in history),status_counts=dict(statuses),
        search_incumbent_speedup=summary['search_incumbent_speedup'],final_confirmed_speedup=summary['final_confirmed_speedup'],
        finalizer=final['status'],no_improvement=final['no_improvement'],ledger=ledger,
        total_certification_costs=summary['total_certification_costs'],directory=folder.relative_to(root).as_posix(),
        selected_sha256=final['selected_sha256'],selected_schedule=final['selected_schedule']))
assert sum(r['http_post'] for r in rows)==state['total_http_post']<=900
groups=[]
for kernel in ['gemm','3mm']:
    for arm in ['A+','A+G','D+G']:
        rs=[r for r in rows if r['kernel']==kernel and r['arm']==arm]
        assert len(rs)==5 and {r['seed'] for r in rs}=={11,23,37,53,71}
        speeds=[r['final_confirmed_speedup'] for r in rs]
        cert=sum(r['certified_transition'] for r in rs); attempts=sum(r['schedule_attempts'] for r in rs)
        groups.append(dict(kernel=kernel,arm=arm,n=5,geomean_final_speedup=geometric_mean(speeds),median_final_speedup=median(speeds),
            minimum=min(speeds),maximum=max(speeds),by_seed={str(r['seed']):r['final_confirmed_speedup'] for r in sorted(rs,key=lambda r:r['seed'])},
            certified_transition=cert,schedule_attempts=attempts,effective_certification_rate=cert/attempts if attempts else None,
            scope_conflict=sum(r['scope_conflict'] for r in rs),batch_not_independent=sum(r['batch_not_independent'] for r in rs),
            stale_role=sum(r['stale_role'] for r in rs),unconfirmed_rounds=sum(r['unconfirmed_rounds'] for r in rs),
            no_improvement_runs=sum(r['no_improvement'] for r in rs),http_post=sum(r['http_post'] for r in rs),
            input_tokens=sum(r['ledger']['input_tokens'] for r in rs),output_tokens=sum(r['ledger']['output_tokens'] for r in rs),
            state_cert_seconds=sum(r['total_certification_costs']['state_cert_seconds'] for r in rs),
            native_legality_calls=sum(r['total_certification_costs']['native_legality_calls'] for r in rs),
            g3_binder_calls=sum(r['total_certification_costs']['g3_binder_calls'] for r in rs),
            native_prefix_replay_steps=sum(r['total_certification_costs']['native_prefix_replay_steps'] for r in rs),
            process_wall_seconds=sum(r['ledger']['process_wall_seconds'] for r in rs)))
result=dict(commit=state['experiment_commit'],manifest_sha256=state['manifest_sha256'],started_at=state['started_at'],finished_at=state['finished_at'],
    runs=rows,groups=groups,total_http_post=state['total_http_post'],total_http_cap=900,
    certification_rate_definition='sum certified_transition / sum independent_schedule_attempt; includes accepted certificate cache hits; physical calls reported separately',
    scope_definition='Exact SCOPE_CONFLICT round status; BATCH_NOT_INDEPENDENT and STALE_ROLE are separate counts.',
    speedup_definition='Geometric mean over all five final_confirmed_speedup values, including 1.0 no-improvement runs; not search speedup.')
(out/'stage2a-summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
start=datetime.fromisoformat(state['started_at']);end=datetime.fromisoformat(state['finished_at']);zone=timezone(timedelta(hours=8))
lines=['# Stage 2A 正式 30-run 结果','',f"实机冻结提交 `{state['experiment_commit']}`。北京时间 {start.astimezone(zone):%Y-%m-%d %H:%M:%S} 至 {end.astimezone(zone):%Y-%m-%d %H:%M:%S}，用时 {(end-start).total_seconds()/60:.2f} 分钟。",'',
    f"全部 30 runs 按冻结 Manifest 完成，Finalizer 30/30 PASS；HTTP 共 {state['total_http_post']}/900。每条上限 30，模型提前 STOP 原样保留，没有补满预算。未混入 Smoke，未启动其他实验。",'',
    '## 五种子终验加速比','',
    '| 工作负载 | 臂 | 几何均值 | 中位数 | seed 11 | seed 23 | seed 37 | seed 53 | seed 71 |',
    '|---|---|---:|---:|---:|---:|---:|---:|---:|']
for g in groups:
    lines.append(f"| {g['kernel']} | {g['arm']} | {g['geomean_final_speedup']:.4f} | {g['median_final_speedup']:.4f} | "+' | '.join(f"{g['by_seed'][str(seed)]:.4f}" for seed in [11,23,37,53,71])+' |')
lines+=['','每个格子均为独立 Finalizer 的 final_confirmed_speedup。无提升值纳入全部统计，未以搜索最佳值替代终验。五种子描述统计不作为显著性检验。','','## 认证、冲突与物理成本','',
    '| 工作负载/臂 | 有效认证/尝试 | 认证率 | scope 冲突 | 非独立批次 | stale role | 认证总秒 | legality | G3 binder | 前缀重放步 |',
    '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for g in groups:
    rate='N/A' if g['effective_certification_rate'] is None else f"{g['effective_certification_rate']:.1%}"
    lines.append(f"| {g['kernel']}/{g['arm']} | {g['certified_transition']}/{g['schedule_attempts']} | {rate} | {g['scope_conflict']} | {g['batch_not_independent']} | {g['stale_role']} | {g['state_cert_seconds']:.3f} | {g['native_legality_calls']} | {g['g3_binder_calls']} | {g['native_prefix_replay_steps']} |")
lines+=['','认证率为总 certified_transition / 总 independent_schedule_attempt，包含已认证缓存命中；不冒充物理认证调用成功率。物理成本使用含 setup 的 total_certification_costs。scope 只统计 SCOPE_CONFLICT，其他拒收分列，A+ 的 rebind_required 不混入该计数。','','## Token、HTTP 与保留结果','',
    '| 工作负载/臂 | HTTP | 输入 token | 输出 token | UNCONFIRMED 回合 | 无提升 run | run 墙钟秒合计 |',
    '|---|---:|---:|---:|---:|---:|---:|']
for g in groups:
    lines.append(f"| {g['kernel']}/{g['arm']} | {g['http_post']} | {g['input_tokens']} | {g['output_tokens']} | {g['unconfirmed_rounds']} | {g['no_improvement_runs']} | {g['process_wall_seconds']:.3f} |")
lines+=['','Token 取真实服务 usage 并与逐条 transport receipt 核对；完整逐 run 账本、状态分布、搜索/终验分列及 ELF SHA 见 stage2a-summary.json。',
    '完整原始请求、响应、checkpoint、状态转移、缓存、认证证据、编译产物、独立数值验证和终验读数保留在归档中。',
    '归档及 SHA 核验完成后仍等待用户确认，再停机释放实例。']
(out/'stage2a-results.md').write_text('\n'.join(lines)+'\n',encoding='utf8',newline='\n')
print(json.dumps(dict(completed=30,total_http=state['total_http_post'],groups=groups),ensure_ascii=False,indent=2))
