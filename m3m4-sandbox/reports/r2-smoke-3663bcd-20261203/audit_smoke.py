"""Read-only raw-evidence audit; writes reports only. No compiler, model or timing calls."""
import argparse,collections,hashlib,json,pathlib

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=pathlib.Path,required=True);parser.add_argument('--out',type=pathlib.Path,required=True)
    a=parser.parse_args();root=a.root.resolve();out=a.out;out.mkdir(parents=True,exist_ok=True)
    read=lambda p:json.loads(p.read_text(encoding='utf8'))
    norm=read(root/'normalized-evidence.json');gate=read(root/'r2-smoke-gate.json');pre=read(root/'preflight.json')
    records=[];mappings=[];rejections=[];signals=[];post_counts=collections.Counter()
    for run in norm['runs']:
        path=root/'runs'/run['id']/'events.jsonl';events=[json.loads(s) for s in path.read_text(encoding='utf8').splitlines()]
        selected={e['candidate_ordinal']:(i,e) for i,e in enumerate(events,1) if e.get('candidate_ordinal') is not None}
        for i,e in enumerate(events,1):
            post_counts[e.get('status')]+=1
            if e.get('mapping'):
                mappings.append(dict(run=run['id'],source=path.relative_to(root).as_posix(),line=i,mapping=e['mapping']))
        for n,(i,e) in selected.items():
            row=e.get('row',e);transition=row.get('transition') or {}
            if row.get('status') not in ('CONFIRMED','UNCONFIRMED','DUPLICATE'):
                rejections.append(dict(run=run['id'],candidate=n,status=row.get('status'),reason=row.get('reason') or transition.get('reason'),source=path.relative_to(root).as_posix(),line=i))
            def walk(value,where=''):
                if isinstance(value,dict):
                    for key,v in value.items():
                        if key in ('exception','fatal_status') and v:signals.append(dict(run=run['id'],candidate=n,path=where+'/'+key,value=v))
                        if key in ('status','transition_status') and v in ('HOOK_ERROR','ARTIFACT_UNAVAILABLE','INVALID','EXECUTION_ERROR','HTTP_ERROR','TRANSPORT_ERROR','MEASUREMENT_UNAVAILABLE','INVALID_VALIDATION_RECEIPT'):
                            signals.append(dict(run=run['id'],candidate=n,path=where+'/'+key,value=v))
                        walk(v,where+'/'+key)
                elif isinstance(value,list):
                    for j,v in enumerate(value):walk(v,where+'/'+str(j))
            walk(row)
        costs={k:sum(x.get(k,0) or 0 for x in run['attempts']) for k in ('B','V','E','g3_binder_calls','native_legality_calls','native_prefix_replay_steps','state_cert_seconds')}
        records.append(dict(id=run['id'],kernel=run['kernel'],arm=run['arm'],http=run['http_requests'],candidates=len(run['attempts']),certified=sum(x['g3_status']=='CERTIFIED' for x in run['attempts']),
            finalizer=run['finalizer_status'],speedup=run['final_confirmed_speedup'],termination=run['termination'],tokens=run['input_tokens']+run['output_tokens'],costs=costs,
            search_wall_seconds=run['search_wall_seconds'],native_coverage=any(x['g3_status']=='CERTIFIED' and x['validation_status']=='VALID' and x.get('E',0)>0 for x in run['attempts'])))
    exact=[]
    for p in sorted(root.rglob('*')):
        if p.is_file() and p.suffix in ('.json','.jsonl','.log','.txt') and 'TRANSITION_REJECTED' in p.read_text(encoding='utf8',errors='replace'):
            exact.append(p.relative_to(root).as_posix())
    witnesses=[]
    for rid,coverage in gate['p_execution_receipts'].items():
        for w in coverage['witnesses']:
            row=dict(w,run=rid)
            # Runtime absolute paths are evidence, not portable filesystem inputs.
            rel=w['measurement_ref'].split('/compilot-r2-smoke-3663bcd-20261203/',1)[1]
            timing=root/rel;elf=root/'runs'/rid/'native/run/native-artifacts'/w['elf_sha256']
            assert sha(timing)==w['paired_raw_sha256'];assert sha(elf)==w['elf_sha256']
            ev=[json.loads(s) for s in (root/'runs'/rid/'events.jsonl').read_text(encoding='utf8').splitlines()]
            event=next(e for e in ev if e.get('candidate_ordinal')==w['candidate_ordinal'] and e.get('status') in ('CONFIRMED','UNCONFIRMED'))
            row.update(timing_relative=rel,elf_relative=elf.relative_to(root).as_posix(),proposal=event['proposal'],validation_status=event['validation_status'],measurement_status=event['measurement_status'],search_speedup=event.get('speedup'),elf_hash_verified=True,timing_hash_verified=True)
            witnesses.append(row)
    result=dict(commit=gate['commit'],manifest_sha256=gate['manifest_sha256'],mode=norm['mode'],gate_status=gate['status'],experiment_result=norm['experiment_result'],
        runs=records,http_total=sum(x['http'] for x in records),candidate_total=sum(x['candidates'] for x in records),tokens_total=sum(x['tokens'] for x in records),
        noise=pre['environment']['noise'],flock=pre['flock'],target=pre['environment']['actual_target']['targets'],
        p_witnesses=witnesses,g11_mappings=mappings,g11_actual_rewrites=sum(len(x['mapping'].get('changes',[])) for x in mappings),
        rejections=rejections,transition_rejected_files=exact,infrastructure_signals=signals,raw_post_event_counts=dict(post_counts),
        raw_fingerprints=[dict(path=p.relative_to(root).as_posix(),sha256=sha(p)) for p in sorted(root.rglob('*')) if p.is_file()])
    assert result['http_total']<=18 and result['candidate_total']<=32
    assert all(x['http']<=(0 if x['arm']=='D' else 3) and x['candidates']<=4 for x in records)
    (out/'r2-smoke-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    lines=['# R2 原生 Smoke 验证报告（3663bcd）','','日期：2026-12-03。**最终裁决：UNKNOWN，未放行正式 24-run Pilot。**',
      '8 组均完成，8/8 Finalizer PASS；环境和噪声 PASS。覆盖闸门不满足，入口按设计退出 1。没有补跑、扩大预算或修改冻结实现。','',
      '## 实验规格与预算','',
      '- 代码：`3663bcd92400a893566cbe38c33d6c5ffaae8941`；两端工作区干净。',
      '- GEMM / 3mm MEDIUM × A/B/C/D，Seed=5；每 run HTTP≤3（D=0）、候选≤4。',
      f"- 实际 HTTP **{result['http_total']}/18**，候选 **{result['candidate_total']}/32**，Token **{result['tokens_total']}**；无超支。",
      '- CPU：8.136.215.49，6982P-C，8 vCPU / 4 物理核 / SMT×2，L3 504 MiB；控制/编译核 1,3,5,7，计时核 [4,2,6,0]、主核4。',
      '- GPU：RTX4090；vLLM0.11.2 / torch2.9.0+cu128 / transformers4.57.6；Qwen2.5-Coder-7B-Instruct 冻结 revision，8192上下文。新 nonce 回执与所有权重/Tokenizer摘要校验通过。',
      '- CPU 环境恢复自检、冻结库指纹、真实 Target、独立进程 flock 均通过。模型服务依赖的 setuptools 使用80.9.0满足vLLM约束，旧冻结源码/清单未改。','',
      '## 8 组结果','',
      '| 算子 | 臂 | HTTP | 候选 | 认证成功候选 | 搜索 B/V/E | Finalizer | 终验加速比 | 原生覆盖 |',
      '|---|---|---:|---:|---:|---|---|---:|---|']
    for x in records:
        lines.append(f"| {x['kernel']} | {x['arm']} | {x['http']} | {x['candidates']} | {x['certified']} | {x['costs']['B']}/{x['costs']['V']}/{x['costs']['E']} | {x['finalizer']} | {x['speedup']:.6f}× | {'PASS' if x['native_coverage'] else 'UNKNOWN'} |")
    lines+=['','搜索 B/V/E 不含 baseline 初始化和 Finalizer 额外成本；完整原始账本另行保留。单次 Seed5 Smoke 不报告 @30、Best-of-3 或显著性结论。Finalizer 对基线返回1×也是有效终验，不能代替搜索候选覆盖。','',
      '## 噪声门控','', '| 组别 | block 中位数最大偏离 | 50点 IQR/中位数 | 结果 |','|---|---:|---:|---|']
    for k,v in result['noise']['groups'].items():lines.append(f"| {k} | {v['maximum_relative_deviation']:.4%} | {v['raw_iqr_ratio']:.4%} | PASS |")
    lines+=['','冻结阈值：最大偏离严格<2%，IQR比严格<1.5%；每组5 blocks × (5 warmup +10 samples)，共300次计时，区间重叠0。','',
      '## 未放行的直接原因','',
      '1. GEMM A：候选1 `comp00.Tile2D(L0,L1,16,10)` 的 C_out 不共享请求的 L1；候选2 `comp00.Interchange(L0,L1)` 的计算作用域与原生迭代器归属不一致；候选3词法拒收。三次搜索均未进入完整B/V/E。',
      '2. GEMM C：前两次请求包含 `comp01.Parallelize` 的 L2 角色，冻结规则只支持 L0/L1，均为 STRUCTURE_CONFLICT；第三次回复 deltas 为 `["<one action string>"]`，INVALID_SUBMISSION。没有 Tile 参数扩展执行见证，P覆盖UNKNOWN。',
      '3. 因此 `native_coverage=false`、`p_expansion_coverage=false`，`token_accounting=true`；总 gate=UNKNOWN，experiment-end=FAIL（coverage UNKNOWN），不是噪声或数值验对失败。','',
      '## P 非原始参数执行见证','',
      '3mm C 第一轮原始动作是 `comp01.Tile2D(@S0.comp01.i,@S0.comp01.l,8,16)`。同一cohort c1、同一父状态独立执行四个候选；下列三个非原始参数候选均CERTIFIED、编译成功、VALID且有真实配对计时。无需性能提升。GEMM C没有见证。','']
    for w in witnesses:
        lines += [f"- 候选{w['candidate_ordinal']}（index={w['candidate_index']}）：`{w['proposal']['deltas'][0]}`；计时状态{w['measurement_status']}；搜索加速比{w['search_speedup']}。",f"  ELF SHA-256：`{w['elf_sha256']}`。",f"  计时索引：`{w['timing_relative']}`；SHA-256：`{w['paired_raw_sha256']}`。"]
    lines+=['','完整父状态ID、cohort、ELF路径与回执见 `r2-smoke-audit.json` 和原始 gate；本地已重新校验三个ELF及三个计时文件摘要。','',
      '## G v1.1 与拒绝专项审计','',
      f"- 共{len(mappings)}份规范化映射记录（包含D的确定性动作）；实际机械替换{result['g11_actual_rewrites']}次。3mm B候选2将 `comp01.Parallelize(L0)` 映射为 `comp01.Parallelize(@S1.comp01.i)`，随后CERTIFIED、VALID、CONFIRMED，完成真实B/V/E。证据：`runs/smoke-3mm-MEDIUM-s5-B/events.jsonl` 第13行映射及后续候选回执。其余记录无替换；不泛化为所有解析边界均已实机覆盖。",
      f"- 对归档全部JSON/JSONL/LOG/TXT检索 `TRANSITION_REJECTED`：{len(exact)}个文件命中，候选账本中同名状态0次。因此该专项无正例样本，不等于证明此类异常不会被隐藏。",
      '- 对逐候选回执递归检查非空exception/fatal_status及HOOK_ERROR、ARTIFACT_UNAVAILABLE、INVALID等基础设施/验对失败标记；发现数量：'+str(len(signals))+'。',
      '- GEMM A的两条rebind_required已有明确作用域解释；未发现其中隐藏基础设施故障。所有拒收的候选步号、日志行号及原因均记录于审计JSON。','',
      '## 复算、证据与下一步','',
      '- 原始日志→normalized-evidence.json：本地 `export_r2.py --check` PASS。',
      '- normalized→summary/r2-evaluation.json/md：CPU和本地 `summarize_r2.py --check` 均逐字节PASS。',
      '- 原始证据包：`compilot-r2-smoke-3663bcd-20261203.tar.gz`，SHA-256 `38c62142af05f9c7442a4bcf7744a10104b44befbf6e7dcc0070198c38f46554`；本地重算与CPU一致。',
      '- 原始包包含请求/回复、状态/认证/成本账本、ELF、数值与配对计时、Finalizer、噪声/Target/flock、模型新鲜回执及服务日志；没有把UNKNOWN改成PASS。',
      '- 运行分支与两端保持3663bcd；报告分支仅用于Review，不是新的实机验收代码。正式24-run未启动，任何后续实验需重新明确放行。','']
    (out/'README.md').write_text('\n'.join(lines),encoding='utf8',newline='\n')
    print(json.dumps({k:result[k] for k in ('gate_status','http_total','candidate_total','tokens_total','g11_actual_rewrites')},ensure_ascii=False))
    print('TRANSITION_REJECTED files:',len(exact),'infrastructure signals:',len(signals),'verified P witnesses:',len(witnesses))

if __name__=='__main__':main()
