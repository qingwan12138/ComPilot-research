"""Audit measured candidates against their own unscheduled shared-library digest."""
from pathlib import Path
import csv,json
E=Path(__file__).resolve().parent;P=E.parent
def attrs(obj):
 return dict(candidate_ms=obj['latency_ms'],paired_base_ms=obj['baseline_median_ms'],paired_speedup=obj['paired_speedup'],blocks=obj['blocks'])
def run_audit(run):
 read=lambda f:json.loads(f.read_text())
 setup=read(run/'unscheduled/candidate.json');base=setup['verification']['library_sha256']
 assert base==setup['object']==setup['baseline_sha256']
 per=[];seen=set()
 for f in sorted(run.glob('p*/candidate.json')):
  c=read(f)
  if not c.get('E'):continue
  assert c['B']==c['V']==c['E']==1 and c['outcome']=='ran' and c['verification']['status']=='VALID'
  sha=c['verification']['library_sha256'];assert c['object']==sha and c['baseline_sha256']==base
  entry=dict(run=run.name,proposal=f.parent.name,canonical=c['canonical'],baseline_so=base,candidate_so=sha,candidate_o=c['object_sha256'],noop_identical_binary=sha==base,first_nonbaseline_binary=sha!=base and sha not in seen,**attrs(c))
  per.append(entry);seen.add(sha)
 assert len(per)==read(run/'summary.json')['E']
 z=read(run/'confirmation/result.json'); assert z['base_verify']['library_sha256']==base and z['selected_verify']['library_sha256']==z['selected_sha']
 best=lambda arr:max(arr,key=lambda a:a['paired_speedup']) if arr else None
 nonbase=[r for r in per if not r['noop_identical_binary']]
 return dict(run=run.name,measured_candidates=len(per),unique_nonbaseline_binaries=len(seen-{base}),noop_identical_binary=sum(r['noop_identical_binary'] for r in per),unique_all_measured=len(seen),best_measured=best(per),minimum_raw_median=min(per,key=lambda r:r['candidate_ms']) if per else None,best_nonbaseline=best(nonbase),confirmation=dict(folder=z['selected_folder'],hash=z['selected_sha'],same_as_baseline=base==z['selected_sha'],**attrs(z)),candidates=per)
def main():
 d=E/'binaries';d.mkdir(exist_ok=True)
 historical=[run_audit(x) for x in sorted((P.parent/'P0.6-final/formal').glob('P06F-*'))];(d/'P06-historical.json').write_text(json.dumps(historical,indent=2))
 assert [(x['run'].split('-')[1],x['measured_candidates'],x['unique_nonbaseline_binaries']) for x in historical]==[('cholesky',0,0),('gemm',3,1)]
 runs=[run_audit(x) for x in sorted((P/'formal').glob('P061-*')) if (x/'summary.json').exists()]
 (d/'P061.json').write_text(json.dumps(runs,indent=2))
 for x in runs:print(x['run'],x['measured_candidates'],x['unique_nonbaseline_binaries'],x['noop_identical_binary'])
if __name__=='__main__':main()
