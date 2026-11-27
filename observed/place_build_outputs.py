from pathlib import Path
import shutil,os,sys
root=Path('/root/ComPilot-research/feasibility-v1.1').resolve()
data=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1')
assert root==Path.cwd() and data.parent.parent.is_mount()
for rel in sys.argv[1:]:
 src=root/rel; dst=data/rel
 assert src.parent.resolve().is_relative_to(root) and dst.resolve().is_relative_to(data)
 if src.is_symlink():
  assert src.resolve()==dst.resolve()
 elif src.exists():
  assert not dst.exists()
  dst.parent.mkdir(parents=True,exist_ok=True); shutil.move(str(src),str(dst));src.symlink_to(dst,target_is_directory=dst.is_dir())
 else:
  assert not dst.exists();dst.mkdir(parents=True);src.symlink_to(dst,target_is_directory=True)
 print(rel,str(dst))
