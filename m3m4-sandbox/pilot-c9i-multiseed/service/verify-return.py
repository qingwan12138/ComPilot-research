from pathlib import Path
import datetime,hashlib,json,shutil
here=Path.cwd()
expected={str(line.split('  ',1)[1]) for line in Path('stage2/returned-files.sha256').read_text().splitlines()}
actual={str(f) for d in ('runs','reports') for f in Path(d).rglob('*') if f.is_file()}
assert expected<=actual, sorted(expected-actual)[:12]
extras=sorted(actual-expected)
for name in extras:
 path=Path(name)
 assert path.parts[0]=='runs' and path.resolve().is_relative_to(here/'runs'), path
 dest=here/'recovery'/'transient-snapshot'/path
 dest.parent.mkdir(parents=True,exist_ok=True)
 assert not dest.exists()
 shutil.move(path,dest)
assert expected=={str(f) for d in ('runs','reports') for f in Path(d).rglob('*') if f.is_file()}
out=dict(files_sha256_verified=len(expected),identical_file_list=True,interim_files_retained_outside_sealed_runs=extras,utc=datetime.datetime.now(datetime.UTC).isoformat())
Path('recovery/final-transfer.json').write_text(json.dumps(out,indent=2)+'\n')
print('files',len(expected),'transients',len(extras))
