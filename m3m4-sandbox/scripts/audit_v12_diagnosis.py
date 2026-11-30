"""Print the archive-only diagnosis as Markdown. Run from the sandbox root."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
import types

ROOT = Path('pilot-c9i-multiseed/runs')
def read(path):
    return json.loads(path.read_text())
def run(arm, op, seed):
    return ROOT / arm / f'{op}-MEDIUM-s{seed}'
def cells(*items):
    print('| ' + ' | '.join(str(x).replace('|','&#124;').replace('\n','<br>') for x in items) + ' |')
def table(*names):
    cells(*names)
    cells(*['---'] * len(names))
def props(d):
    return sorted(d.glob('p[0-9][0-9][0-9]'))
def counts(seq):
    return ', '.join(f'{k}×{v}' for k,v in Counter(seq).items()) or '0'
def source_module(name):
    path = f'm3_search/{name}.py'
    code = subprocess.check_output(['git','show',f'13f7e9a:./{path}']).decode()
    mod = types.ModuleType('frozen.'+name)
    sys.modules[mod.__name__] = mod
    exec(compile(code,path,'exec'),mod.__dict__)
    return mod
sys.modules['frozen'] = types.ModuleType('frozen')
source_module('keys')
state = source_module('state')
selector = source_module('selector')

print('# M3 v1.2 失败诊断与设计\n\n## 原始数据与计量口径\n')
print('原 AutoDL 上只读复算。下文相对运行路径为 pilot-c9i-multiseed/runs/{A,B,C}/{kernel}-MEDIUM-s{seed}/。p 是逻辑提案，q 是物理 HTTP。新搜索测量用 E 表示，缓存复用不增加 E。最终三档数字取 three-tier/result.json，搜索期与两档 confirmation/result.json 均为其他测量。')
print('\n## GEMM 两个种子的冠军\n')
table('seed/组','首次赢家提案','完整模型 DSL','完整原生动作','三档冠军 ms','相对 1T 配对加速','新 E')
for seed in (11,23):
    for arm in 'ABC':
        d=run(arm,'gemm',seed)
        c=read(d/'confirmation/result.json')
        t=read(d/'three-tier/result.json')
        f=c['selected_folder']
        s=read(d/'summary.json')
        cells(f'{seed}/{arm}',f,read(d/f/'candidate.json')['proposal'],c['selected_schedule'],t['median_ms']['optimized_4t'],round(t['paired_speedup']['optimized_vs_1t'],4),s.get('ledger',s)['E'])
print('\ns11 A 与 C 赢家虽相差一次重复并行，终验 ELF 相同。s23 A 在并行、交换后分块，B 到 p026 只取得前两种动作，C 在重复并行后分块，未含交换。B 两 seed 均有 20 次 rebind_required。相同预算下各臂实际探索的候选不同，重复动作的机器码效应须按 ELF 判断。')
print('\n## GEMM 的 M4 事件、实际 HTTP 与紧随的回复\n')
print('“到达”只计 qNNN.json 的真实请求 user 内容，不用事件文件代替。C 的 evidence header 即使没有事实也会出现，空段排除。相同短文本可以被反复交付。方向按回复 schedule 内出现的操作独立计数，一条可含多种。明细末列为逻辑提案结算结果。')
for seed in (11,23):
    for arm in 'BC':
        d=run(arm,'gemm',seed)
        attempts={}
        gen=[]
        for f in props(d):
            if arm=='B':
                a=read(f/'planner.json')
                for q in range(a['q_prior']+1,a['q_after']+1):
                    attempts[q]=(f.name,a['record']['outcome'])
                if (f/'m4.json').exists() and read(f/'m4.json').get('suffix'):
                    gen.append((f.name,'suffix'))
            else:
                a=read(f/'attempt.json')
                attempts[int(Path(a['response_ref']).stem[1:])]=(f.name,a['status'])
                for k in ('M4_FRONTEND','M4_EVENT'):
                    if k in a['stages']:gen.append((f.name,k))
        print(f'\n### {arm} / s{seed}\n')
        print('触发计数 '+counts(k for _,k in gen)+'。')
        print('产生非空 suffix（B）或归档 frontend/codegen 事件（C）：'+', '.join(f'{p}/{k}' for p,k in gen)+'。')
        table('HTTP → 提案','user 中的实际短文本','该 HTTP 回复的完整 schedule','结算')
        compiler_http=0
        duplicate_only=0
        outcomes=[]
        dirs=[]
        for f in sorted(d.glob('q[0-9][0-9][0-9].json')):
            j=read(f)
            msg=j['request']['messages'][-1]['content']
            if arm=='B' and 'Compiler observation:' not in msg: continue
            if arm=='C':
                msg=msg.partition('Latest M4 evidence\n')[2].partition('\nRecent attempts')[0]
            else:
                msg=msg.rsplit('Compiler observation:',1)[-1].split('\nReturn the next')[0]
            if msg.strip():
                if arm=='B' or 'Compiler observation:' in msg: compiler_http+=1
                else: duplicate_only+=1
            msg=msg.removeprefix('Compiler observation:').strip()
            if not msg:continue
            raw=j.get('response',{}).get('choices',[{}])[0].get('message',{}).get('content','')
            sched=re.findall(r'<schedule>(.*?)</schedule>',raw,re.I|re.S)
            sched=' / '.join(s.strip() for s in sched) or ('STOP' if raw.strip()=='STOP' else '缺完整标签')
            p,res=attempts.get(j['q'],('重试','未结算'))
            dirs.extend(dict.fromkeys(re.findall(r'\.([A-Za-z0-9]+)\(',sched)))
            cells(f'{f.stem} → {p}',msg,sched,res)
            outcomes.append(res)
        print(f'\n非空 HTTP {len(outcomes)}（含编译观察 {compiler_http}，仅树的重复 ELF 通知 {duplicate_only}）；结算 {counts(outcomes)}；回复操作出现次数 {counts(dirs)}。')
print('\nB/s23 p029 的反馈没有后续 HTTP。三个真实带反馈的回复都含分块，但其计算目标和层级与 A 的赢家不同。C 的静态 SIMD/栈计数同时出现于重复、成功、失败响应之前，短文本没有给出性能方向；模型也看到了父调度、失败前缀与全局排行榜。仅能报告相邻关系。')
print('\n## C 的实际选父与同 ELF 惩罚\n')
print('按 controller/history.jsonl 每一步选父前的快照，用冻结提交 13f7e9a 的 choose 重放。K 为结构键，同 K 可有不同节点。0.35 项与重复 ELF 节点的探索折扣是两项独立机制。将线性系数置零时保留探索折扣、临时饱和与其他原配置；只比较同一快照的下一次选择。')
for seed in (11,23):
    d=run('C','gemm',seed)
    attempts=[read(f/'attempt.json') for f in props(d)]
    snaps=[json.loads(l)['snapshot'] for l in (d/'controller/history.jsonl').open()]
    keys=[]; parents=[]; hits=[]; penalties=[]; changed=[]; caches=[]; labels={}
    for i,(s,a) in enumerate(zip(snaps,attempts),1):
        t=state.Tree.from_dict(s['tree'])
        t.skeleton_stats={k:state.SkeletonStats(**v) for k,v in s['tree']['skeleton_stats'].items()}
        t.artifact_hits=s['tree']['artifact_hits']
        cfg=s['config']
        def choose(coef):
            return selector.choose(t,cfg['exploration'],cfg['max_expand'],seed,cfg['max_skeleton_expansions'],cfg['max_skeleton_no_improve'],cfg['budget_limit'],coef)
        n=choose(.35)
        assert n.node_id==a['parent_id'],(seed,i,n.node_id,a['parent_id'])
        parents.append(n.node_id)
        keys.append(labels.setdefault(n.skeleton_key,'K'+str(len(labels))))
        if n.duplicate_hits:penalties.append(f'p{i:03}({n.duplicate_hits})')
        if choose(0).node_id!=n.node_id:changed.append(f'p{i:03}({n.node_id}→{choose(0).node_id})')
        st=a['stages']
        if st.get('CACHE')=='DUPLICATE_ARTIFACT':caches.append(f'p{i:03}')
        if st.get('CACHE')=='DUPLICATE_ARTIFACT' or st.get('COMPILE',{}).get('identical_to_prior'):hits.append(f'p{i:03}')
    switch=lambda seq:sum(a!=b for a,b in zip(seq,seq[1:]))
    print(f'\n### GEMM / s{seed}\n')
    print('p001 起按步排列的父 K：'+' '.join(keys)+'。')
    print(f'\n{len(keys)} 次选父、{len(set(keys))} 个 K（含根）、相邻 K 切换 {switch(keys)} 次、节点切换 {switch(parents)} 次；父 K 次数 {counts(keys)}。K 映射 '+', '.join(f'{v}={k[:12]}' for k,v in labels.items())+'。')
    print(f'\n重复 ELF 缓存 {len(caches)} 次（{", ".join(caches)}）；父 duplicate_hits 加一 {len(hits)} 次（{", ".join(hits)}）；实际获选时已带线性扣分 {len(penalties)} 次（{", ".join(penalties)}）；逐快照单独关闭线性扣分，下一父改变 {len(changed)} 次（{", ".join(changed) or "无"}）。')
print('\n预算稀释可量化为固定 30 HTTP 内的父键切换、缓存复用和未产生新测量的提案。A/s23 有 15 次新 E、C 有 8 次，B 无 UCB 也仅有 3 次。没有“相同模型回复 + 取消切换/惩罚”的完整搜索轨迹，单步重排也不等于完整轨迹，无法据此确定 C 错过 A 的赢家由 UCB 或 M4 造成。')
print('\n## FDTD-2D 两种子三组漏斗\n')
table('seed/组','HTTP 初始化/优化','逻辑步','结算类别（各步互斥）','物理 S/B/V/E','最终赢家')
for seed in (11,23):
    for arm in 'ABC':
        d=run(arm,'fdtd-2d',seed);s=read(d/'summary.json');ps=props(d)
        stages=s.get('physical_search',s)
        cats=s.get('outcomes',s.get('statuses'))
        cells(f'{seed}/{arm}','1/29',len(ps),', '.join(f'{k} {v}' for k,v in cats.items()),'/'.join(str(stages.get(k,0)) for k in 'SBVE'),read(d/'confirmation/result.json')['selected_folder'])
print('\n### s11 A/C 的拦截位置\n')
print('按逐步 planner/attempt 的同口径分解。原生非法指编译器在前缀检查拒绝，无法由拒绝状态断定是哪一条数据依赖。C 的 M4_FRONTEND 是失败后形成的解释，需与调用原生之前的拦截分开。')
table('组/逻辑步','结算','前缀调用数 A / 结算 S C','证据首行')
for arm in 'AC':
    d=run(arm,'fdtd-2d',11)
    for f in props(d):
        if arm=='A':
            a=read(f/'planner.json');rec=a['record'];status=rec['outcome'];detail=rec.get('feedback','').splitlines()[0];n=len(a.get('prefix_calls',[]))
        else:
            a=read(f/'attempt.json');st=a['stages'];status=a['status'];n=a['ledger_delta']['S']
            detail=(st.get('ERROR',{}).get('message') or st.get('BIND',{}).get('reason') or st.get('CACHE') or st.get('MACRO_DIFF',{}).get('reason') or str(a.get('proposal'))).splitlines()[0]
            if st.get('CACHE'):detail+=' source='+str(a['cache_source'])
            if 'M4_FRONTEND' in st:detail+=' [M4_FRONTEND]'
        cells(arm+'/'+f.name,status,n,detail)
print('\nA 的格式错误 3 次及 no_proposal 2 次均需纳入语法/回复失败分析。C 的 7 次解析失败、1 次 NO_OP 与 1 次 STOP 都在原生前结束；已知非法前缀命中而预拦截为 0。相同非法并行前缀仍可再次进入原生。C 的 p020、p028 在编译后复用 p015 的正确性/计时，没有新 E；CONFIRMED 状态不可直接当成新测量。C 的 BIND_FAILED 2 次和 UNKNOWN_BINDING_FAILURE 4 次均有绑定工作；UNKNOWN 不应升级为确定依赖违例。')
print('\n### s11 A p023 与 C p019 的完整调度及三个配对块\n')
d=run('C','fdtd-2d',11)
for arm,n in [('A',23),('C',19)]:
    rec=read(run(arm,'fdtd-2d',11)/f'p{n:03}/candidate.json')
    print(f"\n{arm} p{n:03}：{rec['proposal']} → {rec['canonical']}；搜索中位数 {rec['latency_ms']:.6f} ms；配对加速 {rec['paired_speedup']:.9f}。")
c=read(d/'p019/candidate.json')
rows=[json.loads(l) for l in (d/'p019/times.jsonl').open()]
table('块','先后','基线 ms','候选 ms','基线/候选')
ratios=[]
for i in range(4):
    block=[r for r in rows if r['block']==i]; pair={r['arm']:r['ms'] for r in block}
    r=pair['baseline']/pair['candidate'];cells(i if i else '预热（排除）',' → '.join(x['arm'] for x in block),pair['baseline'],pair['candidate'],f'{r:.9f}')
    if i:ratios.append(r)
m=median(ratios);mad=1.4826*median(abs(r-m) for r in ratios)
assert abs(m-c['paired_speedup'])<1e-10 and abs(mad-c['scaled_MAD'])<1e-10
print(f'\n原 cpilot.py:timing_receipt 计算 |median(bᵢ/cᵢ)−1| ≤ max(0.01, 2×scaled_MAD)。scaled_MAD = 1.4826×median|rᵢ−median(r)| = {mad:.9f}；2×scaled_MAD = {2*mad:.9f}；有效阈值 0.010000000。观测 {m-1:.9f}（约 0.7992%）落入带内，因此 p019 为 VALID、UNCONFIRMED；不得由此回填 reward。5.328178 ms 是回退未调度程序的另一次三档终验中位数，配对计算仅使用同块基线。A p023 与 C p019 改动不同计算、不同循环，没有证据把表现差异归于某一个参数。')
print('\n可复算入口 scripts/audit_v12_diagnosis.py，标准输出仅含诊断章节；读取 qNNN.json、pNNN/{attempt,planner,candidate,m4}.json、controller/history.jsonl、summary.json、confirmation/result.json、three-tier/result.json、p019/times.jsonl 与原 git 对象。')

print("""
## v1.2 策略和使用契约

A 是冻结的 B′ 自然搜索。历史结果中的 B 为 B′+M4，C 为 B′+M4+M3 v1.1。以上所有候选耗时均来自 v1.1 实验窗口。以 A 的最终耗时除以目标臂耗时，GEMM s23 两臂分别约为 0.365×、0.474×。C 两个种子最终建树的合法非根骨架数为 6、8，含根的实际选父键数为 7、9。FDTD s11 的 A/p023 三档终验为 5.070925 ms；C/p019 只有搜索期读数。

| 开关或机制 | 证据及启用条件 | 生效位置 |
| --- | --- | --- |
| 共享配置 | `Config(policy_version="v1.1", m4_mode="auto")` 复现原控制策略；v1.2 使用 `policy_version="v1.2"`。在创建 Controller 时传入 `program=program_json`。配置与特征随 checkpoint 保存。 | controller.py |
| M4 自适应 / 纯 M3 消融 | v1.2 的 auto 只对有私有中间缓冲、先生产后消费且独立循环巢间形成连通 DAG 的程序启用完整反馈。缺失证据、单阶段和有时序环的程序关闭 M4。off 在多阶段 DAG 上也关闭其前后端反馈、静态 hook 和前缀记忆。B′ 系统消息沿用原文。 | program_features.py、controller.py、distiller.py |
| 窄空间 UCB | 确认的语句数 1–2、全树已发现 1–2 个合法非根骨架时，容许同族连续两次选父，再交回全局 UCB；同 ELF 线性扣分减半，探索项折扣从平方根改为四次根。已有节点/骨架预算、饱和及根节点保底仍生效。K 按已发现骨架计，包括已耗尽的分支。零骨架时沿用根探索。 | selector.py |
| 时间循环 | 从共享外层、缓冲读写环及空间差分更新识别时间依赖。对可证明仍指向时间轴的外层并行提前拒绝；变换后按稳定绑定身份再检查。每个独立空间分支的配对分块示例通过冻结 DSL 解析；完整原生合法性仍由已有链路核验。无证明时由原检查处理。 | program_features.py、controller.py、distiller.py |
| 单次配对复测 | 正确性已通过、完整测量键、首轮正收益落在噪声带且实际预算允许时追加一批，另计 E。使用同基线/候选 ELF、同计时锁与独立原始文件。只有复测自身和两批合并的比值中位数都超过各自噪声带才能回传奖励。复测失败或带内保留初始未确认状态。 | paired_retest.py、controller.py |

调用 M3 消融可使用 `Config(policy_version="v1.2", m4_mode="off")`。公共接口通过 `hooks.remeasure(built, first)` 或 `Controller.step(..., remeasure=callback)` 接入原计时器；`native_paired_retest` 封装配对计时、文件隔离和锁。在线调用方应在 GC 前传入相同的计时器、计时锁、基线/候选文件和完整测量键，并将复测归档在本次候选的 paired-retest 子目录。历史 pilot 的启动脚本固定使用旧配置，完整保留。
""")
r = read(Path('reports/m3-v1.2-replay.json'))
print('## 六条真实组合臂轨迹的只读回放\n')
table('轨迹','语句 / 写入阶段','图判定 / M4','复核实测回执','首次测量触发复测','时间轴守卫命中 / 历史分类')
for name,v in r['runs'].items():
    cells(name, f"{v['statements']} / {v['stages']}", v['graph_kind'] + (' / 开' if v['m4_auto'] else ' / 关'),
          v['physical_search_measurements'], ', '.join(x['proposal'] for x in v['tie_breaker']) or '无',
          counts(x['observed_status'] for x in v['temporal_guard_before_binding']))
q = r['selector_counterfactual']['two_families']
print(f"\nGEMM/s23 已归档的两族节点固定、Q 和访问数重置，12 次仅推进访问计数。跨骨架切换 {q['v1.1']['switches']} → {q['v1.2']['switches']}；连续访问同族不同参数节点 {q['v1.1']['parameter_sibling_visits']} → {q['v1.2']['parameter_sibling_visits']}。第三族加入、语句数为 3 或未知的对照，两版本选父序列一致。")
num_measurements = sum(v['physical_search_measurements'] for v in r['runs'].values())
print(f'\n{num_measurements} 次真实独立搜索测量逐块与测量契约及回执核对。3 个候选符合追加一批复测的条件，未观测到第二批；本轮没有新增性能结果。FDTD 两个种子合计命中 19 条已知原生非法提案；历史已测速候选被提前拒收数为 0。新引导会改变模型回复，真实 E/T 与最终性能需配对在线实验检验。')
print('\n复算顺序为 python -B scripts/replay_m3_v12.py > reports/m3-v1.2-replay.json，随后 python -B scripts/audit_v12_diagnosis.py > reports/m3-v1.2-diagnosis-and-design.md。全套测试及冻结核验的原始输出分别见 reports/m3-v1.2-pytest.txt 与 reports/m3-v1.2-freeze-verification.txt。')
