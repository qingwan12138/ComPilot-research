import hashlib,json,pathlib
P=pathlib.Path;H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
q=P('../feasibility-v1.1/P1-Batch1/evidence/completed')
anchor=json.loads(P('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P1-Batch1-circuit-breaker/six-seals-after.json').read_bytes())
n=0
for f,h in sorted(anchor.items()):
 p=q/f;assert H(p)==h;print(f,h)
 for k,v in json.loads(p.read_bytes())['files'].items():assert H(P(k))==v;n+=1
assert n==1477 and len(anchor)==6
print(n)
