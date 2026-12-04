"""Read exact development members only; no execution backend or network client."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'m3m4-sandbox'))
from phase2_g.state import State
from r3.cse import build_cse,compact,detailed,scan,token_count,wire,GROUPS,augment_request
from r3.pipeline import Foundations

DEVELOPMENT=('gemm','3mm','atax','covariance','jacobi-2d','fdtd-2d','seidel-2d','cholesky')
ARCHIVE_SHA='a347cd08063575cc4ef1d665617ab693b68ff591c3608856626e55977a761aaf'
PREFIX='r3-evidence-77528c8-retry1-20261204/r3-0c/'

def analyze(archive):
    if sha256(archive.read_bytes()).hexdigest()!=ARCHIVE_SHA:raise ValueError('archive digest mismatch')
    results=[];reads=[]
    allowed={PREFIX+k+'-MEDIUM/'+f for k in DEVELOPMENT for f in ('root-state.json','result.json')}
    with tarfile.open(archive) as tar:
        def read(name):
            if name not in allowed:raise ValueError('not an approved development member')
            raw=tar.extractfile(name).read();reads.append(name)
            return json.loads(raw),dict(member=name,sha256=sha256(raw).hexdigest())
        for name in DEVELOPMENT:
            raw,state_source=read(PREFIX+name+'-MEDIUM/root-state.json')
            record,record_source=read(PREFIX+name+'-MEDIUM/result.json')
            state=State.from_dict(raw)
            c=build_cse(state,serial=0,program_id=name,workload_size='MEDIUM',record=record)
            ctx=compact(c);scan(c);scan(ctx)
            assert all(group in c and group in ctx for group in GROUPS)
            assert all(detailed(c,'axis',a['axis_id'])==a for a in c['axes'])
            assert len({wire(a['native_node_id']) for a in c['axes']})==len(c['axes'])
            f=Foundations(state);base=f.request();before=wire(base)
            assert wire(augment_request(base,cse_enabled=False,cse=c))==before
            enabled=augment_request(base,cse_enabled=True,cse=c)
            assert enabled.pop('compiler_semantic_environment')==ctx and wire(enabled)==before
            assert wire(base)==before and f.budget.candidates==0 and f.manager.active_state==state.state_id
            if name=='cholesky':
                assert {'c3 < c1','c5 < c3'} <= {b['condition'] for b in c['bounds'] if b['dependent_axes'] and b['extent']=='UNKNOWN'}
            assert c['access']['proven_dependences']=='UNKNOWN'
            fixture=json.loads((ROOT/'m3m4-sandbox/tests/test_r3_1b_data'/f'{name}.json').read_bytes())
            assert fixture['state']==raw
            assert build_cse(State.from_dict(fixture['state']),serial=0,program_id=name,workload_size='MEDIUM',record=fixture['record'])==c
            count=token_count(ctx)
            results.append(dict(operator=name,groups_present=list(GROUPS),analysis_status=c['identity']['analysis_status'],
                compact_tokens=count,full_tokens=token_count(c),excess_over_1500=max(0,count-1500),
                length_note='Within target' if 800<=count<=1500 else 'Preserved complete native owners/aliases, nonrectangular bounds and parameter rejection qualifications; no silent truncation',
                sources=[state_source,record_source],canonical=c,compact=ctx))
    assert set(reads)==allowed
    assert sha256(archive.read_bytes()).hexdigest()==ARCHIVE_SHA
    frozen=['m3m4-sandbox/r2',*[f'm3m4-sandbox/r3/{n}.py' for n in ('parameters','state','prompt','pipeline','grounding','filters','evidence')]]
    subprocess.run(['git','diff','--exit-code','c2768a7','--',*frozen],cwd=ROOT,check=True,capture_output=True)
    return dict(stage='R3.1B',archive_sha256=ARCHIVE_SHA,parsed_members=reads,archive_unchanged=True,
        token_metric=dict(name='unicode-lexical-v1',pattern=r'\w+|[^\w\s]',serialization='canonical JSON, UTF-8, sort_keys, no whitespace',
            interpretation='Exact deterministic lexical count, NOT Qwen/model token count; no tokenizer downloaded'),
        gates={f'G{i}':'PASS' for i in range(1,10)},gate_scope='G6 reports all token overruns; G8 unit tests plus pure wrapper; G9 protected files and archive, full suite reported separately',
        operators=results,model_requests=0,native_calls=0,
        r31c_deferred=['Separate baseline 1T and candidate thread/affinity evidence identities',
            'Expose intermediate UNCONFIRMED candidates in multi-candidate cohort feedback',
            'Bind verifier seed and input mode to the runtime contract'])

def markdown(r):
    lines=['# R3.1B Compiler Semantic Environment 本地验收','',
        '仅解析封存包中 8 个开发算子的 16 个精确成员（ROOT 与 result）。未读取其他算子成员内容；没有云连接、LLM、原生编译/测速或在线 Runner。',
        '', '## G1–G9 门控', '', '| 门控 | 结论与边界 |','|---|---|',
        '| G1/G2 | 八个真实认证 ROOT 均生成九组字段；缺失依赖证明、target、pieces/uncertainty、性能与预算反馈明确 UNKNOWN，因此 analysis_status 为 PARTIAL。 |',
        '| G3 | native_node_id 主键；调用 R3.1A axis_proof 核验完整 owners/祖先路径；别名仅作映射，不按 receiver/level 重建节点。 |',
        '| G4 | 完整保留上下界与条件表达式及依赖祖先轴；访问元数据不推断无依赖。未将非矩形域转成数值矩形。 |',
        '| G5 | ranking=null；原生树/固定字段顺序；禁止推荐/评分字段与完整状态/产物指纹；无优选参数输出。 |',
        '| G6/G7 | 同源投影与本地 detail 查询；下表记录精确确定性词法 token 数和所有超额；不是模型 tokenizer 数。 |',
        '| G8 | 独立纯函数 augment_request，关闭时深拷贝原请求；开启仅新增 compiler_semantic_environment。无基础 Prompt/执行器改动。 |',
        '| G9 | 归档读前读后摘要一致；受保护 R2/P v2/状态/Prompt 文件相对 c2768a7 无改动；完整测试与隔离检查见本地验证附表。 |',
        '', '## 八算子统计','', '| 算子 | 字段组 | 分析 | Compact | 完整 CSE | 超 1500 |','|---|---:|---|---:|---:|---:|']
    for x in r['operators']:lines.append(f"| {x['operator']} | 9/9 | {x['analysis_status']} | {x['compact_tokens']} | {x['full_tokens']} | {x['excess_over_1500']} |")
    lines+=['','计数口径：Unicode 正则 `\\w+|[^\\w\\s]` 对规范 JSON 的精确词法计数；不声称等于 Qwen tokenizer。目标 800–1500，超额来自原生 owner/alias、非矩形条件和完整参数回退事实；未截断。',
        'Compact 将访问表达式、逐目标原生回执和原语详细前提移入同源 detail 查询；边界、依赖未知性及 native scope 映射仍默认可见。',
        '原生可行性只对封存时被探测的完整具体 DSL 有效；当前 R3.1A/G2 解析状态独立列出，不能用解析通过替代原生通过。未探测目标逐项 NOT_PROBED。',
        '参数域检查中具体值 2 沿用确定性几何探测输入，只是校验目标标识，既非搜索推荐，也未输出 P v2 排序后的候选参数。',
        '', '## 紧凑与详查示例']
    for name in ('covariance','cholesky','fdtd-2d'):
        x=next(x for x in r['operators'] if x['operator']==name)
        lines+=['',f'### {name} Compact','```json',wire(x['compact']),'```',
            '详查原生节点（同一 canonical 对象，不重新分析）：','```json',json.dumps(detailed(x['canonical'],'axis',x['canonical']['axes'][-1]['axis_id']),ensure_ascii=False,indent=2),'```',
            '详查访问元数据（不是已证明依赖）：','```json',json.dumps(detailed(x['canonical'],'access',x['canonical']['access']['relations'][0]['computation_id']),ensure_ascii=False,indent=2),'```']
    lines+=['','## R3.1C 接入前登记（本轮不实现）']
    lines += [f'{i}. {item}' for i,item in enumerate(r['r31c_deferred'],1)]
    lines += ['','封存包 SHA-256：`'+ARCHIVE_SHA+'`。逐成员原始路径与摘要在同名 JSON 的 sources 中；这些审计指纹不进入模型视图。',
        '未新增 CSE 推荐器、CSE 评分、在线调度或新的状态推进规则。等待 Review。']
    return '\n'.join(lines)+'\n'

def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--check',action='store_true')
    p.add_argument('--out',type=Path,default=ROOT/'m3m4-sandbox/reports/r3-1b-cse')
    a=p.parse_args();r=analyze(a.archive)
    for suffix,data in [('.json',json.dumps(r,ensure_ascii=False,indent=2)+'\n'),('.md',markdown(r))]:
        dest=a.out.with_suffix(suffix);raw=data.encode()
        if a.check:
            if dest.read_bytes()!=raw:raise ValueError('report differs: '+str(dest))
        else:dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
    print(json.dumps(dict(status='PASS',operators=8,tokens=[(x['operator'],x['compact_tokens'],x['full_tokens']) for x in r['operators']])))

if __name__=='__main__':main()
