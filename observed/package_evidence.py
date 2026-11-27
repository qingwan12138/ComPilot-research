from pathlib import Path
import hashlib
# Research archive contains regular evidence files only. All compiled binaries stay on data disk.
files=[]
for name in ['BASELINE_MAPPING.md','Gate_A_审阅摘要.md','compiler_flags_report.md','working_set_report.csv','perf_capability_report.md','resource_plan.md','target_profile.yaml','execution_profile.yaml','missing_evidence.md']:files.append(Path(name))
for folder in ['docs','configs','observed','analyses/P0','decisions','runs']:
 for x in Path(folder).rglob('*'):
  if not x.is_file() or x.is_symlink() or '__pycache__' in x.parts or x.suffix in ('.pkl','.lock','.pid','.pyc') or x.name=='core' or x.name.startswith('core.'):continue
  if x.name in ['model-service.log','gate-finalization.log']:continue
  if x.read_bytes()[:4]==b'\x7fELF':continue
  files.append(x)
files=sorted(set(files))
Path('manifest.sha256').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.as_posix()+'\n' for f in files))
import tarfile
dst=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/ComPilot-P0-evidence.tar.gz')
with tarfile.open(dst,'w:gz',compresslevel=4) as tar:
 for f in [*files,Path('manifest.sha256')]:tar.add(f,arcname=f.as_posix(),recursive=False)
print('evidence_files',len(files),'archive_bytes',dst.stat().st_size)
