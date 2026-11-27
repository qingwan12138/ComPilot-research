"""Estimate elapsed (one machine, exclusive verification/timing slot) and storage from observed P0.5 inputs."""
from pathlib import Path
import csv, sys, json, statistics, importlib.util
D=Path(__file__).resolve().parent
P=D.parent
R=P.parent
spec=importlib.util.spec_from_file_location('original_stage_mix',R/'GateA-followup/resource/estimate.py')
old=importlib.util.module_from_spec(spec); sys.modules[spec.name]=old;spec.loader.exec_module(old)
def read(file):
 with file.open(encoding='utf-8-sig') as fp:return list(csv.DictReader(fp))
def fmt(x):return f'{x:.2f}'
def blocks(seconds,high):
 if seconds>1:return 7 if high else 5
 if seconds<.1:return 40 if high else 11
 return 11 if high else 7
def stages(groups,high,actual,cache_bytes,throughput):
 rate=.70 if high else .50
 slow=2 if high else 1.25
 multiplier=1.40 if high else 1.08
 retained=meta=cpu=gpu=slot=confirm=objects_count=warm_count=0
 for g in groups:
  mapping=g.mix=='map'
  r=g.runs; n=g.units; init_count=r+(30 if mapping else 0)
  executed=n*rate;built=executed*(1.10 if high else 42/41)
  width=4 if high else 2
  if g.mix in ('main8','long4'):width=min(4,width+1)
  # Tuple carries an instance key through the same inclusion rules & wall-time ordering as Gate A.
  mix=old.mixture({key:(key,row['p90wall' if high else 'wall']) for key,row in actual.items()},g.mix,high)
  for weight,key,_ in mix:
   row=actual[key]; k=row['p90k' if high else 'k'];base=row['p90wall' if high else 'wall']
   cost=max(0,base-k)+slow*k
   vb=row['verify']*multiplier
   vc=vb+2*(slow-1)*k
   # One warmup and 3 measured; stress budgets second warmup and candidate retries.
   reps=(12 if high else 4) if g.mix=='cal' else (5 if high else 4)
   base_reps=16 if g.mix=='cal' else (5 if high else 4)
   # Every measured and warmup candidate process is paired with its own fresh base process.
   paired=reps
   search=executed*(vc+reps*cost+paired*base)+(built-executed)*vc+init_count*(vb+base_reps*base)
   confirmation=r*(vb+(width-1)*vc+blocks(row['k'],high)*(base+(width-1)*cost))
   slot+=weight*search;confirm+=weight*confirmation
  events=(0 if mapping else (r+(2 if high else 1.56)*n))
  gpu+=events/throughput
  cpu+= (init_count*(32 if high else 24)+(built+init_count)*(4.3 if high else 2.15)+n*(2 if high else .60)+r*width*(4 if high else 2))/(2 if high else 4)
  # Up to three content-addressed retained winners per run, plus evidence and possible FS overhead.
  retained+=init_count*3*(256 if high else 144)*1024
  meta+=n*(256 if high else 64)*1024
  objects_count+=init_count*3;warm_count+=init_count
 margin=1.25 if high else 1.10
 startup=(2 if len(groups)>1 else 1)*((.25 if high else .10) if groups[0].mix=='map' else (.50 if high else .25))
 peak=retained/2**30+cache_bytes/2**30+(.90 if high else .35)
 root_peak=meta/2**30+(.25 if high else .125)
 return dict(rate=rate,units=sum(g.units for g in groups),runs=sum(g.runs for g in groups),elapsed_h=margin*(slot+confirm+gpu+cpu)/3600+startup,search_h=slot/3600,confirmation_h=confirm/3600,service_h=gpu/3600,cpu_budget_h=cpu/3600,data_peak_gib=peak,root_peak_gib=root_peak,shared_input_gib=cache_bytes/2**30,winners_gib=retained/2**30,root_evidence_gib=meta/2**30)
def main():
 raw=read(D/'measured-inputs.csv')
 data={(x['kernel'],x['size']):{k:float(x[k]) for k in ['k','p90k','wall','p90wall','verify']} for x in raw}
 assert len(raw)==len(data)==24
 conf=json.loads((D/'resource-settings.json').read_text())
 results=[]
 for name,groups in old.stages.items():
  for high in [False,True]:
   results.append(dict(stage=name,**stages(groups,high,data,conf['shared_input_bytes'],conf['requests_per_s_stress' if high else 'requests_per_s_plan'])))
 with (D/'scenario-budget.csv').open('w',newline='') as fp:
  w=csv.DictWriter(fp,fieldnames=list(results[0]));w.writeheader();w.writerows(results)
 md=['# P0.5 单机资源计划','','以 24 个实例的独立 verifier 实测进程时间、每尺寸 1 次预热与 3 次完整新进程、共享输入实占推算的 12 套储备估算。低侧取三次中位，高侧用三次最大值，CSV 中 p90k/p90wall 仅为沿用的字段名。机时按同机最多 8 个驱动、单一独占验对和测速槽折算。P1 Batch 1 纳入 P1 全量，P3 主矩阵纳入各长程合计。P2 的 A 是离线尝试。','','|阶段|预算数|墙钟 h（50%–70%）|数据盘峰值增量 GiB|系统盘峰值增量 GiB|','|---|---:|---:|---:|---:|']
 for low,high in zip(results[::2],results[1::2]):
  md.append('|'+low['stage']+'|'+str(low['units'])+'|'+ '–'.join(fmt(x['elapsed_h']) for x in [low,high])+'|'+'–'.join(fmt(x['data_peak_gib']) for x in [low,high])+'|'+'–'.join(fmt(x['root_peak_gib']) for x in [low,high])+'|')
 md+=['','低侧和压力侧同时改变有效执行率、候选相对基线慢化（1.25/2 倍）、资源并发、复测次数与 LARGE 混合比例。墙钟包含服务、构建、验对、块间启动和终验，另加 10%/25% 调度余量；不含人工审核及后续模块开发。候选验证以未调度验证墙钟乘 1.08/1.40 并计双次候选运行的增量。搜索预留每候选 1 预热 + 3 正式读数；压力侧预算为 5 个或 N/C 上界 12 个进程。每个候选预热和正式读数均配一份同 run 未调度新进程，两个情景均计完整配对。N/C 16 个 T30 均在 P1 的 5,430 T 内。按基线核内中位时间选终验预算，慢核 5–7、中段 7–11、短核 11–24，压力侧允许短核在接近噪声时达到 40。配置预算低侧每组 2 个比较对象，压力侧 4 个；P3 低侧以 3 个比较对象计。P1 的长程独立初始化，P3 T30 和 T75 分别计。P2-M2 的骨架/重放设置及最终重验另外计费。','',f'服务吞吐以 {conf["requests_per_s_plan"]:.2f}/{conf["requests_per_s_stress"]:.2f} 个请求/秒预留，供预算使用。历史 P0 的批处理为 1.06 个请求/秒，这里下调以容纳更长上下文和 token 上限。不同阶段实际 prompt 长度、验证成本和机器并发可能改变耗时。','',f'表内数据盘增量包含一份共享输入 {conf["shared_input_bytes"]/2**30:.3f} GiB（1 套固定计时、1 套独立验收、5 套搜索及 5 套终验，按协议种子跨 run 复用；实际按 XFS 已分配块及每核已观测最大分配外推；每新增一套两核输入约 0.060 GiB 逻辑大小，物理块占用可能更大）、每个 run 最多 3 个哈希二进制（每份 144/256 KiB）和并发编译/服务器缓存 0.35/0.90 GiB。表按最初 20.02 GiB 余量起算，之后从已经包含输入的磁盘读数起算须扣除重复的共享输入。保留 3 GiB 数据盘保护线。根盘按每 T/A 64/256 KiB 的原始记录、压缩日志和共享临时开销 0.125/0.25 GiB 单列。后台模型、已安装依赖为已有占用。','', '原始读数与复算见 [measured-inputs.csv](resources/measured-inputs.csv)、[scenario-budget.csv](resources/scenario-budget.csv) 和 [estimate.py](resources/estimate.py)。']
 (P/'resource_plan.md').write_text('\n'.join(md)+'\n')
if __name__=='__main__':main()
