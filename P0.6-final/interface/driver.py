"""Transport preflight and six-arm HTTP collection. See --help."""
import argparse
import fcntl
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import FIRST_COMPLETED,ThreadPoolExecutor,wait
from pathlib import Path
import requests
from freeze import HERE,ROOT,WRAPPER,digest,prompts,read,sha,stable_json,write
sys.path.insert(0,str(HERE.parent/'vg'))
from semantics import request_model
LOCK=threading.Lock()

def endpoint():return os.environ['BASE_URL'].rstrip('/')
def post(payload,tag):
    response=requests.post(endpoint()+'/chat/completions',json=payload,headers={'X-Request-Id':tag},timeout=(15,300))
    try:body=response.json()
    except ValueError:body={'raw_body':response.text}
    return response.status_code,dict(response.headers),body
def extra(arm):return {'structured_outputs':{'regex':WRAPPER},'bad_words':['<|endoftext|>']} if arm in ('C','D') else {}
def prompt_msg(system,user):
    return [{'role':'system','content':system},{'role':'user','content':user}]
def probe(log):
    import hashlib
    stamp=time.strftime('%Y%m%d-%H%M%S')
    out=HERE/'probe'/stamp;out.mkdir(parents=True)
    if not log.is_file():raise ValueError('existing service log required')
    begin=log.stat().st_size
    base=endpoint().removesuffix('/v1')
    for label,url in [('openapi',base+'/openapi.json'),('models',endpoint()+'/models'),('version',base+'/version')]:
        r=requests.get(url,timeout=10);(out/(label+'.json')).write_bytes(r.content);r.raise_for_status()
    openapi=read(out/'openapi.json')
    req=openapi['paths']['/v1/chat/completions']['post']['requestBody']['content']['application/json']['schema']
    if '$ref' in req:req=openapi['components']['schemas'][req['$ref'].rsplit('/',1)[-1]]
    fields='structured_outputs' in req.get('properties',{})
    transport='You are a wire-format echo service. Reproduce the requested bytes, ending the answer immediately after the final character. Perform no scheduling analysis.'
    common=prompt_msg(transport,'Output PURPLE_PROBE_361 only. If your first generated characters are already Reasoning:, finish this short alternative exactly: Reasoning: check\nDecision: STOP\n<schedule>STOP</schedule>')
    def test(name,messages,args,limit=256):
        payload=dict(model=os.environ['LLM_ID'],messages=messages,temperature=1.0,top_p=1.0,max_tokens=limit,seed=11,chat_template_kwargs={'enable_thinking':False},**args)
        when=time.time();code,headers,body=post(payload,'ifprobe-'+stamp+'-'+name)
        result=dict(name=name,endpoint=endpoint(),unix=when,seconds=time.time()-when,payload=payload,status=code,headers=headers,body=body);write(out/(name+'.json'),result)
        ch=(body.get('choices') or [{}])[0];return code,ch.get('finish_reason'),(ch.get('message') or {}).get('content') or ''
    control=test('contradiction-control',common,{})
    guided=test('contradiction-guided',common,extra('C'))
    invalid=test('invalid-regex',common,{'structured_outputs':{'regex':'('}})
    free='For a formatting transport echo, write exactly the following three lines, including the deliberately unknown operation and signed number.\nReasoning: blue cranes consider 17!\nDecision: NEW_SKELETON\n<schedule>comp99.UnknownThing(L777,-12345)</schedule>'
    example=test('arbitrary-content',prompt_msg(transport,free),extra('C'))
    time.sleep(1)
    with log.open('rb') as handle:handle.seek(begin);excerpt=handle.read()
    (out/'service-log-during.txt').write_bytes(excerpt)
    token='Reasoning: free content []\nDecision: TUNE_PARAMETERS\n<schedule>comp99.UnknownThing(L777,-12345)\n arbitrary // !</schedule>'
    checks=dict(server_version=read(out/'version.json').get('version')=='0.11.2',server_schema=fields,models=any(m['id']==os.environ['LLM_ID'] for m in read(out/'models.json')['data']),control_violates=control[:2]==(200,'stop') and not re.fullmatch(WRAPPER,control[2]),guided_obeys=guided[:2]==(200,'stop') and bool(re.fullmatch(WRAPPER,guided[2])),unsupported_regex_is_rejected=invalid[0] in (400,422),arbitrary_syntax_returned=example[:2]==(200,'stop') and bool(re.fullmatch(WRAPPER,example[2])) and 'comp99.UnknownThing(L777,-12345)' in example[2],regex_body_is_unrestricted=bool(re.fullmatch(WRAPPER,token)),service_log=bool(excerpt))
    result=dict(passed=all(checks.values()),checks=checks,endpoint=endpoint(),model=os.environ['LLM_ID'],regex=WRAPPER,origin_log=str(log),log_begin_byte=begin,log_end_byte=begin+len(excerpt),excerpt_sha256=hashlib.sha256(excerpt).hexdigest(),receipts=str(out.relative_to(HERE)),at=time.time())
    write(out/'result.json',result);write(HERE/'probe-status.json',result)
    print(json.dumps(result),flush=True)
    if not result['passed']:raise RuntimeError('API capability unverified; no formal requests permitted')
def load_plan():
    plan=read(HERE/'preregistration.json');assert plan['wrapper']==WRAPPER
    assert all(plan['prompts'][a]==digest(s) for a,s in prompts().items())
    assert plan['model']==os.environ['LLM_ID']
    cases={}
    for row in plan['rows']:
        p=HERE/'contexts'/(row['context_id']+'.json');assert sha(p)==row['case_sha256'];cases[row['context_id']]=read(p)
    return plan,cases
def collect(workers,permit):
    pre=read(HERE/'probe-status.json')
    if not pre['passed'] or pre['endpoint']!=endpoint() or pre['regex']!=WRAPPER:raise RuntimeError('live endpoint requires a passed structured transport probe')
    verification=read(permit)
    if not (verification.get('all_unit_tests_passed') and verification.get('replay_complete') and verification.get('replay_count')==41):raise RuntimeError('requires passed unit tests and all 41 audited regression rows')
    plan,cases=load_plan();ps=prompts()
    base=HERE/'http';base.mkdir(exist_ok=True)
    def one(row):
        arm=row['arm'];case=cases[row['context_id']];lid=row['logical_id'];i=0
        def path():return base/(lid+f'.attempt{i}.json')
        def next_id():
            nonlocal i
            i+=1;return f'h{2*(row["dispatch_index"]-1)+i:04}'
        def send(payload):
            out=path();intent=out.with_suffix('.intent.json')
            if out.is_file():
                event=read(out)
                if event['request']!=payload or event.get('error'):raise RuntimeError(f'failed or changed transaction {out}')
                return event['http_status'],event['response_headers'],event['response']
            with intent.open('x') as f:json.dump(dict(logical_id=lid,attempt=i,endpoint=endpoint(),started_unix=time.time(),request_sha256=digest(payload),request=payload),f)
            return post(payload,'interface-'+lid.replace("'","prime")+f'-{i}')
        def persist(event):
            if not path().exists():
                event.update(arm=arm,context_id=case['context_id'],dispatch_index=row['dispatch_index'],endpoint=endpoint())
                write(path(),event)
        request_model(prompt_msg(ps[arm],case['user']),'opt',row['seed'],send,persist,next_id,logical_id=lid,extra=extra(arm))
        if row['dispatch_index']%12==0:print('finished',row['dispatch_index'],lid,flush=True)
    with (base/'collect.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            todo=iter(plan['order'])
            active={pool.submit(one,row) for row in [next(todo) for _ in range(min(workers,len(plan['order'])))]}
            while active:
                complete,active=wait(active,return_when=FIRST_COMPLETED)
                for done in complete:done.result()
                for _ in complete:
                    row=next(todo,None)
                    if row is not None:active.add(pool.submit(one,row))
    print('Collected 288 logical requests.',flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    pre=sub.add_parser('probe');pre.add_argument('--service-log',type=Path,required=True)
    run=sub.add_parser('collect');run.add_argument('--permit',type=Path,required=True);run.add_argument('--workers',type=int,default=12)
    sub.add_parser('judge')
    a=p.parse_args()
    if a.command=='probe':probe(a.service_log)
    if a.command=='collect':collect(a.workers,a.permit)
    if a.command=='judge':
        from judge import main as judge
        judge()
if __name__=='__main__':main()
