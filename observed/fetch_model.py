from pathlib import Path
import requests, json, hashlib, shutil, time, concurrent.futures
repo='Qwen/Qwen2.5-Coder-7B-Instruct'
rev='c03e6d358207e414f1eca0bb1891e29f1db0e242'
dst=Path('/root/autodl-tmp/ComPilot-research/models')/rev
dst.mkdir(parents=True,exist_ok=True)
def get_json(url):
 r=requests.get(url,timeout=35);r.raise_for_status();return r.json()
files=get_json('https://hf-mirror.com/api/models/'+repo+'/tree/'+rev)
mirror={x['Path']:x for x in get_json('https://modelscope.cn/api/v1/models/'+repo+'/repo/files?Revision=master&Recursive=true')['Data']['Files']}
files=[x for x in files if x['path'] not in {'.gitattributes','README.md'}]
assert shutil.disk_usage(dst).free - sum(x['size'] for x in files if not (dst/x['path']).exists()) > 6*1024**3
def fetch(x):
 n=x['path']; target=dst/n; expected=x.get('lfs',{}).get('oid') or mirror[n]['Sha256']
 assert mirror[n]['Sha256']==expected
 if target.is_file() and hashlib.file_digest(target.open('rb'),'sha256').hexdigest()==expected: return
 for url in ['https://modelscope.cn/models/'+repo+'/resolve/master/'+n,'https://hf-mirror.com/'+repo+'/resolve/'+rev+'/'+n]:
  try:
   h=hashlib.sha256();start=time.monotonic(); tmp=target.with_suffix('.partial')
   with requests.get(url,stream=True,timeout=(20,60)) as r:
    r.raise_for_status()
    with tmp.open('wb') as f:
     for b in r.iter_content(2**20):f.write(b);h.update(b)
   assert h.hexdigest()==expected and tmp.stat().st_size==x['size']
   if 'lfs' not in x: assert hashlib.sha1(b'blob '+str(x['size']).encode()+b'\0'+tmp.read_bytes()).hexdigest()==x['oid']
   tmp.replace(target);print(n,x['size'],expected,round(time.monotonic()-start,2),flush=True);return
  except Exception as e:print(n,type(e).__name__,flush=True)
 raise RuntimeError(n)
with concurrent.futures.ThreadPoolExecutor(3) as pool: list(pool.map(fetch,files))
Path('analyses/P0/model-revision.txt').write_text(repo+' '+rev+'\n')
