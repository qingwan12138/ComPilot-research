from pathlib import Path
import csv,json,sys
from scenario_cost import stages, old
P=Path(__file__).resolve().parents[1];R=P.parent;D=P/'resources';D05=R/'P0.5/resources'
def read(f):return list(csv.DictReader(f.open()))
def csvout(p,rr):
 with p.open('w',newline='') as out:
  w=csv.DictWriter(out,fieldnames=list(rr[0]));w.writeheader();w.writerows(rr)
def main():
 inputs=read(D05/'measured-inputs.csv'); assert len(inputs)==24
 d={(r['kernel'],r['size']):{k:float(r[k]) for k in ('k','p90k','wall','p90wall','verify')} for r in inputs}
 conf=json.loads((D05/'resource-settings.json').read_text()); logical=[json.loads(x) for x in (P/'interface/requests.jsonl').read_text().splitlines()]
 events=[]
 for f in (P/'interface/http').glob('*.json'):
  e=json.loads(f.read_text())
  if 'started_unix' in e and 'seconds' in e:events.append(e)
 assert len(logical)==288 and len(events)>=288
 window=max(e['started_unix']+e['seconds'] for e in events)-min(e['started_unix'] for e in events)
 qps=len(events)/window; lps=len(logical)/window
 gate=json.loads((P/'evidence/gate.json').read_text())
 ss=[json.loads(f.read_text()) for f in (P/'formal').glob('*/summary.json')]
 Etotal=sum(s['E'] for s in ss);Ttotal=sum(s['T'] for s in ss)
 winner=gate['winner']
 funnel=read(P/'evidence/funnel.csv')
 ref=next(x for x in funnel if x['arm']==(winner or 'A'))
 proxy=int(ref['effective_n'])/48
 calibration=Etotal/Ttotal if Ttotal else proxy
 records=[]
 scenarios=[('pressure',.10,.20),('realistic',.20,.35),('optimistic',.50,.70),('observed_or_proxy',calibration,calibration)]
 for tag,lo,hi in scenarios:
  for stage,groups in old.stages.items():
   for high,rate in [(False,lo),(True,hi)]:
    throughput=lps*(.6 if high else .9)
    value=stages(groups,high,d,conf['shared_input_bytes'],throughput,rate)
    records.append(dict(scenario=tag,stage=stage,side='hi' if high else 'lo',**value))
 csvout(D/'stage-estimates.csv',records)
 lines=['# P0.6 三档资源计划','','按 P0.5 已通过的四核绑核、输入缓存、独立验对、配对测速、分级终验与 Top-3 GC 计算。所有时长均为同机端到端排期情景，包含研究根盘与数据盘的分别增量。','',f'本轮接口试验用 {len(logical)} 个逻辑请求、{len(events)} 个 HTTP 尝试；并发服务观测窗口 {window:.1f} s，即 {lps:.3f} 个逻辑请求/s（{qps:.3f} HTTP/s）。以观测逻辑吞吐的 90%/60% 计服务余量；N/C 16 次校准已计入 P1 全量。P2-M2 离线实例化以 A 计费，不消耗在线模型吞吐。','']
 if Ttotal:lines+=[f'两条正式轨迹实际 E/T 合计 {Etotal}/{Ttotal}={calibration:.1%}。该小样本校准行同时列在 CSV，两端仍分别使用常规/保守成本。']
 else:lines+=[f'门控未通过，本轮没有新闭环 E/T 可观测。A 的去重有效原生提案率 {int(ref["effective_n"])}/48={proxy:.1%} 按逻辑请求计；仅作为 CSV 中独立敏感性行的代入值。它未经过数值验对或测速，不能作为实测执行率。三档中的 20%–35% 保留为条件规划假设。']
 lines+=['','|阶段|压力 10%–20% h|现实 20%–35% h|乐观 50%–70% h|数据盘新增 GiB|系统盘新增 GiB|','|---|---:|---:|---:|---:|---:|']
 for stage in ['P1 Batch 1','P1 full','P2-M2 3000 A','P3 T30','P3 total k=2','P3 total k=3','P3 total k=4']:
  def span(tag,field):
   v=[r[field] for r in records if r['scenario']==tag and r['stage']==stage];return '–'.join(f'{q:.2f}' for q in v)
  lines.append('|'+stage+'|'+ '|'.join([span(t,'elapsed_h') for t in ['pressure','realistic','optimistic']]+[span('realistic','data_peak_gib'),span('realistic','root_peak_gib')])+'|')
 lines+=['','有效执行率上升会让更多候选进入独占验对/性能执行槽，因此固定 T 的乐观有效率可对应更长墙钟。固定的 P2 2,720–3,200 A 与 P3 各长程子集均在完整 CSV 单列。输入文件、Top-3 上限和证据暂存按 run/T/A 保留，峰值预算对通过率不敏感；已存在的共享输入只计一份。数据盘保留 3 GiB。独立参考耗时、缓存与不同规模测量来自冻结 P0.5 的 24 项实测。阶段规模、并发度和高低侧硬件成本与 P0.5 相同。','', '[逐阶段和实测点敏感性](resources/stage-estimates.csv) · [冻结输入](../P0.5/resources/measured-inputs.csv)']
 lines+=['','## 本轮离线观测','','每臂均为 48 个逻辑请求。第一列分子按该历史上下文截至提议时的已见集合去重，第二列再将同一上下文两个种子给出的相同新 AST 合为一项。第三列还要求显式决策满足该臂的契约。','', '|臂|原生合法未见 / 48|种子间也去重 / 48|符合决策契约 / 48|','|---|---:|---:|---:|']
 for row in funnel:
  lines.append(f"|{row['arm']}|{row['novel_native_n']}/48|{row['novel_unique_n']}/48|{row['effective_n']}/48|")
 lines+=['','预算中的有效执行率以编译、独立数值验对及真实测速全部完成为准。上表止于原生合法性。']
 (P/'resource_plan.md').write_text('\n'.join(lines)+'\n')
 (D/'calibration.json').write_text(json.dumps(dict(logical=len(logical),http=len(events),elapsed_s=window,logical_ps=lps,http_ps=qps,e_over_t=calibration if Ttotal else None,proxy=proxy,winner=winner),indent=2))
if __name__=='__main__':main()
