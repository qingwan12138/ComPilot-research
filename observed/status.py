from pathlib import Path
import json,collections
d=Path('runs');counts=collections.Counter();rows=[]
for f in sorted(d.glob('P0-*/checkpoint.json')):
 s=json.loads(f.read_text());rows.append((s['kernel'],s['seed'],s['T'],s['P'],s['Q'],s.get('stop','')))
 for p in f.parent.glob('p*/candidate.json'):
  c=json.loads(p.read_text());counts[c['outcome']]+=1
print('T',sum(x[2] for x in rows),'of 240, runs:',rows,'outcomes:',dict(counts))
