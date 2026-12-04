"""Read only the eight development operators from the sealed R3.0C archive."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tarfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'m3m4-sandbox'))
from phase2_g.state import State
from r2.core import normalize as frozen
from r3.grounding import normalize

ARCHIVE_SHA='a347cd08063575cc4ef1d665617ab693b68ff591c3608856626e55977a761aaf'
DEVELOPMENT=('gemm','3mm','atax','covariance','jacobi-2d','fdtd-2d','seidel-2d','cholesky')
COVARIANCE=('comp00.Parallelize(L0)','comp03.Parallelize(L0)','comp03.Parallelize(L1)',
    'comp03.Tile2D(L0,L1,2,2)','comp03.Interchange(L0,L1)','comp00.Reverse(L0)',
    'comp03.Reverse(L0)','comp03.Reverse(L1)')
PREFIX='r3-evidence-77528c8-retry1-20261204/r3-0c/'

def run(archive):
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=ARCHIVE_SHA:raise ValueError('sealed archive SHA mismatch')
    result=dict(archive_sha256=ARCHIVE_SHA,development_only=list(DEVELOPMENT),operators=[])
    with tarfile.open(archive) as tar:
        def read(name):
            raw=tar.extractfile(PREFIX+name).read()
            return json.loads(raw),dict(path=PREFIX+name,sha256=hashlib.sha256(raw).hexdigest())
        for kernel in DEVELOPMENT:
            record,source=read(kernel+'-MEDIUM/result.json')
            data,state_source=read(kernel+'-MEDIUM/root-state.json');state=State.from_dict(data)
            row=dict(kernel=kernel,source=source,state_source=state_source,actions=[])
            for probe in record['probes']:
                dsl=probe['target']['dsl'];proposal=dict(control='APPLY_DELTA',base_state_id='S0',state_version=0,deltas=[dsl])
                entry=dict(dsl=dsl,archived_native_status=probe.get('raw',{}).get('status'),
                           archived_interface=probe['interface'])
                for name,fn in [('frozen',frozen),('r3_1a',normalize)]:
                    try:
                        mapped,audit=fn(state,0,proposal,enabled=True,expected_base_id=state.state_id)
                        entry[name]=dict(status='PASS',normalized=mapped,axis_proofs=audit.get('axis_proofs',[]))
                    # Frozen G2 iterates sets: the first named offending owner can
                    # vary across Python hash seeds. Preserve its stable status
                    # code and the original archived raw reason, not a fabricated
                    # deterministic replacement for that runtime error string.
                    except ValueError as exc:entry[name]=dict(status='REJECTED',code=getattr(exc,'status','UNKNOWN'))
                row['actions'].append(entry)
            if kernel=='covariance':
                selected=[x for x in row['actions'] if x['dsl'] in COVARIANCE]
                assert len(selected)==8 and all(x['frozen']['status']=='REJECTED' and x['r3_1a']['status']=='PASS' and x['archived_native_status']=='CERTIFIED' for x in selected)
            if kernel in ('fdtd-2d','jacobi-2d'):
                assert all(x['r3_1a']['status']=='REJECTED' for x in row['actions'] if x['frozen']['status']=='REJECTED')
            result['operators'].append(row)
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==ARCHIVE_SHA
    result['status']='PASS';return result

def markdown(result):
    lines=['# R3.1A 开发集离线解析回归','', '仅读取 8 个开发算子；4 个留出算子未读取、未用于规则开发。未编译、测速或调用 LLM。',
        '', '| 算子 | ROOT 探测动作 | 冻结解析通过 | R3.1A 解析通过 | 原拒绝仍拒绝 |', '|---|---:|---:|---:|---:|']
    for r in result['operators']:
        rows=r['actions'];lines.append(f"| {r['kernel']} | {len(rows)} | {sum(x['frozen']['status']=='PASS' for x in rows)} | {sum(x['r3_1a']['status']=='PASS' for x in rows)} | {sum(x['frozen']['status']=='REJECTED' and x['r3_1a']['status']=='REJECTED' for x in rows)} |")
    lines+=['', 'Covariance 指定 8 个误拒动作全部解析通过，并与封存原生 CERTIFIED 回执对应；解析通过不构成本轮新原生验证。',
        '', '原归档 SHA-256：`'+result['archive_sha256']+'`，读取前后不变。逐动作规范化、别名/节点/所有权/祖先路径证据见同名 JSON。']
    return '\n'.join(lines)+'\n'

def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True)
    p.add_argument('--out',type=Path,default=ROOT/'m3m4-sandbox/reports/r3-1a-offline-regression');p.add_argument('--check',action='store_true')
    a=p.parse_args();result=run(a.archive)
    for suffix,raw in [('.json',(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()),('.md',markdown(result).encode())]:
        dest=a.out.with_suffix(suffix)
        if a.check:
            if dest.read_bytes()!=raw:raise ValueError('report mismatch: '+str(dest))
        else:
            dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
    print(markdown(result))

if __name__=='__main__':main()
