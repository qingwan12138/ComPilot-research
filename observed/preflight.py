from pathlib import Path
import os,json,time,sys,traceback
from tiralib.config import BaseConfig,TiraLibConfig,Dependencies
from tiralib.tiramisu import TiramisuProgram
out=Path('analyses/P0/preflight');out.mkdir(exist_ok=True)
for k in ['gemm','2mm','jacobi2d','cholesky']:
 src,=Path('dependencies/polybench-tiramisu').rglob(f'function_{k}_MEDIUM_generator.cpp')
 for seed in [11,23]:
  work=(out/f'{k}-{seed}').resolve();work.mkdir(exist_ok=True)
  BaseConfig.from_tiralib_config(TiraLibConfig(workspace=str(work),env_vars={'CXX':'/usr/bin/g++','CC':'/usr/bin/gcc'},dependencies=Dependencies(includes=[str(Path('dependencies/tiramisu/include').resolve())],libs=[])))
  start=time.perf_counter()
  try:
   p=TiramisuProgram.init_server(cpp_code=src.read_text(),load_annotations=True,load_tree=True,reuse_server=False)
   result={'status':'SETUP_READY','name':p.name}
  except Exception as e:result={'status':'SETUP_FAILED','message':str(e),'traceback':traceback.format_exc()}
  result.update(kernel=k,seed=seed,wall_s=time.perf_counter()-start,generator=str(src))
  (work/'status.json').write_text(json.dumps(result,indent=1))
  print(k,seed,result['status'],result['wall_s'],flush=True)
