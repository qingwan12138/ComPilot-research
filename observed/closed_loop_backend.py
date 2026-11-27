import os,sys,time,json,subprocess,hashlib,shutil,traceback
from pathlib import Path
root=Path('/root/ComPilot-research/feasibility-v1.1')
from tiralib.tiramisu.function_server import FunctionServer
from tiralib.config import BaseConfig
import compilot_utils as cu
from tiralib.tiramisu import TiramisuProgram,Schedule
def write(p,obj):
 tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=1,default=str));tmp.replace(p)
class Backend:
 def __init__(self,k,seed,run):
  start=time.monotonic();self.k=k;self.seed=seed;self.work=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/work')/run.name
  self.work.mkdir(parents=True,exist_ok=True);self.run=run;BaseConfig.base_config.workspace=str(self.work)
  src,=Path(root/'dependencies/polybench-tiramisu').rglob(f'function_{k}_MEDIUM_generator.cpp')
  self.p=TiramisuProgram.init_server(src.read_text(),load_annotations=True,load_tree=True); self.stem=self.p.temp_files_identifier
  self.nest,loop_names,self.ids=cu.annots_to_c_prog(self.p.annotations,True)
  write(run/'program.json',dict(annotations=self.p.annotations,ids=self.ids,renamed_loops=loop_names,nest=self.nest,tree=str(self.p.tree),source=str(src)))
  shutil.copy2(self.work/(self.stem+'_server.cpp'),run/'server.cpp')
  so=self.work/(self.stem+'.o.so'); native=root/'analyses/P0/native-current'/k
  shutil.copy2(native/'kern.so',so)
  c=['g++','-O3','-std=c++17','-fno-rtti','-I'+str(root/'dependencies/polybench-tiramisu/utilities'),str(src.with_name(src.name.replace('_generator','_wrapper'))),'-L.','-Wl,-rpath,$ORIGIN','-l:'+so.name,'-ltiramisu','-lHalide','-lpthread','-ldl','-lm','-o','measure']
  subprocess.run(c,cwd=self.work,check=True,timeout=90)
  w=self.work/(self.stem+'_wrapper')
  w.write_text('#!/bin/bash\nexec /root/miniconda3/bin/python '+str(root/'observed/verify_then_time.py')+' '+k+' '+str(seed)+' '+self.stem+'\n');w.chmod(0o755)
  write(run/'setup.json',dict(wall_s=time.monotonic()-start,measurement_link=c,scratch=str(self.work),ident=self.stem))
 def evaluate(self,proposal,folder,seen):
  folder.mkdir(exist_ok=True);start=time.perf_counter();rec={'proposal':proposal,'T':0,'B':0,'E':0,'V':0,'S':0}
  calls=[]
  native=FunctionServer.run
  def observe(server,operation="legality",schedule=None,*args,**kwargs):
   t=time.perf_counter(); entry={'operation':operation,'schedule':str(schedule or '')}
   try:
    result=native(server,operation,schedule,*args,**kwargs)
    entry.update(legality=result.legality,actual_tree=result.isl_ast,additional_info=result.additional_info)
    return result
   finally:
    entry['wall_s']=time.perf_counter()-t; calls.append(entry)
  FunctionServer.run=observe
  def finish(status,reason):
   FunctionServer.run=native
   rec['native_calls']=calls
   rec['S']=sum(c['operation']=='legality' for c in calls)
   rec['solver_total_s']=sum(c['wall_s'] for c in calls if c['operation']=='legality')
   rec.update(outcome=status,feedback=reason,wall_s=time.perf_counter()-start);write(folder/'candidate.json',rec);return rec
  key='text:'+''.join(proposal.lower().split())
  if key in seen:return finish('duplicate','Already submitted this schedule.')
  traces=[];original=cu.validate_optim_and_add_to_schedule
  def bind(s,op,parts):
   before=str(s.tree);after=original(s,op,parts)
   traces.append(dict(action=str(op),before=before,after=str(after.tree),bound_params=str(getattr(op,'params',None))))
   return after
  cu.validate_optim_and_add_to_schedule=bind
  try:
   s=cu.llm_sched_str_to_sched(proposal,self.p,self.p.annotations,self.ids) if proposal else Schedule(self.p)
  except Exception as e:
   rec.update(T=1,key=key,bindings=traces,parse_s=time.perf_counter()-start);seen.add(key)
   return finish('invalid',str(e)[:650])
  finally:cu.validate_optim_and_add_to_schedule=original
  canonical=str(s);rec.update(key=key,canonical=canonical,bindings=traces,parse_s=time.perf_counter()-start,legality_ast=s.get_legality_str())
  if 'ast:'+canonical in seen:
   seen.add(key);return finish('duplicate','Already evaluated this concrete schedule.')
  seen.update([key,'ast:'+canonical]);rec.update(T=1,S=1);t=time.perf_counter()
  try:
   result=self.p.server.run('legality',s)
   rec.update(solver_s=time.perf_counter()-t,isl_ast=result.isl_ast,solver_info=result.additional_info)
   if not result.legality:return finish('illegal','Tiramisu rejected the dependencies or parallelization.')
   # Replay only after the native subset-aware legality check, as in FunctionServer.run.
   for suffix in ['.o','.o.so']:
    (self.work/(self.stem+suffix)).unlink(missing_ok=True)
   rec['B']=1; env=dict(os.environ,P0_EVIDENCE=str(folder),MIN_RUNS='3',MAX_RUNS='3',TIME_BUDGET='-1')
   cmd=[str(self.work/(self.stem+'_server')),'execution_no_check',canonical];rec['command']=cmd
   begin=time.time()
   with (folder/'server.stdout').open('wb') as out,(folder/'server.stderr').open('wb') as err:
    r=subprocess.run(cmd,cwd=self.work,env=env,stdout=out,stderr=err,timeout=120)
   rec['server_wall_s']=time.time()-begin;rec['rc']=r.returncode
   measured=folder/'measure.json'
   if not measured.is_file():return finish('crash','Native build/execute failed before independent verification.')
   m=json.loads(measured.read_text());rec['compile_to_wrapper_s']=m['wrapper_start']-begin;rec['V']=1
   if m['status']!='VALID':return finish('invalid_numeric','Independent numerical verification '+m['status'])
   if r.returncode:return finish('crash','Native process exited with '+str(r.returncode))
   rec.update(E=1,latency_ms=min(m['raw_ms']),raw_ms=m['raw_ms'],object=m['library_sha256'])
   return finish('ran',f"Verified, measured {rec['latency_ms']:.6g} ms.")
  except Exception as e:
   rec['exception']=traceback.format_exc();return finish('crash',str(e)[:450])
