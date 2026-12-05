"""Reconstruct sealed registry/history, then use real Session/NeutralPost/gate.

No backend, send, certification, compilation or timing is called. Historic
outcomes are observations, never newly generated measurements.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tarfile
from .replay_context import INPUTS,DEV
from .session import Session
from .root_access import RootAccess
from .feedback import outcome,duplicate_reference
from .pilot import NeutralPost
from .tokenizer import load
from .context import enforce_window
from .state import MAX_DEPTH
from phase2_g.state import State
from phase2_g.messages import WindowedPost,WindowExceeded,read_bdouble
from m3_search.keys import MeasurementCacheKey


def analyze(folder):
    tok,info=load()
    if tok is None:raise ValueError('hash-pinned local tokenizer missing')
    rows=[]
    for filename,expected in INPUTS.items():
        path=Path(folder)/filename
        with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==expected
        with tarfile.open(path) as tar:
            def read(name):return json.loads(tar.extractfile(name).read())
            for member in tar.getmembers():
                parts=Path(member.name).parts
                if parts[-1:]!=('events.jsonl',) or parts[-2] not in DEV:continue
                kernel=parts[-2];prefix=member.name[:-len('events.jsonl')]
                events=[json.loads(x) for x in tar.extractfile(member).read().splitlines()]
                root=State.from_dict(read(prefix+'native/run/root-state.json'))
                program=read(prefix+'native/run/program.json');provenance=read(prefix+'native/run/stage1d-native.json')
                envelope=read(prefix+'native/run/unscheduled/measurement-contract.json')
                key=MeasurementCacheKey.from_dict(envelope['key']);assert key.digest==envelope['digest']
                access=RootAccess.bind(root,program,key,provenance,root.to_dict());assert access.audit['status']=='BOUND'
                first=next(e for e in events if e.get('status')=='POST_FINISHED')['receipt']['raw_request']
                user=first['messages'][-1]['content'];description=user[:user.index('\n\n{')]
                def forbidden(_):raise AssertionError('offline replay must never send')
                post=NeutralPost(WindowedPost(arm='A+G',program=description,bdouble=read_bdouble(),tokenizer=tok,
                    base_url='unused',model='p0-qwen',seed=301,max_model_len=8192,reserved_output_tokens=512,
                    temperature=1.,top_p=1.,send=forbidden))
                s=Session(root,None,post,program_id=kernel,http_limit=15,candidate_limit=30,root_access=access)
                f=s.f;m=f.manager;response=None
                for line,e in enumerate(events,1):
                    status=e.get('status')
                    if status=='CSE_REBUILT':
                        # Authoritative recorded decision state, including rejected
                        # attempt rollback and explicit control transitions.
                        assert e['state']['state_id']==m.active_state
                        assert e['registry']==f.serials
                        exploration=e['cse']['feedback']['exploration']
                        if exploration is None:m.branch=None
                        else:
                            reverse={'S'+str(v):k for k,v in f.serials.items()}
                            m.branch=dict(anchor=reverse[exploration['anchor']],depth=MAX_DEPTH-exploration['remaining_depth'])
                    elif status=='POST_STARTED':
                        pair={};base_request=None
                        for enabled in (False,True):
                            s.cse_enabled=enabled;request=s.request()
                            common={k:v for k,v in request.items() if k!='compiler_semantic_environment'}
                            if base_request is None:base_request=deepcopy(common)
                            else:assert common==base_request
                            try:prepared=s.post.prepare(request,post_index=f.budget.http)
                            except WindowExceeded as exc:prepared=exc.evidence
                            window=enforce_window(prepared,tok)
                            pair['C' if enabled else 'B']={k:v for k,v in window.items() if k!='prepared'}
                            pair['C' if enabled else 'B']['payload_sha256']=hashlib.sha256(json.dumps(window['prepared']['payload'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
                        rows.append(dict(archive=filename,member=member.name,line=line,kernel=kernel,
                            http=e['http_ordinal'],state_id='S'+str(f.serials[m.active_state]),**pair))
                    elif status=='POST_FINISHED':response=e['receipt']['response']
                    elif status=='ROUND_FINISHED':
                        f.serials.update(e['registry']);f.budget.http=e['http'];f.budget.candidates=e['candidates']
                        outcomes=[]
                        for raw in e['results']:
                            r=deepcopy(raw);parent=r.get('parent_state_id',m.active_state)
                            if 'proposal' not in r:r['proposal']=deepcopy(response)
                            if isinstance(r.get('state'),dict):
                                state=State.from_dict(r['state']);r['state']=state;m.states[state.state_id]=state
                                if r.get('validation_status')=='VALID' and r.get('measurement_status')=='CONFIRMED':
                                    m.retain(parent,state,r['speedup'])
                                f.evidence[state.state_id]=deepcopy(r.get('measurement',{}))
                            if r.get('status')=='CERTIFIED_DUPLICATE':
                                prior=r.get('prior_state_id') or r.get('certified_filter',{}).get('prior_state_id')
                                r['duplicate_of']=duplicate_reference(prior,f.state_origins)
                            classification=m.classifications.get(r['state'].state_id,'UNKNOWN') if r.get('state') else 'UNKNOWN'
                            item=outcome(r,parent,classification);outcomes.append(item)
                            if item['state_id']!='UNKNOWN' and item['status']!='CERTIFIED_DUPLICATE':
                                f.state_origins.setdefault(item['state_id'],deepcopy(item))
                                if item['validation_status']=='VALID' and item['measurement_status'] in ('CONFIRMED','UNCONFIRMED'):
                                    f.measurements[item['state_id']]=deepcopy(item)
                            if r.get('state_decision'):m.branch=deepcopy(r['state_decision']['branch'])
                        if outcomes:
                            valid=[r for r in e['results'] if r.get('measurement_status')=='CONFIRMED']
                            last=max(valid,key=lambda r:r['speedup']) if valid else e['results'][-1]
                            if len(e['results'])==1 and 'proposal' not in last:
                                f._rejected_feedback(response,deepcopy(last),outcomes[0]['parent_state_id'])
                            else:
                                f.history.append(dict(parent_state_id=outcomes[0]['parent_state_id'],response=deepcopy(response),
                                    status=last['status'],transition=deepcopy(last.get('transition',{})),
                                    measurement=deepcopy(last.get('measurement')),measurement_status=last.get('measurement_status'),
                                    cohort_outcomes=outcomes))
                        m.active_state=e['active'];m.incumbent_state=e['incumbent']
        with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==expected
    assert len(rows)==30
    return dict(path='Session.request -> NeutralPost.prepare -> enforce_window',tokenizer=info,
        budgets={'http':15,'candidates':30},scope='sealed states/outcomes; reconstructed current feedback, no new outcome or performance',
        archive_sha256=INPUTS,requests=rows,HTTP=0,native_calls=0)


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--archives',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();a.out.write_text(json.dumps(analyze(a.archives),indent=2)+'\n',encoding='utf8')
