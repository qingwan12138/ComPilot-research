"""Freeze as-of states, prompt deltas and request order without a live model."""
import difflib
import hashlib
import json
import random
import re
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.6-final/interface')
sys.path.append(str(ROOT/'P0.5/planner'))
sys.path.append(str(ROOT/'P0.6/planner'))
from loop import digest,read_zframe
from interface06 import HARDWARE_START,HARDWARE_END,hardware_block,reference_system_prompt
from protocol import system_prompt,write

ARMS = ['A','B','C','D','R',"R'"]
# The two .* spans place no DSL/identifier/operation/parameter constraints on either body.
# Use explicit newline alternatives because the installed structured backend compiles regex to grammar.
def unrestricted_until(first, suffix):
    """Allow arbitrary multiline content up to the first exact reserved delimiter."""
    f = r'\n' if first == '\n' else first
    parts = [re.escape(suffix[:n]) + '[^'+f+re.escape(ch)+'][^'+f+']*'
             for n,ch in enumerate(suffix)]
    parts.extend(re.escape(suffix[:n]) for n in range(1,len(suffix)))
    return '[^'+f+']*('+f+'('+'|'.join(parts)+')?)*'
WRAPPER = ('Reasoning:'+unrestricted_until('\n','Decision:')+
           r'\nDecision:[ \t]*(NEW_SKELETON|STRUCTURAL_MUTATE|TUNE_PARAMETERS|STOP)[ \t]*\n[ \t\r\n]*<schedule>'+
           unrestricted_until('<','/schedule>')+'</schedule>')
EXAMPLES = """
For an optimization reply, separate Reasoning, Decision and Schedule physically as shown. Keep all reasoning before Decision, and only the complete proposal inside <schedule>. The following paired inputs and outputs refer exclusively to independent toy computations comp91 and comp92. Use the IDs and legal levels in the actual state when answering.

Toy input: comp91 has an independent outer row loop with an inner column loop. No active schedule.
Reasoning: Try threading rows.
Decision: NEW_SKELETON
<schedule>comp91.Parallelize(L0)</schedule>

Toy input: start from comp91.Parallelize(L0), then change the independent inner traversal order.
Reasoning: Keep threading and reverse the inner traversal.
Decision: STRUCTURAL_MUTATE
<schedule>comp91.Parallelize(L0)+comp91.Reverse(L1)</schedule>

Toy input: comp91.Tile2D(L0,L1,4,8) is active for a rectangular toy nest. Try a different inner tile width.
Reasoning: Double the width of each tile.
Decision: TUNE_PARAMETERS
<schedule>comp91.Tile2D(L0,L1,4,16)</schedule>

Toy input: comp91 and comp92 have separate, conformable outer loops. No active schedule.
Reasoning: Try sharing the outer loop.
Decision: NEW_SKELETON
<schedule>comp91.Fuse(comp92,L0)</schedule>

Toy input: comp91 has an independent three-level toy nest. No active schedule.
Reasoning: Tile all three axes and unroll the innermost tile.
Decision: NEW_SKELETON
<schedule>comp91.Tile3D(L0,L1,L2,4,8,16)+comp91.Unroll(L-1,2)</schedule>

Toy input: comp91 has two perfectly nested toy axes. No active schedule.
Reasoning: Try a new axis order ahead of skewing the pair.
Decision: NEW_SKELETON
<schedule>comp91.Interchange(L0,L1)+comp91.Skew(L0,L1)</schedule>

Toy input: finished exploring the toy transformations.
Reasoning: End this exploration.
Decision: STOP
<schedule>STOP</schedule>
"""
# P numbers index optimization requests, independent of any second HTTP attempt.
SELECTION={
 'gemm':[('P0',23,1,'initial'),('P0',23,2,'after_legal'),('P0',23,5,'after_legal'),('P05',11,2,'after_failure'),('P05',11,5,'after_failure'),('P0',23,6,'multistep_changed')],
 '2mm':[('P0',11,1,'initial'),('P0',11,2,'after_legal'),('P0',11,18,'after_legal'),('P0',11,3,'after_failure'),('P0',11,4,'multistep_changed'),('P0',11,8,'multistep_changed')],
 'jacobi2d':[('P0',23,1,'initial'),('P0',23,9,'after_legal'),('P0',23,11,'after_legal'),('P0',11,18,'after_failure'),('P0',23,8,'after_failure'),('P0',23,20,'multistep_changed')],
 'cholesky':[('P05',11,1,'initial'),('P0',11,48,'after_legal'),('P0',11,49,'after_legal'),('P05',11,2,'after_failure'),('P05',11,5,'after_failure'),('P0',11,47,'after_failure')]}
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rel(p):return str(p.relative_to(ROOT))
def diff(a,b):return ''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),fromfile='before',tofile='after'))
def save_exact(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists() and p.read_bytes()!=data: raise RuntimeError(f'frozen artifact has changed: {p}')
    if not p.exists():p.write_bytes(data)
def stable_json(p,obj):save_exact(p,(json.dumps(obj,ensure_ascii=False,indent=1)+'\n').encode())
def prompts():
    a=system_prompt()
    for p in (ROOT/'P0.5/runs').glob('*/system-prompt.txt'):assert p.read_text()==a
    r0=reference_system_prompt()
    r=r0[:r0.index(HARDWARE_START)]+hardware_block()+r0[r0.index(HARDWARE_END):]
    replace1='exactly one decision line and one complete'
    replace2='Use NEW_SKELETON for a fresh structure, STRUCTURAL_MUTATE for a structural edit to the current skeleton, or TUNE_PARAMETERS for new numerical tile/unroll factors on the current skeleton. '
    assert a.count(replace1)==a.count(replace2)==1
    rp=a.replace(replace1,'one complete').replace(replace2,'')
    return {'A':a,'B':a+EXAMPLES,'C':a,'D':a+EXAMPLES,'R':r,"R'":rp}
def context(kernel,stage,seed,p,group):
    size='MEDIUM' if stage=='P0' else 'LARGE'
    folder=(ROOT/('runs' if stage=='P0' else 'P0.5/runs')/f'{stage}-{kernel}-{size}-s{seed}')
    case=f'{folder.name}-p{p:03}'
    pg=folder/'program.json';program=read(pg)
    sources={}
    def cite(path):
        s=rel(path);sources[s]=sha(path);return s
    cite(pg)
    if stage=='P0':
        finished=[x for x in sorted(folder.glob('q*.json')) if (lambda j:j['kind']=='opt' and j.get('status')==200 and 'response' in j)(read(x))]
        packet=finished[p-1];historical_request=read(packet)['request']
    else:
        trace=read(folder/f'p{p:03}/planner.json')
        packet=folder/('q%03d.json.zst'%(trace['q_prior']+1));historical_request=read_zframe(packet)['request']
    cite(packet)
    prior=[];seen_text=set();seen_ast=set();active=None
    for i in range(1,p):
        f=folder/f'p{i:03}/candidate.json';j=read(f)
        item=dict(p=i,source=cite(f),proposal=j.get('proposal'),outcome=j['outcome'],feedback=j.get('feedback'),canonical=j.get('canonical'),latency_ms=j.get('latency_ms'))
        if stage=='P05':
            t=folder/f'p{i:03}/planner.json';tj=read(t);item.update(planner_source=cite(t),newkeys=tj.get('newkeys',[]),state_visible=tj.get('state_visible'))
            seen_text.update(k.split(':',1)[1].lower() for k in item['newkeys'] if k.startswith(('text:','malformed:')))
            seen_ast.update(k[4:] for k in item['newkeys'] if k.startswith('ast:'))
        if j.get('proposal'):seen_text.add(''.join(j['proposal'].lower().split()))
        if j.get('canonical'):seen_ast.add(j['canonical'])
        if j.get('outcome')=='ran':
            b=j['bindings'];active=dict(p=i,dsl=j['proposal'],canonical=j['canonical'],evidence=cite(f),tree=b[-1]['after'] if b else program['tree'],isl_ast=j.get('isl_ast'),steps=len(b),tree_changed=bool(b) and b[0]['before']!=b[-1]['after'])
        prior.append(item)
    if group=='initial':assert not prior
    if group=='after_legal':assert active
    if group=='after_failure':assert prior and prior[-1]['outcome']!='ran'
    if group=='multistep_changed':assert active and active['p']==p-1 and active['steps']>=2 and active['tree_changed'] and active['isl_ast']
    outcome_path=folder/f'p{p:03}/candidate.json';outcome=read(outcome_path);cite(outcome_path)
    original=historical_request['messages'][-1]['content'];neutral=original
    if stage=='P05':
        old='Return the next decision and full schedule, or STOP.'
        assert original.endswith(old);neutral=original[:-len(old)]+'Continue optimization using the output format in the system instructions.'
    roles={cid:{n:{'L'+str(i):'@'+role for i,role in enumerate(program['annotations']['computations'][n]['iterators'])} for n in names} for cid,names in program['ids'].items()}
    body=neutral+'\nInitial loop roles per computation: '+json.dumps(roles,separators=(',',':'))
    if active:
        body+='\nMost recent historically verified full schedule, including its numerical parameters: '+active['dsl']+'\nNative iteration tree for that schedule:\n'+active['isl_ast']
    else:body+='\nThere is no earlier verified full schedule. The active tree is the initial tree shown.'
    body+='\nSubmit the next complete proposal from the original loop nest.'
    return dict(context_id=case,kernel=kernel,size=size,group=group,stage=stage,p=p,history_seed=seed,program=rel(pg),source_receipt=rel(packet),source_request_sha256=digest(historical_request),original_user=original,user_delta=diff(original,body),user=body,user_sha256=digest(body),initial_tree=program['tree'],initial_role_map=roles,active=active,history=prior,seen_text=sorted(seen_text),seen_ast=sorted(seen_ast),historical_outcome=outcome['outcome'],historical_proposal=outcome.get('proposal'),historical_canonical=outcome.get('canonical'),historical_target=rel(outcome_path),P0_success_context=(stage=='P0' and outcome['outcome']=='ran'),sources=sources)
def main():
    allprompts=prompts()
    for arm,s in allprompts.items():save_exact(HERE/'prompts'/f'{arm}.txt',s.encode())
    for k,a,b in [('A-B',allprompts['A'],allprompts['B']),('A-Rprime',allprompts['A'],allprompts["R'"]),('reference-R',reference_system_prompt(),allprompts['R'])]:save_exact(HERE/'prompts'/f'{k}.diff',diff(a,b).encode())
    rows=[]
    for kernel,sels in SELECTION.items():
        for stage,seed,p,g in sels:
            c=context(kernel,stage,seed,p,g);path=HERE/'contexts'/(c['context_id']+'.json');stable_json(path,c)
            rows.append({**{k:c[k] for k in ('context_id','group','kernel','size','stage','p','P0_success_context','historical_outcome','user_sha256')},'case_sha256':sha(path)})
    assert len(set(r['user_sha256'] for r in rows))==len(rows)==24
    assert Counter(r['group'] for r in rows)==dict(initial=4,after_legal=8,after_failure=8,multistep_changed=4)
    order=[dict(context_id=r['context_id'],arm=a,seed=s) for r in rows for s in (11,23) for a in ARMS]
    random.Random(2026112706).shuffle(order)
    for i,r in enumerate(order,1):r.update(dispatch_index=i,logical_id=f"{r['context_id']}-s{r['seed']}-{r['arm']}")
    stable_json(HERE/'preregistration.json',dict(rows=rows,order=order,order_seed=2026112706,model='p0-qwen',temperature=1.0,top_p=1.0,thinking=False,limits=[512,768],repeat_on='length only, same seed once',wrapper=WRAPPER,prompts={a:digest(s) for a,s in allprompts.items()},stratum_exception='Cholesky has one legal single-step and zero legal historical multistep changes. Third failed context here and second multistep change in 2mm preserve real historical evidence, six per kernel and global 4/8/8/4.',as_of='Original user message plus identical as-of annotations. Most recent verified historical proposal is designated active for strict decision comparison. Historical target is audit-only; it is excluded from the sent request.',model_retention='Among requests whose original P0 target ran, rate of novel native-legal proposals. Also report same historical canonical.',stop_witness='Confirmed legal complete schedule on the same source, absent from as-of text and canonical histories. Same-context contemporaneous or historical native witnesses, never synthetic fallback.'))
    print('Frozen:',len(rows),'contexts;',len(order),'logical requests;',sum(r['P0_success_context'] for r in rows),'P0 success contexts',sha(HERE/'preregistration.json'))
if __name__=='__main__':main()
