from pathlib import Path
import csv,hashlib,json,subprocess as sp
import yaml
P=Path(__file__).resolve().parents[1]
R=P.parent;E=P/'evidence'
def js(f):return json.loads(f.read_text())
def shas(f):
 rows=[]
 for s in f.read_text().splitlines():
  h,n=s.split('  ',1);rows.append((h,n))
 return rows
def digest(f):
 with f.open('rb') as inp:
  h=hashlib.sha256()
  for b in iter(lambda:inp.read(8*2**20),b''):h.update(b)
 return h.hexdigest()
def main():
 before={}
 for n in ['P05-before','P05-data-before','reference-before','frozen-stack','arm-inputs']:
  pairs=shas(E/(n+'.sha256'))
  before[n]={'checked':len(pairs),'changed':[str(p) for h,p in pairs if digest(R/p)!=h]}
 p05=R/'P0.5'
 files={str(p.relative_to(R)) for p in p05.rglob('*') if p.is_file() and not p.is_symlink()}
 original={p for h,p in shas(E/'P05-before.sha256')}
 new=sorted(files-original);missing=sorted(original-files)
 qa=js(p05/'verify/qa.json')
 model=yaml.safe_load((R/'configs/model_profile.yaml').read_text())
 modelfiles={Path(p).name:h for h,p in shas(E/'frozen-stack.sha256') if p.endswith('.safetensors')}
 weight_matches=all(model['weight_sha256'][n]==h for n,h in modelfiles.items()) and len(modelfiles)==4
 target=yaml.safe_load((R/'target_profile.yaml').read_text())['target_profile']
 execution=yaml.safe_load((p05/'execution_profile.yaml').read_text())['execution_profile']
 cfg=yaml.safe_load((p05/'config/review.yaml').read_text())['policies']
 validation=js(p05/'verify/cache-manifest.json')
 summary=dict(sha_evidence=before,new_P05_files=new,missing_P05_files=missing,
     reference=sp.check_output(['git','-C',str(R/'reference'),'rev-parse','HEAD'],text=True).strip(),
     model_revision=model['revision'],four_weight_sha_matches_config=weight_matches,
     hardware=target['cpu_model'],threads=execution['num_threads'],cpu_affinity=execution['cpu_affinity'],
     primary=execution['primary_cpu'],simd_B=target['simd_width_bytes_effective'],
     perf=target['perf_counters_available'],M4=cfg['later_M4_variant'],full_arm=cfg['later_M4_Full_enabled'],
     original_qa=qa,input_cache_count=len(validation['files']),input_cache_bytes=validation['total_bytes'])
 summary['pass']=not new and not missing and not any(r['changed'] for r in before.values()) and weight_matches and qa['valid']==24 and qa['negative_rejected']==15 and execution['cpu_affinity']==[23,85,89,94] and summary['M4']=='StaticOnly' and not summary['perf']
 (E/'freeze-audit.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
 print('Verified frozen components',summary['pass'],new,missing)
 if not summary['pass']:raise RuntimeError('freeze comparison failed')
if __name__=='__main__':main()
