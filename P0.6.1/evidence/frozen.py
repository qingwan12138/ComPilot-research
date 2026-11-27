from pathlib import Path
import hashlib,json,sys,subprocess
P=Path(__file__).resolve().parents[1];R=P.parent;E=P/'evidence'
def digest(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(2**23),b''):h.update(b)
 return h.hexdigest()
def inventory():
 files={p for folder in ['P0.5','P0.6-final'] for p in (R/folder).rglob('*') if p.is_file() and not p.is_symlink()}
 for manifest in ('P05-data-before','reference-before','frozen-stack'):
  for line in (R/'P0.6-final/evidence'/(manifest+'.sha256')).read_text().splitlines():
   _h,name=line.split(None,1);files.add(R/name.strip())
 return {str(p.relative_to(R) if p.is_relative_to(R) else p):digest(p) for p in sorted(files)}
file=E/'frozen-before.json';mode=sys.argv[1];items=inventory()
if mode=='start':
 with file.open('x') as f:json.dump(items,f,indent=1)
else:
 before=json.loads(file.read_text());differences=[k for k in sorted(before.keys()|items.keys()) if before.get(k)!=items.get(k)]
 after=dict(files=len(items),unchanged=not differences,differences=differences,commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip())
 (E/'frozen-after.json').write_text(json.dumps(after,indent=2));assert not differences,differences[:8]
print(mode,len(items))
