"""Seal completed deterministic tests and all 41 replay dispositions before the model panel."""
import hashlib,json,sys
from pathlib import Path
D=Path(__file__).resolve().parent; P=D.parent
attempt=(P/'replay'/sys.argv[1]).resolve();assert attempt.parent==P/'replay'
read=lambda f:json.loads(f.read_text())
units=[P/'vg/native-test-summary.json',D/'semantics-tests.log',P/'interface/unit-tests.log']
u=read(units[0]); assert u['passed'] and u['executable_checks']==8 and len(u['tamper_tests'])>=7
assert all('OK'==f.read_text().strip().splitlines()[-1] for f in units[1:])
a=read(attempt/'audit.json');s=read(attempt/'summary.json');assert s['total']==a['records_checked']==41 and s['valid']==a['valid']
elision=P/'vg/native-elision-summary.json';extra=read(elision);assert extra['passed'] and len(extra['cases'])==10
units.extend([elision,P/'vg/attempt-02-source.sha256'])
records=[read(f) for f in sorted(attempt.glob('*/record.json'))]
if not records:
    files=list(attempt.glob('*/*json'))
    records=[read(f) for f in files if f.name=='result.json' and 'dsl_equal' in read(f)]
assert len(records)==41
valid=sum(r['parsed'] and r['dsl_equal'] and r['bound'] and r['native_legal'] for r in records)
same=sum(r['canonical_equal'] and r['native_legal'] for r in records)
d=dict(all_unit_tests_passed=True,replay_complete=True,replay_count=len(records),parser_valid=valid,same_canonical_native=same,verified_rebuilds=a['valid'],attempt=str(attempt.relative_to(P)),evidence={str(f.relative_to(P)):hashlib.sha256(f.read_bytes()).hexdigest() for f in [*units,attempt/'audit.json',attempt/'summary.json',P/'evidence/gate-policy.json']})
(D/'preflight.json').write_text(json.dumps(d,indent=2)+'\n');print(json.dumps(d))
