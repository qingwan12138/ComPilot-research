"""Read-only recorded context regression. No backend or HTTP construction."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tarfile
from .feedback import outcome,duplicate_reference,history_view
from .prompt import sanitize
from .tokenizer import load
from .context import enforce_window
from phase2_g.state import State

INPUTS={
 'r31c-sentinel-s102-evidence.tar.gz':'703524de393e7d6cb57c65fa1a7e10861b4a117ffdd7cffa36344dd8d44ab0a6',
 'r31c-remaining-s102-evidence.tar.gz':'9da0540dac250b8dfb0135320e242961cc8e89449de83c81ba6cbf763714044d',
 'r31c-last2-retry1-s102-evidence.tar.gz':'6228aee853c26540ad7724370d29bb36bb1a56073085a3617e807acd6fd87ddb'}
DEV={'gemm','covariance','3mm','atax','jacobi-2d','fdtd-2d','seidel-2d','cholesky'}


def analyze(folder,tokenizer=None):
    tok,info=load(tokenizer)
    if tok is None:raise ValueError('pinned local tokenizer missing')
    requests=[];total=0
    for filename,expected in INPUTS.items():
        path=Path(folder)/filename
        def digest():
            with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
        assert digest()==expected
        with tarfile.open(path,'r:gz') as archive:
            for member in archive.getmembers():
                parts=Path(member.name).parts
                if parts[-1:]!=('events.jsonl',) or len(parts)<2 or parts[-2] not in DEV:continue
                events=[json.loads(line) for line in archive.extractfile(member).read().splitlines()]
                history=[];origins={};serials={}
                for line,e in enumerate(events,1):
                    if e.get('status')=='CSE_REBUILT':serials.update(e['registry'])
                    if e.get('status')=='ROUND_FINISHED':
                        serials.update(e['registry']);results=e['results']
                        if not results:continue
                        cohort=[];parent=None
                        for raw in results:
                            r=deepcopy(raw);state=r.get('state')
                            if isinstance(state,dict):r['state']=State.from_dict(state)
                            parent=r.get('parent_state_id') or next(k for k,v in serials.items() if v==0)
                            if r.get('status')=='CERTIFIED_DUPLICATE':
                                prior=r.get('prior_state_id') or r.get('certified_filter',{}).get('prior_state_id')
                                r['duplicate_of']=duplicate_reference(prior,origins)
                            row=outcome(r,parent)
                            if row['state_id']!='UNKNOWN' and row['status']!='CERTIFIED_DUPLICATE':origins.setdefault(row['state_id'],deepcopy(row))
                            cohort.append(row);total+=1
                        history.append(dict(parent_state_id=parent,cohort_outcomes=cohort))
                    if e.get('status')!='POST_FINISHED':continue
                    payload=e['receipt']['raw_request'];messages=deepcopy(payload['messages'])
                    user=messages[-1]['content'];offset=user.index('\n\n{');request=json.loads(user[offset+2:])
                    original_core={k:deepcopy(v) for k,v in request.items() if k not in ('compiler_semantic_environment','history','feedback','last_outcome','cohort_feedback')}
                    projected=sanitize(history_view(history),serials)
                    request['history']=projected
                    if 'compiler_semantic_environment' in request:request['compiler_semantic_environment']['history'].update(projected)
                    assert all(request[k]==v for k,v in original_core.items())
                    pair=[]
                    for enabled in (False,True):
                        r=deepcopy(request)
                        if not enabled:r.pop('compiler_semantic_environment',None)
                        msgs=deepcopy(messages);msgs[-1]['content']=user[:offset+2]+json.dumps(r,ensure_ascii=False)
                        result=enforce_window(dict(payload=dict(payload,messages=msgs),max_model_len=8192,reserved_output_tokens=512),tok)
                        pair.append({k:v for k,v in result.items() if k!='prepared'})
                    requests.append(dict(archive=filename,member=member.name,line=line,history_cohorts=len(history),B=pair[0],C=pair[1],fixed_core_unchanged=True))
        assert digest()==expected
    assert len(requests)==30 and total==36
    return dict(scope='recorded wire history projection replay only; no regenerated native states or new measurements',
        tokenizer=info,archive_sha256=INPUTS,requests=requests,candidates=total,HTTP=0,native_calls=0)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--archives',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--tokenizer',type=Path)
    a=p.parse_args();result=analyze(a.archives,a.tokenizer)
    a.out.write_bytes((json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode())
    print('PASS: 30 recorded requests / 36 candidates; 0 HTTP / 0 native calls')
