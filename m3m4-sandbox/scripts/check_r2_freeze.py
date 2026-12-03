"""Read-only R2.0 source/manifest freeze check; never executes native code or HTTP."""
import hashlib
import json
from pathlib import Path
import subprocess

REPO=Path(__file__).resolve().parents[2]
BASE='4b9995b4f760338f9620665ac841bdb898480104'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(data):
    return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()


def verify(repo=REPO):
    p=repo/'m3m4-sandbox/configs/r2-pilot.frozen.json'
    manifest=json.loads(p.read_bytes())
    payload={k:v for k,v in manifest.items() if k!='sha256'}
    assert sha(canonical(payload))==manifest['sha256'],'manifest fingerprint changed'
    assert manifest['baseline_commit']==BASE
    # Audit additions may change HEAD, but any change to pre-existing tracked files fails.
    changes=subprocess.check_output(['git','diff','--no-renames','--name-status',BASE,'--'],cwd=repo,text=True)
    for row in changes.splitlines():
        kind,name=row.split('\t',1)
        assert kind=='A' and name in manifest['allowed_additions'],('frozen file changed',row)
    for name,expected in manifest['implementation_sha256_lf'].items():
        assert sha((repo/name).read_bytes().replace(b'\r\n',b'\n'))==expected,('R2 implementation changed',name)
    runs=manifest['runs']
    expected={(k,s,a) for k in ('gemm','3mm') for s in (17,41,89) for a in 'ABCD'}
    assert len(runs)==24 and {(r['kernel'],r['seed'],r['arm']) for r in runs}==expected
    for r in runs:
        assert r['size']=='MEDIUM' and r['candidate_limit']==30
        assert r['http_limit']==(0 if r['arm']=='D' else 30)
        assert (r['g11'],r['parameters'])=={'A':(False,False),'B':(True,False),'C':(True,True),'D':(True,True)}[r['arm']]
    assert len({r['id'] for r in runs})==24
    assert sum(r['http_limit'] for r in runs)==540
    assert sum(r['candidate_limit'] for r in runs)==720
    assert manifest['automatic_start'] is False
    return manifest['sha256']


if __name__=='__main__':
    print('PASS: frozen baseline unchanged; 24-run manifest and R2 hashes verified; '+verify())
