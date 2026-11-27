from pathlib import Path
from urllib.parse import unquote
import hashlib,json,re,tarfile
P=Path(__file__).resolve().parents[1];R=P.parent; E=P/'evidence'
outdir=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.6.1/delivery');outdir.mkdir(exist_ok=True)
docs=set()
def take(path):
 f=path.resolve()
 if not f.is_relative_to(R) or not f.is_file() or f.is_symlink() or '__pycache__' in f.parts:return
 if f.suffix in {'.lock','.so','.o','.a','.bin','.pyc','.pid'}:return
 docs.add(f)
for f in P.rglob('*'):take(f)
for f in list(docs):
 if f.suffix=='.md':
  for link in re.findall(r'\]\(([^)]+)\)',f.read_text()):
   name=unquote(link.strip('<>').split('#')[0]);q=f.parent/name
   if name and '://' not in name:take(q)
for name in ('target_profile.yaml','P0.5/execution_profile.yaml','P0.5/verify/qa.json','P0.6-final/interface/requests.jsonl','P0.6-final/interface/preregistration.json','P0.6-final/evidence/funnel.csv','P0.6-final/evidence/paired-contrasts.csv','P0.6-final/interface/prompts/B.txt','P0.6-final/vg/semantics.py','P0.6-final/replay/attempt-02/audit.json','P0.6-final/resources/scenario_cost.py','P0.5/resources/measured-inputs.csv'):take(R/name)
for f in (R/'P0.6-final/interface/contexts').glob('*.json'):take(f)
bundle=outdir/'P0.6.1-evidence.tar.gz'
with tarfile.open(bundle,'w:gz',compresslevel=5) as t:
 for p in sorted(docs):t.add(p,arcname=p.relative_to(R),recursive=False)
receipt=dict(sha256=hashlib.sha256(bundle.read_bytes()).hexdigest(),files=len(docs),bytes=bundle.stat().st_size)
(outdir/'receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
