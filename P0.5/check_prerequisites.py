"""Verify on-disk P0.5 prerequisites before opening the bounded model session."""
from pathlib import Path
import csv,json,hashlib,subprocess as sp,os
import yaml
P=Path(__file__).resolve().parent; R=P.parent; os.chdir(R)
def rows(p):return list(csv.DictReader(p.open()))
def load(p):return json.loads(p.read_text())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(x,msg):
 if not x:raise RuntimeError(msg)
o=rows(P/'verify/oracle-summary.csv')
check(len(o)==24 and len({(x['kernel'],x['size']) for x in o})==24 and all(x['status']=='VALID' for x in o),'24 oracles')
for x in o:
 ev=load(P/'verify'/x['raw']);check(ev['status']=='VALID' and ev['deterministic'] and len(ev['trials'])==2 and all(all(t['checks'].values()) for t in ev['trials']),'raw oracle')
nb=rows(P/'verify/cache-bytes.csv')
check(len(nb)>=20 and all(x['byte_equal']=='True' and x['generated_sha256']==x['loaded_sha256'] for x in nb),'cached inputs')
check({'11','47011','20261127'} <= {x['seed'] for x in nb},'holdout cache')
v=rows(P/'verify/negative-controls.csv')
check(len(v)>=12 and len({x['kernel'] for x in v})==12 and all(x['observed']=='INVALID' for x in v),'negative controls')
m=rows(P/'resources/fresh-process.csv')
check(len(m)==96,'resource timings')
check(len(rows(P/'resources/scenario-budget.csv'))==24 and (P/'resource_plan.md').is_file(),'resource budget')
sel=load(P/'platform/core-selection.json'); cpu=sel['primary']
check(sel['n_cpus']==128 and len(sel['group'])==4 and cpu in sel['group'] and sel['single_spread_pct']<5 and sel['concurrent_spread_pct']<5,'CPU holdout')
a=load(P/'evaluator/smoke-MEDIUM/confirmation/result.json')
check(a['selected_verify']['status']=='VALID' and a['base_verify']['status']=='VALID' and a['blocks'] in [11,24,40],'backend smoke')
check((P/'planner/native-test-evidence.json').stat().st_size>500,'binding smoke')
# Verify the prompt source, old frozen profiles, original evidence and manifest have not changed.
sp.run(['sha256sum','--quiet','-c',str(P/'evidence/historical-before.sha256')],check=True)
check(sp.check_output(['git','-C','reference','rev-parse','HEAD'],text=True).strip()=='0344d337125541272edd068a3a05949ed0f39cd1','reference commit')
from shutil import disk_usage
check(disk_usage('/root/autodl-tmp').free>3*2**30,'free space')
files=[f for folder in [P/'planner',P/'evaluator',P/'verify',P/'resources',P/'platform',P/'config'] for f in folder.glob('*') if f.suffix in ('.py','.c','.cc','.yaml')]+[P/'execution_profile.yaml',R/'target_profile.yaml',P/'run_acceptance.py']
(P/'evidence/implementation-before-runs.sha256').write_text(''.join(digest(f)+'  '+str(f.relative_to(R))+'\n' for f in sorted(files)))
(P/'evidence/prerequisites.json').write_text(json.dumps(dict(stage='P0.5',approved_checks=True,verified_24=True,negative_controls=len(v),byte_checks=len(nb),holdout_cpu=cpu,isolated=True,stages_permitted=['P0.5'],signature=digest(P/'evidence/implementation-before-runs.sha256')),indent=2)+'\n')
print('P0.5 prerequisites passed; 24/24 verified; two workloads permitted')
