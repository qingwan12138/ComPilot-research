"""Exact raw cache streams in ABI parameter order, little-endian binary64, C order."""
from pathlib import Path
import fcntl, hashlib, json, os, tempfile
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
import numpy as np
V=Path(__file__).resolve().parent
D=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/verify')
CACHE=D/'cache'
def digest(a):
    return hashlib.sha256(memoryview(a).cast('B')).hexdigest()
def generate(spec,seed):
    rng=np.random.Generator(np.random.PCG64(seed))
    arrays=[rng.uniform(-.5,.5,shape).astype('<f8',copy=False) for shape in spec['shapes']]
    k=spec['kernel']
    if k in ('cholesky','ludcmp'):
        x=arrays[0]; n=x.shape[0]
        # Guaranteed SPD. Dense and well-conditioned, unlike a diagonal test fixture.
        arrays[0]=x@x.T+n*np.eye(n)
    if k=='durbin':
        arrays[0]*=.4/len(arrays[0]) # strict diagonal dominance of the reference Toeplitz system
    return arrays
def read_cache(path,spec):
    with path.open('rb') as f:
        result=[]
        for shape in spec['shapes']:
            count=int(np.prod(shape))
            arr=np.fromfile(f,dtype='<f8',count=count)
            if len(arr)!=count: raise ValueError('truncated cache')
            result.append(arr.reshape(shape))
        if f.read(1):raise ValueError('trailing cache bytes')
    return result
def inputs(spec,seed,regenerate=False):
    heavy=spec['size']=='LARGE' and spec['kernel'] in ('cholesky','ludcmp')
    if not heavy or regenerate:return generate(spec,seed),'generated'
    p=CACHE/(spec['stem']+'.verify.'+str(seed)+'.bin');manifest=p.with_suffix('.json')
    with (CACHE/(p.name+'.lock')).open('a+b') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        if not (p.exists() and manifest.exists()):
            before=generate(spec,seed)
            with tempfile.NamedTemporaryFile(dir=CACHE,delete=False) as tmp:
                for a in before:a.tofile(tmp)
                tmpname=Path(tmp.name)
            after=read_cache(tmpname,spec)
            checks=[]
            for name,a,b in zip(spec['names'],before,after):
                checks.append(dict(buffer=name,shape=list(a.shape),bytes=a.nbytes,source_sha256=digest(a),loaded_sha256=digest(b),byte_equal=bool(np.array_equal(a.view('u1'),b.view('u1')))))
            if not all(x['byte_equal'] for x in checks):raise ValueError('serialization changed input bytes')
            tmpname.replace(p)
            m=manifest.with_suffix('.json.tmp')
            m.write_text(json.dumps(dict(seed=seed,format='little-endian binary64 C order',file=str(p),buffers=checks),indent=1));m.replace(manifest)
        expected=json.loads(manifest.read_text())
        after=read_cache(p,spec)
        if [digest(a) for a in after]!=[x['source_sha256'] for x in expected['buffers']]:raise ValueError('cache digest mismatch')
        return after,'cached'
