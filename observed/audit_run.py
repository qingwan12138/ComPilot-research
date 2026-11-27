import json,csv,statistics,collections,hashlib,os
from pathlib import Path
root=Path.cwd();a=root/'analyses/P0'
events=[];outcomes=collections.Counter();reasons=collections.Counter();byrun=collections.defaultdict(collections.Counter);bad=[];api_errors=[]
def get(p):return json.loads(p.read_text())
for d in sorted((root/'runs').glob('P0-*')):
 cp=get(d/'checkpoint.json')
 allc=sorted(d.glob('p*/candidate.json'))
 for f in allc:
  c=get(f);m=f.parent/'measure.json';outcomes[c['outcome']]+=1;byrun[d.name][c['outcome']]+=1
  if c['outcome'] in ['invalid','illegal','crash','invalid_numeric']:
   reasons[c.get('feedback','')]+=1
  if c.get('E'):
   assert m.exists() and get(m)['status']=='VALID' and c['V']==1 and c['B']==1
   lib=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/objects')/c['object']
   assert hashlib.sha256(lib.read_bytes()).hexdigest()==c['object']
  if c['outcome'] in ['invalid_numeric','crash']:
   bad.append((f,c))
 for p in sorted(d.glob('q*.json')):
  q=get(p)
  if q.get('status')!=200 or 'error' in q:api_errors.append((p,q.get('status'),q.get('error')))
 assert cp['T']==sum(get(f)['T'] for f in allc)
parts=['# 正确性、失败与证据边界','','## 候选判定','',str(dict(outcomes)),'','每个获准测速的已提交候选均保留原生对象哈希与 2 次同输入调用；验证器检查所有声明输入/输出和有限值。分解与 stencil 有额外检查。重复运行一致性属于有限样本检查。解析/结构拒绝项含无法构造下一棵树的前缀，不能从这个类别单独推算数学依赖非法率。候选全集和失败分母见每个 p*/candidate.json。','', '|run|合法且验对测速|解析/构造拒绝|原生拒绝|崩溃|数值失败/未知|无提案|重复|STOP|','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
for d,c in byrun.items():parts.append('|'+d+'|'+'|'.join(str(c[k]) for k in ['ran','invalid','illegal','crash','invalid_numeric','no_proposal','duplicate','stop'])+'|')
parts+=['','## 崩溃与服务错误','']
for f,c in bad:parts.append('- '+str(f.relative_to(root))+'，'+c['outcome']+'，'+(c.get('exception','').splitlines()[-1][-100:] if c.get('exception') else c.get('feedback','')))
parts.append(f'\nHTTP 非成功记录 {len(api_errors)}；明细 {[(str(p.relative_to(root)),s,e) for p,s,e in api_errors]}。较常见的原始拒绝原因如下。\n')
for x,n in reasons.most_common(8):parts.append(f'- {n} 次 · {x[:150]}')
parts+=['','## 适用范围','','24 行工作集是 kernel 声明缓冲区逻辑字节数；复杂依赖的 6 行 tile 缺少指定骨架，保留 UNKNOWN。24 个未调度实例均实际执行；独立数值验对覆盖四个闭环 MEDIUM 实例。其余 20 个实例只有执行证据，进入正式性能反馈前仍需逐实例独立验对。六个留出题只核查了 generator 与参考源码存在性。','', '计数器无权限，无法估算采集开销、multiplex 比例和实测 cache 驻留。当前 LARGE 集没有按容量保证溢出 LLC 的实例。8 个闭环仅为工程与吞吐样本；其正确率不外推至全矩阵。多项模式的验证 seed 固定可重放，模型 epoch 与 GPU 采样轨迹不保证位级确定性。','', '逐题原始错误包括旧 Tiramisu 与 TiraLibCpp 的编译接口不兼容、尚未安装时八次 setup 失败、最初未启用 auto-scheduler 而缺少库构建 target、perf 事件访问被拒。获取依赖时曾遇到 GitHub 直接连接超时和 Halide API 下载 403；随后使用固定源码存档、上游发布包或镜像，并核验实际构建及权重身份。']
(root/'missing_evidence.md').write_text('\n'.join(parts)+'\n')
