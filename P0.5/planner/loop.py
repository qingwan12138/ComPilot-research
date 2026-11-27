"""Two frozen P0.5 LARGE runs. Source observed/p0env.sh and use $P0_PY."""
import argparse
from collections import Counter
import ctypes
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback

from binding import bind, BindingError, feedback, snapshot, visible
from protocol import ROOT, ProposalError, parse_reply, post, request_model, system_prompt, validate_decision, write

def digest(value):
    data=json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
    return hashlib.sha256(data).hexdigest()

def read(path):
    return json.loads(path.read_text())

def read_zframe(path):
    raw=path.read_bytes()
    lib=ctypes.CDLL('libzstd.so.1')
    lib.ZSTD_getFrameContentSize.argtypes=[ctypes.c_void_p,ctypes.c_size_t]
    lib.ZSTD_getFrameContentSize.restype=ctypes.c_ulonglong
    size=lib.ZSTD_getFrameContentSize(raw,len(raw))
    if size>2**27:
        raise ValueError(f'invalid HTTP receipt size {size}')
    out=ctypes.create_string_buffer(size)
    lib.ZSTD_decompress.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.c_size_t]
    lib.ZSTD_decompress.restype=ctypes.c_size_t
    if lib.ZSTD_decompress(out,size,raw,len(raw))!=size:
        raise ValueError(f'corrupted HTTP receipt {path}')
    return json.loads(out.raw)

def add_line(path,data):
    with path.open('a') as out:
        out.write(json.dumps(data,ensure_ascii=False,default=str)+'\n')

class HTTPJournal:
    def __init__(self,run,state):
        self.run=run
        self.state=state
        self.q=0

    def exchange(self,messages,kind):
        from backend import zframe
        def next_id():
            self.q+=1
            if (self.run/f'q{self.q:03d}.intent.json').exists() and not (self.run/f'q{self.q:03d}.json.zst').exists():
                raise RuntimeError(f'unresolved HTTP transaction {self.q}; no automatic resampling')
            return self.q
        def send(payload):
            event=self.run/f'q{self.q:03d}.json.zst'
            intent=self.run/f'q{self.q:03d}.intent.json'
            if event.exists():
                old=read_zframe(event)
                if old['request']!=payload or old.get('error'):
                    raise RuntimeError(f'cannot reuse failed or different HTTP transaction {self.q}')
                return old['http_status'],old['response_headers'],old['response']
            if intent.exists():
                raise RuntimeError(f'unresolved HTTP transaction {self.q}; no automatic resampling')
            write(intent,dict(q=self.q,kind=kind,request_sha256=digest(payload),unix=time.time()))
            return post(payload)
        def persist(event):
            path=self.run/f'q{self.q:03d}.json.zst'
            if path.exists():
                return
            raw=json.dumps(event,ensure_ascii=False).encode()
            tmp=path.with_suffix('.tmp')
            tmp.write_bytes(zframe(raw))
            tmp.replace(path)
            meta={k:v for k,v in event.items() if k not in ('request','response','response_headers')}
            meta.update(max_tokens=event['request']['max_tokens'],seed=event['request']['seed'],
                        evidence=path.name,request_sha256=digest(event['request']))
            add_line(self.run/'http.jsonl',meta)
        return request_model(messages,kind,self.state['seed'],send,persist,next_id)

def candidate(b,folder,msg,current,state):
    """Classify one logical proposal; persist raw text before any native call."""
    initial=snapshot(b.p.tree,b.ids)
    current_state=initial
    dsl=None
    seen=set(state['seen'])
    newkeys=[]
    details={'decision':None,'parser_form':None,'bindings':[],'prefix_calls':[],'candidate_text':None}
    def finish(rec):
        reason=rec['feedback']
        if 'Current computation IDs and loop levels' not in reason:
            reason=feedback(reason,current_state)
        details.update(record=rec,feedback=reason,newkeys=newkeys,state_visible=visible(current_state),
                       A=int(details['candidate_text'] is not None))
        return details
    def reject(status,reason):
        return finish(b.record_reject(folder,dsl or '',status,reason))
    if msg is None:
        details['first_failure']='truncation'
        return reject('no_proposal','Both optimization responses ended at their length limit.')
    try:
        proposal=parse_reply(msg)
        details.update(parser_form=proposal.form,decision=proposal.decision)
    except ProposalError as exc:
        dsl=getattr(exc,'candidate_body',None)
        details.update(first_failure='format',parser_error=str(exc),parser_form=getattr(exc,'form',None),
                       candidate_text=dsl)
        if not dsl:
            return reject('no_proposal',str(exc))
        key='malformed:'+''.join(dsl.lower().split())
        if key in seen:
            return reject('duplicate','Repeated invalid text. '+str(exc))
        newkeys.append(key)
        return reject('format_invalid',str(exc))
    if proposal.decision=='STOP':
        return reject('stop','Planner explicitly requested STOP.')
    dsl=proposal.dsl
    details['candidate_text']=dsl
    textkey='text:'+dsl
    if textkey in seen:
        return reject('duplicate','Repeated concrete proposal.')
    newkeys.append(textkey)
    try:
        decision=validate_decision(proposal,current)
        details['decision']=decision
    except ProposalError as exc:
        details['first_failure']='interface'
        return reject('decision_invalid',str(exc))
    try:
        s,current_state,traces,calls,shape=bind(b.p,b.ids,proposal)
    except BindingError as exc:
        details.update(first_failure='native_illegal' if exc.outcome=='illegal' else 'binding',
                       bindings=exc.steps,prefix_calls=exc.calls)
        current_state=exc.state
        return reject(exc.outcome,str(exc))
    ast='ast:'+str(s)
    skeleton=digest(shape)
    details.update(bindings=traces,prefix_calls=calls,canonical=str(s),
                   skeleton_id=skeleton,skeleton=shape,parent_skeleton_id=state.get('current_skeleton'))
    if ast in seen:
        return reject('duplicate','Repeated native canonical AST.')
    if decision=='TUNE_PARAMETERS' and state.get('current_skeleton')!=skeleton:
        details['first_failure']='interface'
        return reject('decision_invalid','Rebinding changed the target lineage of the current skeleton.')
    newkeys.append(ast)
    # The result may already be durable if a previous process finished native
    # evaluation before it could commit the planner transaction.
    native_path=folder/'candidate.json'
    if native_path.exists():
        rec=read(native_path)
        if rec.get('key')!=ast or rec.get('proposal')!=dsl:
            raise RuntimeError('partial candidate record does not match its original proposal')
    else:
        rec=b.evaluate_bound(s,folder,proposal=dsl,canonical_key=ast)
    details.update(active_dsl=dsl,active_decision=decision)
    if rec['outcome']!='ran':
        details['first_failure']=rec['outcome']
    return finish(rec)

def run_one(args):
    from backend import Backend
    from measure import guard
    run=args.out.resolve()
    base=ROOT/'P0.5/runs'
    if run.parent!=base.resolve():
        raise ValueError(f'choose a new direct child of {base}')
    if not args.resume:
        run.mkdir(exist_ok=False)
    elif not (run/'checkpoint.json').exists():
        raise ValueError('--resume requires an existing checkpoint')
    lock=(run/'planner.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    os.chdir(run)
    checkpoint=run/'checkpoint.json'
    prompt=system_prompt()
    config=dict(stage='P0.5',kernel=args.kernel,size=args.size,seed=args.seed,budget=args.budget,
                proposal_cap=100,prompt_sha256=digest(prompt),endpoint=os.environ['BASE_URL'],
                model=os.environ.get('LLM_ID','p0-qwen'))
    if args.resume:
        state=read(checkpoint)
        if any(state.get(k)!=v for k,v in config.items()):
            raise RuntimeError('frozen configuration changed on resume')
        if state.get('completed'):
            print(state['stop'],flush=True)
            return
    else:
        state=dict(**config,P=0,T=0,A=0,S=0,B=0,E=0,V=0,Q=0,Q_init=0,Q_opt=0,
                   started_unix=time.time(),seen=[],history=[],analysis=None,current=None,current_skeleton=None)
        write(checkpoint,state)
        (run/'system-prompt.txt').write_text(prompt)
    j=HTTPJournal(run,state)
    j.q=state['Q']
    def save():
        state.update(Q=j.q,H_s=time.time()-state['started_unix'])
        write(checkpoint,state)
    b=None
    try:
        b=Backend(args.kernel,args.seed,run,size=args.size)
        base_rec=b.baseline()
        if base_rec['outcome']!='ran':
            raise RuntimeError(f'unscheduled baseline: {base_rec["feedback"]}')
        origin=visible(snapshot(b.p.tree,b.ids))
        context=f"Original loop nest:\n{b.nest}\nInitial comp IDs, levels and roles: {json.dumps(origin)}\nVerified unscheduled median: {base_rec['latency_ms']} ms."
        def messages(content):
            return [dict(role='system',content=prompt),dict(role='user',content=content)]
        if state['analysis'] is None:
            state['analysis']=j.exchange(messages(context+'\nAnalyze this loop nest and dependencies. Do not propose a schedule yet.'),'init')
            if state['analysis'] is None:
                state['analysis']='[initial analysis truncated twice; no completed analysis]'
            state['Q_init']=j.q
            save()
        while state['T']<args.budget and state['P']<state['proposal_cap'] and not state.get('stop'):
            guard()
            seq=state['P']+1
            folder=run/f'p{seq:03d}'
            folder.mkdir(exist_ok=True)
            txn=folder/'planner.json'
            start_q=j.q
            if txn.exists():
                row=read(txn)
                if row['p']!=seq or row['q_prior']!=j.q:
                    raise RuntimeError('inconsistent pending proposal ledger')
                j.q=row['q_after']
            else:
                current=parse_reply(state['current']) if state['current'] else None
                content=(context+'\nInitialization analysis:\n'+state['analysis']+
                         '\nLast completely bound active skeleton (full DSL and id): '+str(state['current'])+' '+str(state.get('current_skeleton'))+
                         '\nRecent results (proposal, outcome, verified time if available): '+json.dumps(state['history'][-10:])+
                         '\nLast compiler feedback: '+state.get('feedback','Initial tree shown above.')+
                         '\nReturn the next decision and full schedule, or STOP.')
                msg=j.exchange(messages(content),'opt')
                details=candidate(b,folder,msg,current,state)
                row=dict(**details,p=seq,q_prior=start_q,q_after=j.q)
                write(txn,row)
            rec=row['record']
            state['Q_opt']+=1
            state['P']=seq
            state['T']+=rec['T']
            state['A']+=row['A']
            for k in ('S','B','E','V'):
                state[k]+=rec.get(k,0)
            state['S']+=len(row['prefix_calls'])
            state['feedback']=row['feedback']
            state['history'].append([row['candidate_text'],rec['outcome'],rec.get('latency_ms'),rec.get('paired_speedup')])
            state['seen']=sorted(set(state['seen']).union(row['newkeys']))
            if row.get('active_dsl'):
                state.update(current=row['active_dsl'],current_skeleton=row['skeleton_id'])
            if rec['outcome']=='stop':
                state['stop']='MODEL_STOP'
            save()
            print(f'{args.kernel} P{seq} Q{j.q} T{state["T"]} {rec["outcome"]}',flush=True)
        if not state.get('stop'):
            state['stop']='T10' if state['T']==args.budget else 'PROPOSAL_CAP'
        save()
        if not (run/'confirmation/result.json').exists():
            b.confirm()
        save()
        events=[json.loads(line) for line in (run/'http.jsonl').read_text().splitlines()]
        rows=[read(p) for p in sorted(run.glob('p*/planner.json'))]
        summary={k:state[k] for k in ('kernel','size','seed','T','P','Q','Q_init','Q_opt','A','S','B','E','V','H_s','stop')}
        summary.update(Q_http=len(events),Q_opt_http=sum(e['kind']=='opt' for e in events),
                       first_failures=Counter(r.get('first_failure') for r in rows if r.get('first_failure')),
                       outcomes=Counter(r['record']['outcome'] for r in rows),
                       truncated_http=sum(e['finish_reason']=='length' for e in events),
                       retries=sum(e['attempt']>1 for e in events),
                       prompt_tokens=sum(e['prompt_tokens'] or 0 for e in events),
                       completion_tokens=sum(e['completion_tokens'] or 0 for e in events),
                       confirmation=read(run/'confirmation/result.json'))
        write(run/'summary.json',summary)
        state['completed']=True
        save()
    except BaseException:
        # Keep the last *committed* Q pointer. HTTP receipts beyond it will be
        # replayed (same prompt and payload) by an explicit --resume.
        write(run/'interruption.json',dict(unix=time.time(),q_in_memory=j.q,error=traceback.format_exc()))
        raise
    finally:
        if b:
            b.close()
        lock.close()

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--kernel',choices=('gemm','cholesky'),required=True)
    cli.add_argument('--size',choices=('LARGE',),default='LARGE')
    cli.add_argument('--seed',type=int,choices=(11,),default=11)
    cli.add_argument('--budget','--T',type=int,choices=(10,),default=10)
    cli.add_argument('--out',type=Path,required=True)
    cli.add_argument('--resume',action='store_true')
    args=cli.parse_args()
    sys.path.insert(0,str(ROOT/'P0.5/evaluator'))
    run_one(args)

