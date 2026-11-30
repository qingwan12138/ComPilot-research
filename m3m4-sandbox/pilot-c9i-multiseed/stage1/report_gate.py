import json,statistics
from pathlib import Path
d=Path(__file__).resolve().parent
out=d.parent/'reports';out.mkdir(exist_ok=True)
g=json.loads((d/'gate.json').read_text())
assert (d/'source-seals.txt').read_bytes()==(d/'seals.dest').read_bytes()==(d/'seals.after').read_bytes()
g.update(cpu=json.loads((d/'selected.json').read_text()),sealed_files=int((d/'seals.dest').read_text().splitlines()[-1]),
         revision=(d/'refs.txt').read_text().splitlines()[0],source_models_copied=False,
         smoke_sha256=[s.split()[0] for s in (d/'smoke.log').read_text().splitlines() if len(s.split())==2 and len(s.split()[0])==64],
         security={f:(d/f).read_text() for f in ('security-before.txt','security-window-before.txt','security-window-after.txt','security-after-window.txt')},
         load={f:(d/f).read_text() for f in ('load.before','load.after')})
def stat(s):
    fields=(d/f'procstat.{s}').read_text().splitlines()[0].split()[1:]
    return list(map(int,fields[:8]))
a,b=stat('before'),stat('after');delta=[y-x for x,y in zip(a,b)]
g['guest_cpu_busy_pct']=100*(1-(delta[3]+delta[4])/sum(delta));g['guest_steal_pct']=100*delta[7]/sum(delta)
samples=json.loads((d/'noise.json').read_text())
g['outliers']=[{'kernel':x['kernel'],'threads':x['threads'],'block':r['block'],'ms':r['ms']} for x in g['groups'] for r in samples if r['block'] and r['n']==x['threads'] and r['kernel']==x['kernel'] and abs(r['ms']/x['median']-1)>=0.02]
(out/'stage1-gate.json').write_text(json.dumps(g,indent=2))
lines=['# CPU noise gate','',f"Gate {'PASS' if g['passed'] else 'HOLD'}; {g['cpu_checks']} thread-placement checks passed.",'',
       '|Kernel|Threads|Min ms|Median ms|Max ms|MAD ms|Max deviation %|Span %|','|---|---:|---:|---:|---:|---:|---:|---:|']
for r in g['groups']:
    lines.append('|'+r['kernel']+'|'+str(r['threads'])+'|'+'|'.join(f'{r[k]:.5f}' for k in ['min','median','max','mad','maxdev_pct','span_pct'])+'|')
lines+=['',f"Sealed files: {g['sealed_files']}. Revision: {g['revision']}. Raw samples and security process states: ../stage1/.",'']
(out/'stage1-gate.md').write_text('\n'.join(lines))
