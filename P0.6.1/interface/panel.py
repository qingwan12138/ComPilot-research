"""Frozen B-order marginal collection; native judging implemented separately."""
import fcntl,json,os,re,sys,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]; OLD=ROOT/'P0.6-final/interface'
DATA=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.6.1/interface')
sys.path.insert(0,str(OLD))
from driver import load_plan,read,write,digest,sha,post,endpoint,request_model,prompt_msg
def freeze():
    plan,cases=load_plan()
    bprime=(HERE/'Bprime.txt').read_text()
    rows=[]
    for old in plan['order']:
        if old['arm']!='B':continue
        past=read(OLD/'http'/(old['logical_id']+'.attempt1.json'))['request']
        user=cases[old['context_id']]['user']
        assert past['messages']==prompt_msg((OLD/'prompts/B.txt').read_text(),user)
        row={**old,'matched_B':old['logical_id'],'historical_dispatch_index':old['dispatch_index'],'dispatch_index':len(rows)+1,'arm':'Bprime','logical_id':old['logical_id'][:-1]+'Bprime'}
        row['source_request_sha256']=digest(past)
        rows.append(row)
    assert len(rows)==48 and len(set((r['seed'],r['context_id']) for r in rows))==48 and {r['seed'] for r in rows}=={11,23}
    evidence=dict(Bprime_sha256=sha(HERE/'Bprime.txt'),source_plan_sha256=sha(OLD/'preregistration.json'),order=rows,user_decision_mentions={k:[s for s in c['user'].splitlines() if re.search(r'\b(decision|NEW_SKELETON|STRUCTURAL_MUTATE|TUNE_PARAMETERS)\b',s,re.I)] for k,c in cases.items()})
    out=HERE/'preregistration.json'
    if out.exists():assert read(out)==evidence
    else:write(out,evidence)
    return rows,cases,bprime
def collect():
    rows,cases,bprime=freeze()
    h=HERE/'http';h.mkdir(exist_ok=True)
    with (h/'collect.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for row in rows:
            lid=row['logical_id'];n=0
            original=read(OLD/'http'/(row['matched_B']+'.attempt1.json'))['request']
            msgs=prompt_msg(bprime,cases[row['context_id']]['user'])
            def nextid():
                nonlocal n
                n+=1
                return lid+f'.attempt{n}'
            def path():return h/(lid+f'.attempt{n}.json')
            def send(payload):
                assert payload=={**original,'messages':msgs,'max_tokens':(512,768)[n-1]}
                if path().is_file():
                    e=read(path());assert e['request']==payload and not e.get('error')
                    return e['http_status'],e['response_headers'],e['response']
                with path().with_suffix('.intent.json').open('x') as f:
                    json.dump(dict(logical_id=lid,attempt=n,request=payload,request_sha256=digest(payload),started_unix=time.time(),endpoint=endpoint()),f);f.flush();os.fsync(f.fileno())
                return post(payload,lid+f'-{n}')
            def persist(e):
                if not path().exists():write(path(),dict(**e,arm=row['arm'],context_id=row['context_id'],dispatch_index=row['dispatch_index'],endpoint=endpoint()))
            request_model(msgs,'opt',row['seed'],send,persist,nextid,logical_id=lid)
            print(row['dispatch_index'],lid,n,flush=True)
if __name__=='__main__':
    if sys.argv[1]=='collect':collect()
    else:freeze()
