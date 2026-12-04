"""Exact dev8 archive reads, no model/client/native execution; deterministic report."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tarfile
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'m3m4-sandbox'))
from r3.cse import build_cse,compact,bind_record,wire,scan
from r3.pipeline import Foundations
from r3.session import Session
from r3.root_access import RootAccess
from m3_search.keys import MeasurementCacheKey
from r3.tokenizer import load,count
from r3.prompt import sanitize
from phase2_g.state import State
from phase2_g.messages import make_messages,read_bdouble
from phase2_g.native_runner import shared_program
DEV=('gemm','3mm','atax','covariance','jacobi-2d','fdtd-2d','seidel-2d','cholesky')
SHA='a347cd08063575cc4ef1d665617ab693b68ff591c3608856626e55977a761aaf'
PREFIX='r3-evidence-77528c8-retry1-20261204/r3-0c/'

def context_window(full,growth):
    counts=[full,*[r['tokens'] for r in growth]]
    peak=None if any(x is None for x in counts) else max(counts)
    remaining=None if peak is None else 8192-512-peak
    return dict(context_limit=8192,output_reserve=512,max_input_tokens=peak,
        headroom_after_output=remaining,status='UNKNOWN' if remaining is None else 'PASS' if remaining>=0 else 'FAIL',
        scope='recorded first request and synthetic 1/3/5 feedback contexts only; no guarantee for arbitrary online trajectories')

def analyze(archive,tokenizer=None):
    assert sha256(archive.read_bytes()).hexdigest()==SHA
    tok,provenance=load(tokenizer);operators=[];sources=[]
    if tok is not None:
        from importlib.metadata import version
        provenance.update(implementation=type(tok).__name__,runtime_versions={n:version(n) for n in ('transformers','tokenizers','jinja2')},
            method='apply_chat_template(tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False); no truncation',
            compact_method='encode(canonical Compact JSON,add_special_tokens=False)',fingerprints_verified=True,
            files_verified={name:dict(sha256=sha256((Path(tok.name_or_path)/name).read_bytes()).hexdigest(),
                bytes=(Path(tok.name_or_path)/name).stat().st_size,
                source='https://huggingface.co/'+provenance['model']+'/resolve/'+provenance['revision']+'/'+name)
                for name in provenance['files']})

    allowed={PREFIX+k+'-MEDIUM/'+f for k in DEV for f in ('root-state.json','result.json','native/run/program.json','native/run/root-state.json','native/run/stage1d-native.json','native/run/unscheduled/measurement-contract.json')}
    with tarfile.open(archive) as tar:
        def read(member):
            assert member in allowed
            raw=tar.extractfile(member).read();sources.append(dict(member=member,sha256=sha256(raw).hexdigest()))
            return json.loads(raw)
        for name in DEV:
            base=PREFIX+name+'-MEDIUM/'
            state=State.from_dict(read(base+'root-state.json'));record=read(base+'result.json');program=read(base+'native/run/program.json')
            saved=read(base+'native/run/root-state.json');native=read(base+'native/run/stage1d-native.json')
            envelope=read(base+'native/run/unscheduled/measurement-contract.json')
            key=MeasurementCacheKey.from_dict(envelope['key']);assert key.digest==envelope['digest']
            access=RootAccess.bind(state,program,key,native,saved)
            assert access.audit['status']=='BOUND',access.audit
            session=Session(state,None,None,program_id=name,root_access=access);request=session.request()
            c=request['compiler_semantic_environment'];scan(c)
            assert all(r[1]==0 for r in c['primitives']['rows'])
            assert c['identity']['state_version']==0
            assert c['access']['expressions'] and c['access']['dependence_status']=='ACCESS_METADATA_ONLY'
            assert c['access']['proven_dependences']=='UNKNOWN'
            archive_cse=build_cse(state,serial=0,program_id=name,workload_size='MEDIUM',record=bind_record(state,record))
            b=Foundations(state).request();description=shared_program(program['nest'],program['ids'],program['renamed_loops'])
            def messages(r):return sanitize(make_messages('A+G',description,r,read_bdouble()),session.f.serials)
            bt=count(tok,messages(b));ct=count(tok,messages(request))
            growth=[]
            # Explicitly synthetic context-only feedback, not fabricated native states/results.
            for rounds in (1,3,5):
                simulated=deepcopy(request)
                simulated['cohort_feedback']=[dict(candidate_ordinal=i+1,parent_state_id='S0',status='UNCONFIRMED',measurement_status='UNCONFIRMED',speedup=1.,diagnostic='SIMULATED context-growth fixture, not native evidence') for i in range(rounds)]
                simulated['state_management']['retained_states']=[dict(state_id='S'+str(i+1),speedup=.8,classification='severe_degradation') for i in range(rounds)]
                growth.append(dict(simulated_rounds=rounds,tokens=count(tok,messages(simulated))))
            operators.append(dict(operator=name,root_access_binding=access.audit,online_compact=c,archive_access_example=compact(archive_cse)['access'],
                base_tokens=bt,full_tokens=ct,cse_increment_tokens=None if tok is None else ct-bt,
                compact_tokens=None if tok is None else len(tok.encode(wire(c),add_special_tokens=False)),growth=growth,
                context_window=context_window(ct,growth),count_status=provenance['status'],native_tested=0,analysis_status=c['identity']['analysis_status']))
    assert len(sources)==48 and sha256(archive.read_bytes()).hexdigest()==SHA
    protected=['m3m4-sandbox/r2','m3m4-sandbox/r3/parameters.py','m3m4-sandbox/r3/state.py','m3m4-sandbox/r3/prompt.py','m3m4-sandbox/phase2_g/B-double-prime.txt']
    subprocess.run(['git','diff','--exit-code','e217780','--',*protected],cwd=ROOT,check=True,capture_output=True)
    return dict(stage='R3.1C.1',scope='LOCAL_OFFLINE_ONLY',archive_sha256=SHA,archive_unchanged=True,sources=sources,
        tokenizer=provenance,operators=operators,model_requests=0,native_calls=0,
        gates={**{f'C{i}':'LOCAL_TESTED' for i in (1,2,3,4,5,6,10)},'C7':'MISSING_TOKENIZER' if tok is None else 'PASS' if all(o['context_window']['status']=='PASS' for o in operators) else 'CONTEXT_OVERFLOW'},
        verification=dict(root_access_patch=dict(r3_tests_passed=291,r3_tests_skipped=1,added_tests=18,
            targeted_tests_passed=85,archive_r22_files_verified=1928,root_binding_verified=8,additional_native_probes=0),
            pytest_passed=1031,pytest_skipped=5,subtests_passed=190,new_test_cases=24,
            token_followup=dict(affected_tests_passed=67,added_window_tests=6,core_logic='UNCHANGED from 2757e06'),
            isolation='PASS',r3_0a='PASS: 1928/1928 unchanged; 5 cohorts; 29 complete + 2 partial duplicates',
            r3_1a='PASS: Covariance 8/8; FDTD/Jacobi boundaries unchanged',r3_1b='PASS --check in clean e217780 checkout'),
        access_metadata_audit=dict(online_root='ACCESS_METADATA_ONLY (identity-verified ROOT)',online_transformed='UNKNOWN',
            reason='RootAccess.capture binds run-local program.json to live runtime, actual source bytes, measurement execution identity and ROOT certificate; Session injects exact ROOT access-only record',
            archive_only='Expressions visible only from record.semantics.dependence_information.data bound to exact program/state/certificate',
            base_prompt='runtime.program_description still supplies the original annotated nest, computation IDs and renamed loops',
            consequence='Current report replays the same ROOT adapter against authenticated archive inputs; non-ROOT receives no original-coordinate access metadata; no native probes',
            code_anchors=['r3/session.py:Session.request','r3/cse.py:build_cse','r3/cse.py:compact','scripts/run_r3_1c.py:WindowedPost','r3/root_access.py:RootAccess.capture']),
        cloud_status='NOT_EXECUTED_REQUIRES_REVIEW',smoke=json.loads((ROOT/'m3m4-sandbox/r3/smoke.json').read_bytes()))

def markdown(r):
    lines=['# R3.1C.1 最小 ROOT 访问元数据接线补丁','',
        '基于 724a260 的方案 B：新增只读 RootAccess，复用 R3.0C structure；仅接线 ROOT，不改 P v2、状态阈值、基础 Prompt 或 Sentinel 配置。18 项新测试；全部 R3 回归 291 passed / 1 skipped，重点接线测试 85 passed；隔离检查与 R2.2 1928/1928 归档完整性 PASS。',
        '本轮仅本地离线。所有模拟轨迹是 Mock/file-backed doubles，不是原生性能证据；未连接云机、调用模型或执行原生编译/测速。',
        '', '## 本地门控','', '| 门控 | 实现与验证范围 |','|---|---|',
        '| C1 | 每次请求基于当前认证 State 重建 CSE；所有在线状态 native NOT_PROBED / tested=0；静态 G2 条件独立复算。 |',
        '| C2 | wire state_version 使用 serial；完整 program/state/certificate 身份绑定历史证据；同树 Parallelize 不继承 ROOT 探测。 |',
        '| C3 | B/C 共用 Session 与 Foundations；最终 wire 再净化；关闭 CSE 保留原请求格式。 |',
        '| C4 | baseline 实际 1T/primary 与 candidate 实际 1T或4T 分离；configured_threads 与允许亲和集合另按冻结契约核验。 |',
        '| C5 | verifier seed/input_mode 锁定；完整 cohort_outcomes 保留中间 UNCONFIRMED；正常噪声不终止或推进。 |',
        '| C6 | POST/candidate/编译预登记，V/E 在原生调用前登记；JSONL flush+fsync；异常保留既有成本。 |',
        '| C7 | '+r['gates']['C7']+'；真实 tokenizer 计数，逐项核验输入 + 512 ≤ 8192。 |',
        '| C10 | 默认只打印计划；执行须 Linux、干净提交、新目录/模型回执与预检；Sentinel 后人工验收，禁止自动续跑。 |',
        '', '## 真实模型 tokenizer 统计','',
        '模型 `'+r['tokenizer']['model']+'`；revision `'+r['tokenizer']['revision']+'`。本地模式严格 local_files_only，四文件指纹见 JSON。完整请求采用冻结 make_messages 与真实 program.json；仅经授权预先下载四个 tokenizer 文件，计数阶段完全离线，不加载权重或执行推理。',
        '', '| 算子 | 基础请求 | CSE 增量 | 完整首轮 | Compact | 模拟1/3/5轮增长 | 预留512后最小余量 | 状态 |','|---|---:|---:|---:|---:|---|---:|---|']
    for o in r['operators']:
        show=lambda v:'UNKNOWN' if v is None else str(v)
        lines.append('| '+o['operator']+' | '+' | '.join(show(o[k]) for k in ('base_tokens','cse_increment_tokens','full_tokens','compact_tokens'))+' | '+ '/'.join(show(x['tokens']) for x in o['growth'])+' | '+show(o['context_window']['headroom_after_output'])+' | '+o['context_window']['status']+' |')
    lines+=['','800–1500 仍为 Compact 软目标，不截断。表中 CSE 增量是开启/关闭完整请求之差，Compact 列是独立规范 JSON 的 tokenizer 编码长度，两者口径不同。余量按首轮及模拟1/3/5轮最大输入再预留512计算；只保证表列场景，不保证任意真实后续轨迹。模拟仍使用 ROOT 树，只增长反馈与保留状态，未伪称真实变换后请求。线上每次实际发送前继续执行8192窗口硬检查。',
        '真实 tokenizer 实现与包版本：`'+str(r['tokenizer'].get('implementation','UNKNOWN'))+'`，`'+json.dumps(r['tokenizer'].get('runtime_versions',{}),sort_keys=True)+'`。本次复用此前已核验的 tokenizer.json、tokenizer_config.json、vocab.json、merges.txt 缓存，均位于仓库外；逐文件下载源、大小与实算 SHA-256 见 JSON files_verified。无权重下载、无模型运行时。',
        '', '## 动态多步接线示例（Mock）','',
        '`S0(depth0) → 同父 Tile2D 四候选 S1/S2/S3/S4 → S2(depth1)胜出 → Interchange S5(depth2) → Parallelize S6 后探索深度耗尽回退 S2 → 显式选择 S5 + Reverse → S7(depth3)`。',
        '每轮协议编号分别为 0、2、5、2、7；不把深度 1/2/3 写入 wire。测试核验同父隔离、退款为零、incumbent 门限与保留状态重选。所有模拟时间仅服务状态机测试，不是实验结果。',
        '动态 CSE 使用当前 State 的树/owner/alias/bound。静态结构通过不等于原生合法；未匹配完整证书的访问元数据保持 UNKNOWN。Compact 展示参数状态数量、访问表达式（只有存在绑定证据时）与 L0/L1 条件；完整目标保留 Detailed。',
        '', '## 在线访问元数据接线核查','',
        '补丁结论：在线 NativeBackend 从当前 run 的 program.json、ROOT 证书与原生来源回执捕获只读快照，校验实际源文件 SHA-256、完整执行程序身份、ROOT 证书及 live annotations/ids/renamed_loops/nest/tree。直接复用 R3.0C structure 提取访问字段，不调用任何原生探测。身份不一致则记录 UNKNOWN 诊断并拒绝注入。',
        'Session 在完全匹配的 ROOT 注入 access-only record；Compact 与 Detailed 均来自同一 CSE。非 ROOT（含同树 Parallelize）保持 UNKNOWN，不误称新循环坐标映射。依赖仍 UNKNOWN、原生可行性仍 NOT_PROBED/tested=0；CSE 关闭不触发此记录注入。下表为补丁后重新生成，原始 program.json 注释文本仍保留于基础请求。',
        '', '## 分批执行方案（本轮未执行）','',
        '冻结新 seed=101，MEDIUM，单模型 p0-qwen；继承 R2 8192 上下文、512 输出预算、temperature=1、top_p=1。每算子 6 HTTP / 12 candidate，任一耗尽停止。',
        'Sentinel：gemm + covariance，24 candidates / 12 HTTP；人工确认后 remaining：其余6开发算子，72 / 36；总上限96 / 48。无留出集。',
        '默认离线：`python -B m3m4-sandbox/scripts/run_r3_1c.py --stage sentinel`。',
        '未来上机命令（须另行批准）：', '```sh',
        'taskset -c 1,3,5,7 python -B m3m4-sandbox/scripts/run_r3_1c.py --stage sentinel --execute --out <fresh-external-dir> --snapshot <frozen-snapshot> --pilot <frozen-pilot> --tokenizer <verified-local-tokenizer> --gpu-receipt <fresh-receipt> --receipt-nonce <fresh-nonce> --reference-environment <accepted-environment>',
        '# 人工审核 Sentinel PASS 后，使用全新目录并添加：',
        '# --stage remaining --sentinel-reviewed --sentinel-gate <sentinel-dir>/r3-1c-gate.json', '```',
        '预检复用冻结 GEMM/3mm 1T/4T 噪声控制，计划300次计时，包括 Sentinel 前的 3mm 环境控制。它不是第二批在线 run，不发 LLM、不耗在线候选预算。PREFLIGHT_STARTED 先落盘，物理成本独立保留于原始噪声回执，缺失成本标 UNKNOWN。',
        '任何预检、证据或 Finalizer 失败立即停止并保留产物；无选择性重跑，覆盖不足 UNKNOWN 也不自动推进。原生入口尚未实机验收，须 Review 后进行 Sentinel。',
        '', '## R3.2 公平性登记','',
        '当前在线一律 NOT_PROBED，不注入历史原生预探测；正式 B/C 消融前仍须冻结历史预探测成本归属，或保持零额外预探测口径。',
        '', '## 冻结与回归','',
        '此前 R3.1C.1 全量本地 pytest：1031 passed / 5 skipped / 190 subtests；本次 tokenizer 收尾仅复跑受影响测试，67 passed（含新增6项窗口边界测试），未声称重跑全量。隔离检查、R3.0A 1928/1928文件回归、R3.1A 8开发算子回归及历史 e217780 的 R3.1B --check 均 PASS。',
        '冻结 R2、P v2、状态阈值与基础 Prompt 对 e217780 零差异。原 R3.1B 报告保持不动，其逐字节回归在 e217780 独立 checkout 执行；本阶段使用本脚本 --check。',
        '归档 SHA-256 `'+r['archive_sha256']+'` 读前/读后匹配。仅解析开发集48个指定成员；路径与逐成员摘要见 JSON。全量历史 pytest 仍按既有授权运行。']
    lines+=['','## ROOT Compact 访问片段（补丁后，同源 Detailed 可查）']
    for name in ('gemm','covariance'):
        c=next(o['online_compact'] for o in r['operators'] if o['operator']==name)
        lines+=['', '### '+name,'```json',json.dumps(dict(access=c['access'],receivers=c['receivers']),ensure_ascii=False,indent=2),'```']
    return '\n'.join(lines)+'\n'

def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--tokenizer',type=Path);p.add_argument('--check',action='store_true');a=p.parse_args()
    r=analyze(a.archive,a.tokenizer);base=ROOT/'m3m4-sandbox/reports/r3-1c-local-validation'
    for suffix,data in (('.json',json.dumps(r,ensure_ascii=False,indent=2)+'\n'),('.md',markdown(r))):
        path=base.with_suffix(suffix);raw=data.encode()
        if a.check:assert path.read_bytes()==raw,str(path)+' differs'
        else:path.write_bytes(raw)
    print('PASS offline reproducibility; tokenizer='+r['tokenizer']['status']+'; C7='+r['gates']['C7']+'; cloud NOT_EXECUTED')
if __name__=='__main__':main()
