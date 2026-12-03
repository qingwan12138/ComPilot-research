"""Read raw R2 experiment logs and export portable normalized evaluation evidence."""
import argparse
import json
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r2.export import export_experiment


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--experiment',type=Path,required=True)
    p.add_argument('--check',action='store_true')
    a=p.parse_args();path=a.experiment/'normalized-evidence.json'
    raw=json.dumps(export_experiment(a.experiment),ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    if a.check:
        if path.read_bytes()!=raw:raise ValueError('normalized evidence differs from raw logs')
    else:
        with path.open('xb') as stream:stream.write(raw)
    print('PASS: raw log export '+('checked' if a.check else 'written'))


if __name__=='__main__':main()
