"""P0.5 plain-text interface and auditable, bounded API transactions."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import time

import yaml

ROOT = Path(__file__).resolve().parents[2]
OPS = {k.lower():(k,s) for k,s in {
    'Parallelize':'L', 'Reverse':'L', 'Interchange':'LL', 'Skew':'LL',
    'Fuse':'CL', 'Tile2D':'LLNN', 'Tile3D':'LLLNNN','Unroll':'LN'}.items()}
DECISIONS = 'NEW_SKELETON|STRUCTURAL_MUTATE|TUNE_PARAMETERS|STOP'
DEC_LINE = re.compile(r'^\s*(?:decision\s*[:=]\s*)?('+DECISIONS+r')\s*$', re.I|re.M)
LEVEL = r'(?:L(?:-1|[0-9]+)|@[A-Za-z_][A-Za-z0-9_.]*)'
STOP = {'stop','no_further_transformations'}

class ProposalError(ValueError):
    pass

@dataclass(frozen=True)
class Action:
    comp: str
    op: str
    args: tuple
    def render(self):
        return f"{self.comp}.{self.op}({','.join(self.args)})"
    def structure(self):
        return (self.comp,self.op,tuple(a for t,a in zip(OPS[self.op.lower()][1],self.args) if t!='N'))

@dataclass
class Proposal:
    decision: str | None
    actions: tuple
    form: str
    @property
    def dsl(self):
        return '+'.join(a.render() for a in self.actions)
    @property
    def structure(self):
        return tuple(a.structure() for a in self.actions)

def commands(body):
    result=[]
    for pos, part in enumerate(body.strip().split('+'),1):
        m=re.fullmatch(r'\s*(comp[0-9]+)\s*\.\s*([A-Za-z][A-Za-z0-9]*)\s*\(([^()]*)\)\s*',part,re.I)
        if not m:
            raise ProposalError(f'action {pos} is incomplete or has unexpected text: {part.strip()[:100]}')
        comp, op, args=m.groups()
        if op.lower() not in OPS:
            raise ProposalError(f'unknown operation {op}')
        op,types=OPS[op.lower()]
        args=[a.strip() for a in args.split(',')]
        if len(args)!=len(types):
            raise ProposalError(f'{op} expects {len(types)} arguments, received {len(args)}')
        for i,(t,arg) in enumerate(zip(types,args)):
            if t=='L' and re.fullmatch(LEVEL,arg, re.I):
                args[i]=arg if arg[0]=='@' else 'L'+str(int(arg[1:]))
            elif t=='C' and re.fullmatch(r'comp[0-9]+',arg,re.I):
                args[i]=arg.lower()
            elif t=='N' and re.fullmatch(r'[+-]?\d+',arg):
                args[i]=str(int(arg))
            else:
                raise ProposalError(f'{op} argument {i+1}: expected {t}, received {arg[:64]!r}')
        result.append(Action(comp.lower(),op,tuple(args)))
    return tuple(result)

def bare_block(text):
    # Only an isolated DSL block is recoverable. A bad or unfinished adjacent
    # action must never be dropped to create a different complete candidate.
    lines=text.strip().splitlines()
    starts=[i for i,line in enumerate(lines) if re.match(r'^\s*comp[0-9]+\s*\.',line,re.I)]
    if not starts:
        return text.strip()
    begin=starts[0]
    prior='\n'.join(lines[:begin])
    if re.search(r'(?:comp\d+\s*\.|\+\s*$|\)\s*$)',prior,re.I|re.M):
        raise ProposalError('ambiguous or unfinished action before DSL block')
    return '\n'.join(lines[begin:]).strip()

def parse_reply(text):
    if not isinstance(text,str) or not text.strip():
        raise ProposalError('empty response')
    explicit=DEC_LINE.findall(text)
    if len(explicit)>1:
        raise ProposalError('multiple decision declarations')
    decision=explicit[0].upper() if explicit else None
    if decision and decision!='STOP':
        text=DEC_LINE.sub('',text)
    elif decision=='STOP' and text.strip().upper() in ('STOP','DECISION: STOP','DECISION=STOP'):
        return Proposal('STOP',(),'decision')
    opens=list(re.finditer(r'<schedule\s*>',text,re.I))
    closes=list(re.finditer(r'</schedule\s*>',text,re.I))
    if len(opens)==len(closes)==1 and opens[0].end()<=closes[0].start():
        body=text[opens[0].end():closes[0].start()]
        outside=text[:opens[0].start()]+'\n'+text[closes[0].end():]
        if re.search(r'(?m)^\s*comp\d+\s*\.',outside,re.I):
            raise ProposalError('second DSL proposal outside schedule block')
        form='tag'
    elif not opens and len(closes)==1 and not text[closes[0].end():].strip():
        body=bare_block(text[:closes[0].start()]); form='missing_open'
    elif opens or closes or re.search(r'</?\s*schedule\b',text,re.I):
        raise ProposalError('unpaired, malformed or multiple schedule tags')
    else:
        fence=chr(96)*3
        matches=list(re.finditer(r'^'+fence+r'[^\n]*\n(.*?)^'+fence+r'\s*$',text,re.M|re.S)) if text.count(fence)==2 else []
        if matches:
            body=matches[0].group(1); form='fence'
            outside=text[:matches[0].start()]+'\n'+text[matches[0].end():]
            if re.search(r'(?m)^\s*comp\d+\s*\.',outside,re.I):
                raise ProposalError('second DSL proposal outside fence')
        elif fence in text:
            raise ProposalError('ambiguous or incomplete code fences')
        else:
            body=bare_block(text); form='bare'
    if body.strip().lower() in STOP:
        if decision not in (None,'STOP'):
            raise ProposalError('non-STOP decision has STOP body')
        return Proposal('STOP',(),form)
    if decision=='STOP':
        raise ProposalError('STOP conflicts with proposed schedule')
    try:
        actions=commands(body)
    except ProposalError as exc:
        if body.strip() and (form in ('tag','missing_open','fence') or re.match(r'comp[0-9]+\s*\.',body,re.I)):
            exc.candidate_body=body
            exc.form=form
        raise
    return Proposal(decision,actions,form)

def validate_decision(proposal, current):
    if proposal.decision=='STOP':
        return 'STOP'
    same=current is not None and current.structure==proposal.structure
    # Legacy full DSL with no decision uses a deterministic adapter.
    decision=proposal.decision or ('TUNE_PARAMETERS' if same else 'NEW_SKELETON')
    if decision=='TUNE_PARAMETERS' and not same:
        raise ProposalError('TUNE_PARAMETERS requires the current skeleton, changing only numerical factors')
    if decision=='STRUCTURAL_MUTATE' and (current is None or same):
        raise ProposalError('STRUCTURAL_MUTATE requires an active skeleton and a structural edit')
    return decision

def system_prompt(target_path=None, execution_path=None):
    target=Path(target_path or ROOT/'target_profile.yaml').read_text()
    execution=Path(execution_path or ROOT/'P0.5/execution_profile.yaml').read_text()
    t=yaml.safe_load(target)['target_profile']
    x=yaml.safe_load(execution)['execution_profile']
    return f"""You are scheduling a C loop nest for Tiramisu. Minimize verified paired runtime on the actual target below.
Analyze only if asked for initialization. For each proposal reply with exactly one decision line and one complete <schedule>...</schedule> block. STOP alone ends the run.
Use NEW_SKELETON for a fresh structure, STRUCTURAL_MUTATE for a structural edit to the current skeleton, or TUNE_PARAMETERS for new numerical tile/unroll factors on the current skeleton. Supply the full schedule from the initial loop nest each time. You control parameters. STOP when exploration should end.
Join actions with +. Use the actual comp IDs in the supplied state. Actions use compID.Operation(arguments). Supported signatures: Fuse(other_comp,L), Interchange(L,L), Parallelize(L), Tile2D(L,L,factor,factor), Tile3D(L,L,L,factor,factor,factor), Unroll(L,factor), Skew(L,L), Reverse(L). Positive factors are integers. The compiler solves skew factors. Parallelize targets an outer L0 or L1. Unroll is last for its computation. Tile adjacent levels in order.
Each L index refers to the current tree AFTER earlier actions in this proposal. L-1 denotes the current innermost loop. @role refers to a stable per-computation role printed in the state. Tiling creates .outer and .inner role suffixes. The state displays the initial tree and most recent valid prefix. Recover using the computation IDs and current levels shown. Never infer legality or timings.
Effective target: {t['cpu_model']}, {x['num_threads']} benchmark threads, SIMD {t['simd_width_bytes_effective']} B, L1D {t['l1d_bytes_per_core']//1024} KiB/core, L2 {t['l2_bytes_per_core']//2**20} MiB/core, shared L3 {t['l3_bytes']//2**20} MiB. Compiler target {t['compiler_target']}.
Frozen target profile:
{target}
Frozen execution profile:
{execution}"""

def write(path,value):
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=1,default=str)+'\n')
    tmp.replace(path)

def post(payload):
    import requests
    headers={'Content-Type':'application/json'}
    response=requests.post(os.environ['BASE_URL'].rstrip('/')+'/chat/completions',
                           json=payload,headers=headers,timeout=(8,200))
    try:
        body=response.json()
    except ValueError:
        body={'body':response.text}
    return response.status_code,dict(response.headers),body

def request_model(messages,kind,seed,send,persist,next_id):
    limits={'init':(1024,1536),'opt':(512,768)}[kind]
    for attempt,limit in enumerate(limits):
        q=next_id()
        payload=dict(model=os.environ.get('LLM_ID','p0-qwen'),messages=messages,temperature=1.0,top_p=1.0,
                     seed=seed+q-1,max_tokens=limit,chat_template_kwargs={'enable_thinking':False})
        event=dict(q=q,kind=kind,attempt=attempt+1,request=payload,started_unix=time.time(),
                   request_id=None,finish_reason=None,prompt_tokens=None,completion_tokens=None)
        start=time.monotonic()
        try:
            status,headers,body=send(payload)
            event.update(http_status=status,response=body,response_headers=headers,request_id=body.get('id') or headers.get('x-request-id'))
            if status!=200:
                raise RuntimeError(f'HTTP {status}: {str(body)[:300]}')
            choice=body['choices'][0]
            usage=body.get('usage') or {}
            event.update(finish_reason=choice['finish_reason'],prompt_tokens=usage.get('prompt_tokens'),
                         completion_tokens=usage.get('completion_tokens'))
            if choice['finish_reason']=='length':
                continue
            if choice['finish_reason']!='stop':
                raise RuntimeError(f'unusable API finish reason {choice["finish_reason"]}')
            answer=choice['message']['content']
            if not isinstance(answer,str):
                raise ValueError('response content is not text')
            return answer
        except Exception as exc:
            event['error']=f'{type(exc).__name__}: {exc}'
            raise
        finally:
            event['seconds']=time.monotonic()-start
            persist(event)
    return None

