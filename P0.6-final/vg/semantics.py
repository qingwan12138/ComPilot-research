"""Decision semantics and a logical request with bounded length retry. No model/backend side effects on import."""
from pathlib import Path
import json,os,re,sys,time
P=Path(__file__).resolve().parents[1]; ROOT=P.parent
sys.path.append(str(ROOT/'P0.5/planner'))
from protocol import ProposalError,Proposal,OPS,parse_reply
DECISIONS={'NEW_SKELETON','STRUCTURAL_MUTATE','TUNE_PARAMETERS','STOP'}
class DecisionError(ValueError):pass
# Extract metadata only outside the schedule. Preserve the original declaration and original reply.
META=re.compile(r'^\s*(?:(?:\*{0,2}decision\*{0,2}\s*[:=]\s*\*{0,2}([^\n<]+?)\*{0,2})|(?:<decision>\s*([^<>\n]+?)\s*</decision>)|(NEW_SKELETON|STRUCTURAL_MUTATE|TUNE_PARAMETERS|STOP))\s*$',re.M|re.I)
BLOCK=re.compile(r'(<schedule\s*>[\s\S]*?</schedule\s*>)',re.I)
def parse_output(text):
    if not isinstance(text,str) or not text.strip():raise ProposalError('empty response')
    tags=[];labels=[]
    def collect(m):
        tags.append(m.group(0).strip());labels.append(next(x for x in m.groups() if x).strip().upper());return ''
    parts=BLOCK.split(text); cleaned=''.join(t if i%2 else META.sub(collect,t) for i,t in enumerate(parts))
    label=None if not labels else (labels[0] if len(labels)==1 else '__MULTIPLE__')
    raw='\n'.join(tags) if tags else None
    if not cleaned.strip() and label=='STOP':p=Proposal('STOP',(),'decision')
    else:p=parse_reply(cleaned)
    return p,label,raw

def numeric(proposal):
    return tuple((i,j,int(a)) for i,act in enumerate(proposal.actions) for j,(t,a) in enumerate(zip(OPS[act.op.lower()][1],act.args)) if t=='N')

def validate_decision(declared,proposal,current=None,*,skeleton=None,current_skeleton=None):
    if declared not in DECISIONS:raise DecisionError('missing, unknown or ambiguous decision')
    if declared=='STOP':
        if proposal.actions:raise DecisionError('STOP cannot contain transformations')
        return declared
    if not proposal.actions or proposal.decision=='STOP':raise DecisionError('action sequence required for non-STOP decision')
    if (skeleton is None)!=(current_skeleton is None) and current is not None:
        raise DecisionError('both canonical skeletons must be supplied for a bound comparison')
    same=current is not None and (skeleton==current_skeleton if skeleton is not None else proposal.structure==current.structure)
    if declared=='NEW_SKELETON' and same:raise DecisionError('NEW_SKELETON must change structure')
    if declared=='STRUCTURAL_MUTATE' and (current is None or same):raise DecisionError('mutation requires an active skeleton and a structural change')
    if declared=='TUNE_PARAMETERS':
        if not same:raise DecisionError('parameter tuning must preserve structure')
        if numeric(proposal)==numeric(current):raise DecisionError('parameter tuning must change a numeric slot')
    return declared

def request_model(messages,kind,seed,send,persist,next_id,*,logical_id,extra=None):
    limits={'init':(1024,1536),'opt':(512,768)}[kind]
    for attempt,limit in enumerate(limits,1):
        q=next_id()
        payload=dict(model=os.environ.get('LLM_ID','p0-qwen'),messages=messages,temperature=1.0,top_p=1.0,
                     seed=seed,max_tokens=limit,chat_template_kwargs={'enable_thinking':False})
        for key,val in (extra or {}).items():
            if key in payload:raise ValueError(f'cannot override frozen field {key}')
            payload[key]=val
        event=dict(q=q,http_id=q,logical_id=logical_id,logical_seed=seed,http_seed=payload['seed'],kind=kind,attempt=attempt,request=payload,
                   started_unix=time.time(),request_id=None,finish_reason=None,prompt_tokens=None,completion_tokens=None)
        start=time.monotonic()
        try:
            status,headers,body=send(payload)
            event.update(http_status=status,response=body,response_headers=headers,request_id=body.get('id') or headers.get('x-request-id'))
            if status!=200:raise RuntimeError(f'HTTP {status}: {str(body)[:350]}')
            choice=body['choices'][0];usage=body.get('usage') or {}
            event.update(finish_reason=choice['finish_reason'],prompt_tokens=usage.get('prompt_tokens'),completion_tokens=usage.get('completion_tokens'))
            if choice['finish_reason']=='length':continue
            if choice['finish_reason']!='stop':raise RuntimeError(f'unusable finish reason {choice["finish_reason"]}')
            text=choice['message']['content']
            if not isinstance(text,str):raise ValueError('non-text response')
            return text
        except Exception as exc:
            event['error']=repr(exc);raise
        finally:
            event['seconds']=time.monotonic()-start;persist(event)
    return None
