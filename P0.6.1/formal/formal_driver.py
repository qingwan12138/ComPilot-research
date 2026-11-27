"""P0.6.1 seed-11 LARGE planner, using the frozen P0.5 evaluator and HTTP journal."""
import argparse
from collections import Counter
import fcntl
import json
import os
from pathlib import Path
import sys
import time
import traceback

P06 = Path(__file__).resolve().parents[1]
ROOT = P06.parent
P05 = ROOT / "P0.5"
sys.dont_write_bytecode = True
FROZEN = ROOT / "P0.6-final"
sys.path[:0] = [str(P06), str(P06/"scope"), str(FROZEN/"vg"), str(FROZEN/"formal")]
sys.path.extend([str(P05 / "planner"), str(P05 / "evaluator"), str(ROOT / "reference/src")])

from binding import bind, BindingError, feedback, snapshot, visible
from semantics import parse_arm, parse_output, precheck, classify, DecisionError, DuplicateError
from journal import Journal
from loop import digest, read
from prompts import continue_optimization_messages
from protocol import ProposalError, write

# reference/config.yaml and reference/src/compilot.py (response_id begins at 2)
REFERENCE_MIN = 30
MIN_T = min(REFERENCE_MIN, 10)
REFERENCE_MAX = 50
PROPOSAL_CAP = REFERENCE_MAX - 2
DATA = Path("/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.6.1/formal")

def configure_backend(kernel):
    import backend
    import measure
    # Keep source, wrapper, oracle, verifier, timer and global timing lock frozen.
    # Only mutable evaluator scratch/retention and its run containment root move.
    if measure.VERIFY != P05 / "verify":
        raise RuntimeError("frozen verifier directory changed")
    if kernel == "cholesky":
        # Frozen verifier opens its existing lock a+b and would build a missing
        # LARGE cache. Require every existing seed-specific input/lock instead.
        cache = DATA.parent.parent / "P0.5/verify/cache"
        stem = "function_cholesky_LARGE"
        paths = [cache / (stem + ".timing.bin")]
        for seed in (11, 47011):
            paths.extend(cache / (stem + f".verify.{seed}." + suffix)
                         for suffix in ("bin", "bin.lock", "json"))
        if any(not p.is_file() for p in paths):
            raise RuntimeError("missing frozen Cholesky input file or lock")
    import coordinates
    coordinates.CACHE = DATA.parent/'formal-observers'/kernel
    DATA.mkdir(parents=True,exist_ok=True)
    backend.P05 = P06
    backend.DATA = measure.DATA = DATA
    return backend.Backend

def stop_event(state):
    attempts = state["stop_attempts"]
    early = state["T"] < MIN_T
    idx = len(attempts) % len(continue_optimization_messages) if early else None
    return dict(p=state["P"] + 1, T=state["T"], min_T=MIN_T, accepted=not early,
                outcome="stop_attempt" if early else "stop", continuation_index=idx,
                continuation=continue_optimization_messages[idx] if early else None)

def next_content(context, state):
    content = (context + '\nInitialization analysis:\n' + state['analysis'] +
               '\nLast completely bound active skeleton (full DSL and id): ' +
               str(state['current']) + ' ' + str(state.get('current_skeleton')) +
               '\nRecent results (proposal, outcome, verified time if available): ' +
               json.dumps(state['history'][-10:]) +
               '\nLast compiler feedback: ' + state.get('feedback','Initial tree shown above.') +
               ('\nReturn the next decision and full schedule, or STOP.' if state['arm']=='B' else '\nReturn the next full schedule, or STOP.'))
    if state.get("continuation"):
        content += '\n' + state["continuation"]
    return content

def candidate(b,folder,msg,state):
    """Classify one logical proposal; persist raw text before any native call."""
    initial=snapshot(b.p.tree,b.ids)
    current_state=initial
    arm=state['arm']
    dsl=None
    seen=set(state['seen'])
    newkeys=[]
    details={'raw_decision_tag':None,'declared_decision':None,'inferred_decision':None,'decision_inferred':None,'decision_reason':None,'decision':None,'parser_form':None,'bindings':[],'prefix_calls':[],'candidate_text':None}
    details.update(decision_audit='unassessable',decision_phase=None,derived_decision=None,
                   explicit_correct=None,active_before=state.get('current'),
                   parent_skeleton_id=state.get('current_skeleton'))
    def decision_status(status,phase):
        details.update(decision_audit=status,decision_phase=phase,
                       explicit_correct=(status=='correct') if arm=='B' and status in ('correct','incorrect') else None)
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
        proposal,declared,raw=parse_arm(msg,arm)
        details.update(parser_form=proposal.form,raw_decision_tag=raw,declared_decision=declared)
    except ProposalError as exc:
        dsl=getattr(exc,'candidate_body',None)
        details.update(first_failure='format',raw_decision_tag=getattr(exc,'raw_decision_tag',None),parser_error=str(exc),parser_form=getattr(exc,'form',None),
                       candidate_text=dsl)
        if not dsl:
            return reject('no_proposal',str(exc))
        key='malformed:'+''.join(dsl.lower().split())
        if key in seen:
            return reject('duplicate','Repeated invalid text. '+str(exc))
        newkeys.append(key)
        return reject('format_invalid',str(exc))
    dsl=proposal.dsl
    details['candidate_text']=dsl or None
    try:
        precheck(arm,declared,proposal,state.get('current') is not None)
    except DecisionError as exc:
        details['first_failure']='decision_precheck'
        decision_status('incorrect','pre_bind')
        key='bad-declaration:'+str(declared)+':'+dsl
        if key in seen:
            return reject('duplicate',str(exc))
        newkeys.append(key)
        return reject('decision_invalid',str(exc))
    if proposal.decision=='STOP':
        decision_status('correct' if arm=='B' else 'derived','stop')
        details['derived_decision']='STOP' if arm=='Bprime' else None
        event=stop_event(state)
        details.update(decision='STOP',inferred_decision='STOP',decision_inferred=False,decision_reason='explicit stop',
                       stop_attempt=event)
        # Keep the backend's native STOP denominator and GC unchanged. The
        # planner ledger separately records whether the STOP request was accepted.
        return reject('stop','Planner explicitly requested STOP.')
    dsl=proposal.dsl
    details['candidate_text']=dsl
    textkey='text:'+dsl
    if textkey in seen:
        details['first_failure']='duplicate'
        return reject('duplicate','Repeated concrete proposal.')
    newkeys.append(textkey)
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
    current=parse_output(state['current'])[0] if state['current'] else None
    try:
        decision=classify(arm,declared,proposal,current,skeleton,state.get('current_skeleton'),
                          canonical=str(s),current_canonical=state.get('current_canonical'))
    except DuplicateError as exc:
        details['first_failure']='duplicate'
        return reject('duplicate',str(exc))
    except DecisionError as exc:
        details['first_failure']='decision_postbind'
        decision_status('incorrect','post_bind')
        return reject('decision_invalid',str(exc))
    if ast in seen:
        details['first_failure']='duplicate'
        return reject('duplicate','Repeated native canonical AST.')
    decision_status('correct' if arm=='B' else 'derived','post_bind')
    details.update(decision=decision,decision_inferred=arm=='Bprime',
                   inferred_decision=decision if arm=='Bprime' else None,
                   derived_decision=decision if arm=='Bprime' else None,
                   decision_reason='derived from bound AST' if arm=='Bprime' else 'declaration consistent with bound AST',
                   decision_evidence='native_bound_skeleton')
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
    details.update(active_dsl=dsl,active_decision=details['decision'])
    if rec['outcome']!='ran':
        details['first_failure']=rec['outcome']
    return finish(rec)

def run_one(args):
    Backend=configure_backend(args.kernel)
    from measure import guard
    run=args.out.resolve()
    expected=P06/'formal'/f'P061-{args.arm}-{args.kernel}-LARGE-s11'
    if run!=expected:
        raise ValueError(f'expected new fixed run path {expected}')
    if not args.resume:
        run.mkdir(exist_ok=False)
    elif not (run/'checkpoint.json').exists():
        raise ValueError('--resume requires an existing checkpoint')
    lock=(run/'planner.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    os.chdir(run)
    checkpoint=run/'checkpoint.json'
    if os.sched_getaffinity(0)!=set(range(4,10)):
        raise RuntimeError('formal build worker requires taskset -c 4-9')
    prompt_path=FROZEN/'interface/prompts/B.txt' if args.arm=='B' else P06/'interface/Bprime.txt'
    prompt=prompt_path.read_text()
    config=dict(stage='P0.6.1',arm=args.arm,kernel=args.kernel,size=args.size,seed=args.seed,budget=args.budget,
                proposal_cap=PROPOSAL_CAP,min_T=MIN_T,reference_min_nb_suggestions=REFERENCE_MIN,
                reference_max_llm_responses=REFERENCE_MAX,continuations_sha256=digest(continue_optimization_messages),
                prompt_sha256=digest(prompt),endpoint=os.environ['BASE_URL'],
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
                   started_unix=time.time(),seen=[],history=[],bound_history=[],stop_attempts=[],continuation=None,analysis=None,current=None,current_skeleton=None)
        write(checkpoint,state)
        (run/'system-prompt.txt').write_text(prompt)
    j=Journal(run,state,args.arm)
    j.q=state['Q']
    def save():
        state.update(Q=j.q,H_s=time.time()-state['started_unix'])
        write(checkpoint,state)
    b=None
    try:
        b=Backend(args.kernel,args.seed,run,size=args.size,profile=P05/'execution_profile.yaml')
        base_rec=b.baseline()
        if base_rec['outcome']!='ran':
            raise RuntimeError(f'unscheduled baseline: {base_rec["feedback"]}')
        origin=visible(snapshot(b.p.tree,b.ids))
        context=f"Original loop nest:\n{b.nest}\nInitial comp IDs, levels and roles: {json.dumps(origin)}\nVerified unscheduled median: {base_rec['latency_ms']} ms."
        from scope_summary import scope_prompt
        context += "\n\n" + scope_prompt(b.p.tree,b.ids)
        (run/"initial-context.txt").write_text(context)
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
                content=next_content(context,state)
                msg=j.exchange(messages(content),'opt')
                details=candidate(b,folder,msg,state)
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
            state['history'].append([row['candidate_text'],row.get('stop_attempt',{}).get('outcome',rec['outcome']),rec.get('latency_ms'),rec.get('paired_speedup')])
            state['seen']=sorted(set(state['seen']).union(row['newkeys']))
            if row.get('active_dsl'):
                state.update(current=row['active_dsl'],current_skeleton=row['skeleton_id'],current_canonical=row['canonical'])
                state['bound_history'].append({k:row[k] for k in ('skeleton_id','skeleton','candidate_text')})
            state['continuation']=None
            event=row.get('stop_attempt')
            if event:
                state['stop_attempts'].append(event)
                state['continuation']=event['continuation']
                if event['accepted']:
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
        summary={k:state[k] for k in ('arm','kernel','size','seed','T','P','Q','Q_init','Q_opt','A','S','B','E','V','H_s','stop')}
        summary.update(explicit_correct=sum(r['explicit_correct'] is True for r in rows),
                       explicit_assessable=sum(r['explicit_correct'] is not None for r in rows),
                       decision_audit_counts=Counter(r['decision_audit'] for r in rows),
                       derived_decisions=Counter(r['derived_decision'] for r in rows if r['derived_decision']),
                       min_T=MIN_T,proposal_cap=PROPOSAL_CAP,stop_attempts=state['stop_attempts'],
                       raw_decision_tags=Counter(r['raw_decision_tag'] or '<missing>' for r in rows),
                       inferred_decisions=Counter(r['inferred_decision'] or '<unbound>' for r in rows),
                       decision_inference_count=sum(r.get('decision_inferred') is True for r in rows),
                       planner_outcomes=Counter(r.get('stop_attempt',{}).get('outcome',r['record']['outcome']) for r in rows),
                       Q_http=len(events),Q_opt_http=sum(e['kind']=='opt' for e in events),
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
    cli.add_argument('--arm',choices=['B','Bprime'],required=True)
    cli.add_argument('--kernel',choices=('gemm','cholesky'),required=True)
    cli.add_argument('--size',choices=('LARGE',),default='LARGE')
    cli.add_argument('--seed',type=int,choices=(11,),default=11)
    cli.add_argument('--budget','--T',type=int,choices=(10,),default=10)
    cli.add_argument('--out',type=Path,required=True)
    cli.add_argument('--resume',action='store_true')
    args=cli.parse_args()
    run_one(args)

