"""Bounded P0 smoke runs, four named MEDIUM kernels only."""
import os,time,sys,resource,traceback,shutil
from pathlib import Path
import requests
from closed_loop_backend import Backend,root,write,cu
import prompts,json
def run_one(k,seed,cap):
 assert k in ['gemm','2mm','jacobi2d','cholesky'] and seed in [11,23] and cap in [8,30]
 out=root/'runs'/f'P0-{k}-MEDIUM-s{seed}';out.mkdir(parents=True,exist_ok=True);os.chdir(out)
 cp=out/'checkpoint.json'
 state=json.loads(cp.read_text()) if cp.exists() else dict(stage='P0',kernel=k,seed=seed,T=0,Q=0,P=0,history=[],seen=[],analysis=None,feedback=prompts.compact_start_instruction,active_wall_s=0)
 if state['T']>=cap:return
 t=time.perf_counter();past=state['active_wall_s']
 def save():
  state.update(active_wall_s=past+time.perf_counter()-t,peak_parent_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,peak_child_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
  write(cp,state)
 def request(messages,kind):
  for retry in range(2):
   state['Q']+=1;q=state['Q']
   config=dict(model='p0-qwen',messages=messages,temperature=1.0,top_p=1.0,max_tokens=384,seed=seed+q-1,chat_template_kwargs={'enable_thinking':False})
   event=dict(kind=kind,retry=retry,request=config,unix_start=time.time());path=out/f'q{q:03d}.json';write(path,event)
   before=time.monotonic()
   try:
    r=requests.post(os.environ['BASE_URL']+'/chat/completions',json=config,timeout=(8,120));event['status']=r.status_code;r.raise_for_status();reply=r.json();event['response']=reply
    answer=reply['choices'][0]['message']['content']
   except Exception as e:
    event['error']=type(e).__name__;event['seconds']=time.monotonic()-before;write(path,event);save()
    if retry:raise
    continue
   event['seconds']=time.monotonic()-before;write(path,event);return answer
 try:
  b=Backend(k,seed,out)
  for name in ["setup.json","server.cpp","program.json"]:
   shutil.copy2(out/name,out/(str(cap)+"-"+name))
  if state.get('base_ms') is None:
   r=b.evaluate('',out/'unscheduled',set())
   if r['outcome']!='ran':raise RuntimeError(r['feedback'])
   state['base_ms']=r['latency_ms'];save()
  if state['analysis'] is None:
   msg=f"Here is the loop structure\n\n{b.nest}\n\nThe initial execution time is {state['base_ms']}ms. Before you start suggesting transformations, analyze the loops and nesting depth (L0, L1, ...). Do not suggest transformations yet."
   state['analysis']=request([{'role':'system','content':prompts.system_instructions},{'role':'user','content':msg}],'init');save()
  seen=set(state['seen'])
  while state['T']<cap and state['P']<100:
   if min(shutil.disk_usage(root).free,shutil.disk_usage('/root/autodl-tmp').free)<3*1024**3:
    raise RuntimeError('Disk free space below 3 GiB')
   content=cu.build_compact_message(b.nest,state['base_ms'],state['analysis'],state['history'],state['feedback'])
   msg=request([{'role':'system','content':prompts.system_instructions},{'role':'user','content':content}],'opt')
   state['P']+=1;proposal=cu.extract_transformation_commands(msg);folder=out/f"p{state['P']:03d}"
   if not proposal or 'no_further_transformations' in proposal:
    state['feedback']='Continue exploration. Submit one distinct complete schedule inside <schedule> and </schedule>. '+prompts.compact_next_instruction
    folder.mkdir(exist_ok=True);write(folder/'candidate.json',dict(T=0,outcome='stop' if proposal else 'no_proposal',proposal=proposal))
   else:
    rec=b.evaluate(proposal,folder,seen);state['T']+=rec['T'];outcome=rec['outcome']
    if outcome=='duplicate':
     state['feedback']='This concrete schedule has already been submitted. Suggest a different schedule. '+prompts.compact_next_instruction
    else:
     state['history'].append([proposal,outcome,False,rec.get('latency_ms'),rec['feedback']]);state['feedback']=prompts.compact_next_instruction
   state['seen']=sorted(seen);save()
  state['stop']='T'+str(cap) if state['T']>=cap else 'PROPOSAL_CAP';save()
  write(out/f'stage-{cap}.json',dict(T=state['T'],Q=state['Q'],P=state['P'],active_wall_s=state['active_wall_s'],stop=state['stop']))
 except Exception:
  state['exception']=traceback.format_exc();save();raise
if __name__=='__main__':run_one(sys.argv[1],int(sys.argv[2]),int(sys.argv[3]))
