import os,sys,hashlib
from pathlib import Path
r=Path('/root/ComPilot-research/feasibility-v1.1')
for p in sorted(r.rglob('*')):
 if p.is_symlink(): h='link:'+os.readlink(p)
 elif p.is_file(): h=hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
 else: continue
 print(p.relative_to(r),h)
