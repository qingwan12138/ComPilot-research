"""Verify R3 additions and invoke the unchanged R2 checker in a frozen checkout."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

BASE='d77c013f4d8e69b1530ba4f210f6eb16a3cc57be'
EXACT={
    'm3m4-sandbox/scripts/regress_r3_offline.py',
    'm3m4-sandbox/scripts/check_r3_isolation.py',
    'm3m4-sandbox/scripts/run_r3_0b_replay.py',
    'm3m4-sandbox/scripts/run_r3_0c_census.py',
    'm3m4-sandbox/scripts/regress_r3_1a.py',
    'm3m4-sandbox/scripts/validate_r3_1b_cse.py',
    'm3m4-sandbox/scripts/validate_r3_1c.py',
    'm3m4-sandbox/scripts/run_r3_1c.py',
    'm3m4-sandbox/scripts/run_r3_2a.py',
}


def verify(repo,frozen):
    def git(*args,cwd=repo):
        return subprocess.check_output(['git',*args],cwd=cwd).decode('utf8').strip()
    for row in git('diff','--name-status','--no-renames',BASE,'--').splitlines():
        kind,name=row.split('\t',1)
        allowed=(name in EXACT or name.startswith('m3m4-sandbox/r3/') or
                 name.startswith(('m3m4-sandbox/reports/r3-0a-','m3m4-sandbox/reports/r3-0b-','m3m4-sandbox/reports/r3-0c-','m3m4-sandbox/reports/r3-1a-','m3m4-sandbox/reports/r3-1b-','m3m4-sandbox/reports/r3-1c-')) or name.startswith('m3m4-sandbox/tests/test_r3_'))
        if kind!='A' or not allowed:raise ValueError('outside isolated additions: '+row)
    if git('hash-object','m3m4-sandbox/r3/parameters.py')!='75bb78d53bbd2ba4dce83e8a23d3a5e711e91628':
        raise ValueError('frozen P v2 modified')
    if git('rev-parse','HEAD',cwd=frozen)!=BASE or git('status','--porcelain',cwd=frozen):
        raise ValueError('R2 checkout must be clean frozen d77c013')
    checker='m3m4-sandbox/scripts/check_r2_freeze.py'
    if git('hash-object',checker)!=git('rev-parse',BASE+':'+checker):
        raise ValueError('original freeze checker modified')
    output=subprocess.check_output([sys.executable,'-B',checker],cwd=frozen,text=True)
    return dict(status='PASS',baseline=BASE,existing_tracked_files='UNCHANGED',
                original_r2_check_scope='clean d77c013 checkout',original_r2_check=output.strip())


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--frozen-checkout',type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(verify(Path(__file__).resolve().parents[2],a.frozen_checkout.resolve()),indent=2))
