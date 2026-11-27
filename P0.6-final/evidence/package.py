"""Export the research records and all local, linked frozen configuration evidence."""
import hashlib,json,re,tarfile
from pathlib import Path
from urllib.parse import unquote
P=Path(__file__).resolve().parents[1]; R=P.parent; E=P/'evidence'
DATA=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.6-final');dest=DATA/'delivery';dest.mkdir(exist_ok=True)
root=R.resolve();allfiles=set()
def add(p):
 p=p.resolve()
 if p.is_relative_to(root) and p.is_file() and p.suffix.lower() not in {'.pyc','.o','.so','.bin','.out','.exe','.a','.dll','.safetensors'} and '__pycache__' not in p.parts and p.name not in {'.git','.gitconfig'}:allfiles.add(p)
for p in P.rglob('*'):
 if p.is_file() and not p.is_symlink():add(p)
for p in list(allfiles):
 if p.suffix!='.md':continue
 for raw in re.findall(r'\]\(([^)]+)\)',p.read_text(errors='replace')):
  v=unquote(raw.strip('<>').split('#',1)[0])
  if v and '://' not in v and not Path(v).is_absolute():add(p.parent/v)
for path in ['target_profile.yaml','P0.5/execution_profile.yaml','configs/model_profile.yaml','P0.5/verify/qa.json','P0.5/config/review.yaml','P0.5/resources/measured-inputs.csv','P0.5/resources/resource-settings.json','P0.5/verify/cache-manifest.json','P0.5/evidence/service.json','P0.5/evidence/request-metrics.csv','P0.5/evaluator/measure.py','P0.5/evaluator/backend.py','P0.5/verify/verify.py','P0.5/planner/protocol.py','observed/p0env.sh','reference/src/prompts.py','reference/src/compilot_utils.py','GateA-followup/resource/estimate.py']:
 add(R/path)
# Include the exact immutable historical request/candidate inputs used to reconstruct the 24 contexts.
for f in (P/'interface/contexts').glob('*.json'):
 for path in json.loads(f.read_text())['sources']:add(R/path)
out=dest/'P0.6-final-evidence.tar.gz'
with tarfile.open(out,'w:gz',compresslevel=4) as t:
 for p in sorted(allfiles):t.add(p,arcname=str(p.relative_to(R)),recursive=False)
h=hashlib.sha256(out.read_bytes()).hexdigest()
print(json.dumps(dict(path=str(out),count=len(allfiles),bytes=out.stat().st_size,sha256=h)))
(dest/'receipt.json').write_text(json.dumps(dict(file=out.name,count=len(allfiles),bytes=out.stat().st_size,sha256=h),indent=2)+'\n')
