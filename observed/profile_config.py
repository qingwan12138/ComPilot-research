from pathlib import Path
import os,yaml
p=Path.cwd()
conf=dict(workspace=str(p/'analyses/P0/current-server'),env_vars={'CXX':'/usr/bin/g++','CC':'/usr/bin/gcc','TIRAMISU_ROOT':os.environ['TIRAMISU_ROOT']},dependencies=dict(includes=os.environ['TPB_INCLUDES'].split(':'),libs=os.environ['TPB_LIBS'].split(':')))
(p/'configs/config.yaml').write_text(yaml.safe_dump(conf))
