from pathlib import Path
import csv,json
P=Path(__file__).resolve().parents[1];E=P/'evidence'
def read(p):return json.loads((P/p).read_text())
def csvs(p):return list(csv.DictReader((P/p).open()))
def link(y):return f'[{y}]({y})'
def md(h,rows):
 out=['|'+'|'.join(h)+'|','|'+'|'.join('---' for _ in h)+'|']
 return '\n'.join(out+['|'+'|'.join(map(str,row))+'|' for row in rows])
def best(b):return f"{b.get('proposal',b.get('folder'))} · {b['candidate_ms']:.2f} / {b['paired_base_ms']:.2f} ms · {b['paired_speedup']:.3f}×" if b else '无'
def main():
 ss=read('evidence/formal-metrics.json'); assert len(ss)==4 and all(s['T']==10 for s in ss)
 grid={(s['arm'],s['kernel']):s for s in ss}
 order=[grid[a,k] for k in ('gemm','cholesky') for a in ('B','Bprime')]
 lab=lambda a:'B′' if a=='Bprime' else a
 arms=csvs('interface/funnel.csv');pairs=csvs('interface/paired-contrasts.csv')
 rows=csvs('evidence/formal-proposals.csv')
 frozen=read('evidence/frozen-after.json');final=read('evidence/shutdown.json')
 assert frozen['unchanged'] and not final['port_open'] and final['watchdog_stops']==0
 fixture=read('scope/attempt-01/results.json');assert sum(r['valid'] for r in fixture)==2
 totals=sum(s['E'] for s in ss);unique=sum(s['unique_nonbaseline_binaries'] for s in ss)
 parts=['# GateA-P0.6.1 复验简报','**Gate A 维持 HOLD，等待人工裁决。** 四条 seed 11 轨迹均到 T=10。共 '+str(totals)+' 个模型候选完成编译、独立数值验对和交错测速，各轨迹内去重后共有 '+str(unique)+' 个与本轨迹未调度基线动态库哈希不同的产物（按轨迹求和）。模型服务已关闭，P1 未启动。', '## 正式闭环']
 show=[]
 for s in order:
  dd=s['derived']; label=(f"{s['explicit_correct']}/{s['explicit_assessable']}，未判定 {s['P']-s['explicit_assessable']}" if s['arm']=='B' else ' / '.join(str(dd.get(k,0)) for k in ['NEW_SKELETON','STRUCTURAL_MUTATE','TUNE_PARAMETERS','STOP']))
  show.append([lab(s['arm']),s['kernel'],str(s['P'])+'/10',label,f"{s['full_bound']}/{s['bind_attempted']}",f"{s['native_legal']}/{s['full_bound']}" if s['full_bound'] else '0/0',s['decision_invalid'],s['rebind_required'],f"{s['B']}/{s['V']}/{s['E']}",s['unique_nonbaseline_binaries'],s['identical_to_baseline']])
 parts+=[md(['臂','LARGE 题','提议 P / T','B 显式正确/可判；B′ 推导分布¹','完整绑定/尝试绑定','原生合法/完整绑定','decision_invalid','rebind_required','编译/验对/实测','唯一非基线 .so','同基线 .so'],show),'¹ B 的无法判定包含格式、去重、原生/绑定失败等未完成标签检验的提议。B′ 依次为 NEW_SKELETON / STRUCTURAL_MUTATE / TUNE_PARAMETERS / STOP。显式 STOP 按冻结的最小预算策略处理。原生判断采用完整动作序列的口径；在末步获原生否决时绑定已完成，在前缀即停止时单列在逐条表。0/0 表示没有可评估分母。', '同一候选的编译、验对、交错实测只计一次。计入实测的 .so 以数值验证器实际加载的 SHA-256 为准；不同 DSL 可能产生相同机器产物。旧 P0.6 的 GEMM 3 个实测候选中恰有 2 个 .so 与基线完全相同，只有 1 个唯一非基线 .so。旧轨迹保留原值并另行审计。[历史机器产物对账](evidence/binaries/P06-historical.json) · [新轨迹逐候选哈希](evidence/binaries/P061.json) · [逐提案诊断](evidence/formal-proposals.csv)']
 table=[]
 jobs={Path(j['out']).name:j for j in read('evidence/four-runs.json')}
 for s in order:
  j=jobs[s['run']]; z=s['confirmation']
  table.append([lab(s['arm']),s['kernel'],best(s['best']),best(s['best_nonbaseline']),best(z),z['blocks'],round(j['end']-j['start'],1),len(s['temp_survivors'])])
 parts += [md(['臂','LARGE 题','搜索最佳 · 候选/基线 · 配对加速','最佳非基线产物','最终确认 · 候选/基线 · 配对加速','交错终验块','进程墙钟 s','GC 残留'],table),'搜索最佳按各自 run 内最大配对加速比选出。候选与基线列分别给出各自中位延迟，加速比采用逐块比值的中位数。按候选原始延迟最小选出的结果另存于 formal-metrics.json 的 minimum_raw_median。终验若选中 unscheduled，速度比为基线自对照。各轨迹均由独立 watchdog 监控；按两个工作负载相反的臂顺序串行测量。', ' · '.join(link('formal/'+s['run']+'/confirmation/result.json') for s in order),'## 纯 B′ 与冻结历史臂的 2×2 对照']
 frows=[]
 for r in arms:
  frows.append([lab(r['arm']),r['examples'],r['model_declares'],f"{r['complete']}/48",f"{r['parsed']}/{r['complete']}",f"{r['bound']}/{r['parsed']}",f"{r['legal']}/{r['bound']}",f"{r['novel_legal']}/48",f"{r['effective']}/48",f"{r['effective_unique']}/48"])
 parts+=[md(['臂','配对示例','强制声明','完整/请求','解析/完整','绑定/解析','原生合法/绑定','历史未见合法/请求','本臂契约有效/请求','再合并同上下文两种子的相同 AST'],frows),'本轮只新增 B′ 的 48 次离线请求。24 个历史上下文、配对种子 11/23 以及每条请求的模型版本、硬件与采样配置均已核验。离线请求未增加作用域提示，判断止于原生合法性。A/B/R′ 的回执来自冻结 P0.6。原六臂混合调度客户端峰值并发 12，本轮 B′ 按历史 B 的相对顺序串行发送；历史时段和批处理差异限制因果解释。[提示词最小差异](interface/B-Bprime.diff) · [逐条传输核对](interface/transport-audit.json)']
 comp=[]
 for r in pairs:
  if r['arm']=='Bprime' and r['reference'] in ('B',"R'") and r['metric'] in ('legal','novel_legal','effective'):
   comp.append(['B′ − '+r['reference'],{'legal':'原生合法','novel_legal':'未见原生合法','effective':'本臂契约有效'}[r['metric']],f"{float(r['delta_pp']):+.2f}",f"[{float(r['ci95_lo_pp']):+.2f}, {float(r['ci95_hi_pp']):+.2f}]",r['context_10']+'/'+r['context_01'],f"{float(r['context_exact_mcnemar_p']):.3f}"])
 parts += [md(['比较','终点','差值 pp','配对 95% CI，pp','上下文不一致对 10/01','精确 McNemar p'],comp),'Bootstrap 以同一上下文及其两个种子为单位，按工作负载分层重采样 50,000 次。McNemar 比较每个上下文两种子中至少一次成功的二元结果。B′ 相对 B 的原生合法数均为 16/48；决策契约有效数从 12/48 到 15/48，差异区间跨零。B′ 在原 P0 成功上下文上的有效保留为 7/16，B 为 8/16；另有一次提前 STOP 存在合法未见后续动作见证。', '[完整漏斗和分母](interface/funnel.csv) · [按契约分母](interface/contract-denominators.csv) · [所有配对统计](interface/paired-contrasts.csv) · [探索性因子主效应和交互](interface/factorial-exploratory.csv) · [B′ 推导分布](interface/decision-audit.json)','## 代码修正与 Cholesky 正例','B 对无活动骨架却声明 TUNE 或 MUTATE 的提案先归入 decision_invalid，再对可继续的动作做绑定及结构一致性检查。B′ 保留自发表述，决策取自绑定后的计划与当前骨架；没有数值或结构变化的重复不算调参。这里的决策一致性描述 AST，与 .so 级去重独立。[实现](semantics.py) · [正负边界单测](formal/unit-tests.log)','作用域生成器遍历真实 TiraLib 初始循环树，对各节点列出层级、身份、父节点、共享 compID 与兄弟分支。两个正式臂收到同一题目的同一个摘要。Cholesky LARGE 的两个正例 comp02.Unroll(L2,4)（A_sub）和 comp03.Unroll(L1,4)（A_diag）在 V-G 绑定、原生合法性、新编译和独立数值验对四步全部通过，属于人工单测。另保存了原生非法的分块例及跨兄弟节点的拒绝例。两例证明这两类分支动作可通过；不能据此推断所有合法动作都可绑定。[原生及验对结论](scope/attempt-01/results.json) · [通用生成器](scope/scope_summary.py) · [分支树测试](scope/test_scope.log) · [各开发实例摘要](scope/coverage)','## 环境、资源与停机','四条轨迹实测 E/T 为 '+f'{totals}/40={totals/40:.1%}。当前中央规划值约 15%，观察样本仅含两个 LARGE 算子、一个种子。压力 10%–20%，现实初估中央 15%（5%–30% 宽区间），乐观 20%–35%，理想上界 50%–70%；排期及系统/数据盘峰值见[四档资源计划](resource_plan.md)。',f"已对 {frozen['files']} 个原有文件做前后哈希复核。正式请求共 {sum(s['HTTP'] for s in ss)} 次 HTTP，length {sum(s['http_length'] for s in ss)} 次，旧硬件关键词命中 {sum(s['old_hardware_mentions'] for s in ss)} 次；离线 B′ 无重试。模型服务退出、端口 17604 已关闭。[冻结核查](evidence/frozen-after.json) · [正式审计](evidence/formal-metrics.json) · [停机实测](evidence/shutdown.json)"]
 parts[2:2]=['GEMM 的 B 臂 p003 将 L0 并行化，独立验对后以 7 个终验块测得 182.45 ms，对应配对基线 670.27 ms、加速 3.676×。B′ 在 GEMM 搜索中得分最高的 p001 是与基线机器码字节相同的 Fuse；最终基线自对照 0.999×。两个 Cholesky 模型轨迹均为 E=0。B 有 6 条在绑定前被归为 decision_invalid；B′ 有 8 条 rebind_required。下表列出无输入分母和未能判定之处。']
 parts+=[ '## 初始树覆盖复核','全部 12 个算子 × 两种规模均生成了摘要，共 136 个迭代器节点、28 处分叉。覆盖核对发现 Durbin 两种规模有 3 个未公开 compID 的原生计算（alpha_0、beta_0、y_0）。通用生成器为这些计算保留原生名称并标注不可作为 DSL 目标。其余 22 个实例的新旧摘要逐字节相同；已对四条正式轨迹的 61 份 HTTP 回执逐一复核，注入的摘要与覆盖版输出一致。原生成器保留在 scope_summary_v1.py，兼容修正发生在四条轨迹结束之后。[24 个实例索引](scope/coverage/index.csv) · [节点归属审计](scope/coverage/audit.json) · [正式请求摘要对照](scope/coverage/formal-http-audit.json)' ]
 (P/'GateA-P0.6.1_复验简报.md').write_text('\n\n'.join(parts)+'\n')
if __name__=='__main__':main()
