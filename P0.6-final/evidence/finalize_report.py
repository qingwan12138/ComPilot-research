"""Complete the 18-item disposition against the two measured formal trajectories."""
from pathlib import Path
import json,csv,re
from build_report import build
P=Path(__file__).resolve().parents[1]; E=P/'evidence'
def read(f):return json.loads((P/f).read_text())
g=read('evidence/gate.json');p=read('evidence/preflight.json');stop=read('evidence/shutdown.json')
assert g['winner']=='B' and p['parser_valid']==p['verified_rebuilds']==41
assert stop['checks']['gemm']['executed']==3 and stop['checks']['cholesky']['executed']==0
assert not stop['port_open'] and read('evidence/freeze-audit.json')['pass']
doc=build()
intro="""**Gate A 最终结论为 HOLD。** B 通过离线门槛。在 seed 11、每题 T=10 的正式验收中，只有 gemm-LARGE 产生经过原生合法性检查、编译、独立数值验对、交错测速和 GC 的新候选。两题均须成功的条件未达到。模型服务已关闭，P1 保持停机。[离线门控](evidence/gate.json) · [停机与磁盘实测](evidence/shutdown.json)

|B 臂正式闭环|计入预算 T|新候选编译 / 验对 / 测速|进程完整墙钟|终验选中|
|---|---:|---:|---:|---|
|gemm-LARGE|10|3 / 3 / 3|123.0 s|未调度|
|cholesky-LARGE|10|0 / 0 / 0|93.0 s|未调度|

GEMM 的 p001、p002、p009 各完成一次预热与 3 个交错计时块，配对加速比分别为 0.9983×、0.4473×、0.9728×。最终 7 块确认选中未调度；Cholesky 的 5 块确认比较的是未调度基线自身。两次自对照读数均不计入新模型候选。两个进程由独立 watchdog 监督，各运行到 T=10；模型请求合计 23，截断、旧硬件表述和早停尝试均为 0。计时的单线程均落在 CPU 23，两个正式运行 GC 后的临时 .cpp/.o/.so 均为 0。[GEMM 逐候选及计时](formal/P06F-gemm-LARGE-s11) · [Cholesky 逐候选](formal/P06F-cholesky-LARGE-s11) · [GEMM 审计](evidence/gemm-formal-audit.json) · [Cholesky 审计](evidence/cholesky-formal-audit.json) · [进程墙钟](evidence/session-05.json)

Cholesky 收到 11 个提案，其中 1 个全文重复。计入预算的 10 条中，8 条 Tile2D 指向不同计算的兄弟循环，1 条 Interchange 的计算作用范围不一致。这 9 条在 V-G 绑定阶段被拒。另 1 条 Unroll 提交了原生合法性检查，结果为 false。[逐条失效位置及原始回执](evidence/cholesky-formal-diagnostic.md)

六臂离线比较中，B 和 A 的未见原生合法提案分别为 16/48 和 8/48。再按同上下文的两个种子去重后为 15/48 和 7/48，两种口径的差均为 +16.7 个百分点，按上下文聚类的 95% CI 均为 [+4.2, +29.2]。B 的决策合规有效提案 12/48，A 为 0/48。原生合法二元指标对应的上下文级精确 McNemar p=0.109；其终点与提案数的 Bootstrap 不同。在 8 个原 P0 成功上下文 × 2 种子上，B 的合规 Model Retention 为 8/16，R 为 2/16。判定出的异常提前 STOP 与 STOP_UNJUDGED 均为 0；另有 C 的 3 个截断回复含 STOP 字样。[原始分母](evidence/funnel.csv) · [全部配对比较](evidence/paired-contrasts.csv)

C 臂 45/48、D 臂 1/48 个逻辑请求最终截断。C 的 45 个在两次尝试中均未写到约定的 Decision 分隔行。两臂共用同一外层约束，D 增加配对示例。A、B 的最终截断均为 0/48。关于动态循环角色，A 有一条裸操作缺少 compID 而解析失败，C 有一条裸操作落在截断回复里；其余臂在调度块里均未观察到角色标记。没有可比较的已解析 @role 调度，因而无法由此估计角色误绑定率。[截断原文对照](evidence/C-truncation-diagnostic.md) · [角色与重复诊断](evidence/role-stop-examples.csv)

首次 vLLM 启动遇到 IPC 临时路径过长，改用项目短路径后恢复。两次预检未达标的外层约束都保留了回执。正式面板使用显式 xgrammar、禁止后端回退，保留自由多行推理和任意调度正文；C/D 屏蔽绕过语法结束检查的附加 EOS，主 EOS 保留。全部 288 个正式逻辑请求只采样一次面板。统计结果的 JSON 序列化异常仅重算了已归档判定账本；正式闭环在相同配置重新启动的服务上完成。[历次探针回执](interface/probe) · [通过的实机探针](interface/probe-status.json) · [原始面板账本](interface/requests.jsonl)

"""
doc=doc.replace('# GateA-P0.6 复验简报\n','# GateA-P0.6 复验简报\n\n'+intro,1)
meta={
1:('通过，身份、归属、边界与父子核对','[7 类篡改](vg/tamper-tests.json)'),
2:('通过，21 个原生用例、10 个常量轴用例、8 次真实编译执行','[常量轴专项](vg/native-elision-summary.json)'),
3:('通过，47 次 length 重试均复用逻辑 seed','[335 次 HTTP 审计](evidence/transport-audit.json)'),
4:('通过，四种决策的合法与非法边界均已测','[测试日志](evidence/semantics-tests.log)'),
5:('通过，288 个逻辑、335 个 HTTP','[原始收发回执](interface/http)'),
6:('完成，24 个上下文、每题 6 个、2 种子；角色诊断受样本限制','[角色样例](evidence/role-stop-examples.csv)'),
7:('完成，原始分母、精确 McNemar、50,000 次聚类 Bootstrap','[配对统计](evidence/paired-contrasts.csv)'),
8:('通过，41/41 同 DSL、同 canonical、原生合法','[逐条重放](replay/attempt-02/ledger.csv)'),
9:('完成，异常 STOP 0、STOP_UNJUDGED 0，重复独立计数','[重复与 STOP](evidence/role-stop-duplicates.csv)'),
10:('通过，41/41 新编并独立验对，产物哈希匹配历史','[回放复核](replay/回放核验.md)'),
11:('通过，T=10，E=3','[已测速的 GEMM p001](formal/P06F-gemm-LARGE-s11/p001/candidate.json)'),
12:('未通过，T=10，E=0','[拒绝原因](evidence/cholesky-formal-diagnostic.md)'),
13:('部分通过，仅 GEMM 有新候选完成验对与交错测速','[GEMM 审计](evidence/gemm-formal-audit.json) · [Cholesky 审计](evidence/cholesky-formal-audit.json)'),
14:('通过，4 线程与指定核组冻结','[冻结核对](evidence/freeze-audit.json)'),
15:('通过，编译器、模型 4 个权重分片及各臂提示哈希复核','[栈与模型](evidence/frozen-stack.sha256)'),
16:('通过，以冻结 QA 与产物哈希复核 24/24、15/15','[冻结审计](evidence/freeze-audit.json)'),
17:('完成，真实 E/T 3/20，三档条件预算','[三档计划](resource_plan.md)'),
18:('通过，StaticOnly 冻结，perf 不可用','[冻结配置](../P0.5/config/review.yaml)')}
found=[]
for n,(label,link) in meta.items():
 pat=r'(?m)^(\| '+f'{n:02}'+r' [^|]+\|) [^|]+ \| (.*) \|$'
 doc,c=re.subn(pat,lambda m:m[1]+' '+label+' | '+link+' · '+m[2]+' |',doc);assert c==1,n
(P/'GateA-P0.6_复验简报.md').write_text(doc)
