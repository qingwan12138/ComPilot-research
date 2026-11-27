"""P0 independent binary-level verifier. Runs in a fresh process for each candidate."""
import ctypes as C
import sys, json, hashlib, time
from pathlib import Path
import numpy as np
class Type(C.Structure):
 _fields_=[('code',C.c_uint8),('bits',C.c_uint8),('lanes',C.c_uint16)]
class Dim(C.Structure):
 _fields_=[('min',C.c_int32),('extent',C.c_int32),('stride',C.c_int32),('flags',C.c_uint32)]
class Buf(C.Structure):
 _fields_=[('device',C.c_uint64),('interface',C.c_void_p),('host',C.c_void_p),('flags',C.c_uint64),('type',Type),('dimensions',C.c_int32),('dim',C.POINTER(Dim)),('padding',C.c_void_p)]
def buffer(a):
 h,w=a.shape; dims=(Dim*2)(Dim(0,w,1,0),Dim(0,h,w,0))
 return Buf(0,None,a.ctypes.data,1,Type(2,64,1),2,dims,None)
def reference(k,seed):
 rng=np.random.default_rng(seed)
 def mat(h,w): return rng.uniform(-0.5,0.5,(h,w))
 if k=='gemm':
  a,b,c=mat(200,240),mat(240,220),mat(200,220)
  return [a,b,c],[a,b,1.5*(a@b)+1.2*c],{2},(2e-12,2e-12)
 if k=='2mm':
  a,b,c,d=mat(180,210),mat(210,190),mat(190,220),mat(180,220)
  return [a,b,c,d],[a,b,c,1.2*d+((1.5*a)@b)@c],{3},(1e-11,5e-12)
 if k=='jacobi2d':
  a,b=mat(250,250),mat(250,250);ra,rb=a.copy(),b.copy()
  def update(dest,src):
   dest[1:-1,1:-1]=0.2*(src[1:-1,1:-1]+src[1:-1,:-2]+src[1:-1,2:]+src[2:,1:-1]+src[:-2,1:-1])
  for _ in range(100):update(rb,ra);update(ra,rb)
  return [a,b],[ra,rb],{0,1},(3e-14,2e-12)
 if k=='cholesky':
  x=mat(400,400);a=x@x.T+400*np.eye(400)
  return [a],[np.linalg.cholesky(a)+np.triu(a,1)],{0},(4e-12,2e-12)
 raise ValueError(k)
def verify(k,libname,seed):
 begin=time.perf_counter(); arrays,expected,live,tol=reference(k,seed)
 copies=[a.copy() for a in arrays]; checksum=hashlib.sha256(b''.join(a.tobytes() for a in copies)).hexdigest()
 lib=C.CDLL(str(Path(libname).resolve())); fn=getattr(lib,'function_'+k+'_MEDIUM')
 fn.argtypes=[C.POINTER(Buf)]*len(arrays);fn.restype=C.c_int
 outputs=[];checks=[];maxerr=0
 for trial in range(2):
  for dst,src in zip(arrays,copies):dst[:]=src
  args=[buffer(a) for a in arrays];rc=fn(*[C.byref(x) for x in args]);checks.append(rc==0)
  for i,(x,y) in enumerate(zip(arrays,expected)):
   checks.append(bool(np.isfinite(x).all()))
   if i in live:
    checks.append(bool(np.allclose(x,y,atol=tol[0],rtol=tol[1])));maxerr=max(maxerr,float(np.max(np.abs(x-y))))
    if k=='jacobi2d':checks.append(bool(np.array_equal(x[[0,-1]],copies[i][[0,-1]]) and np.array_equal(x[:,[0,-1]],copies[i][:,[0,-1]])))
    if k=='cholesky':checks.append(bool(np.array_equal(np.triu(x,1),np.triu(copies[i],1)) and np.linalg.norm(np.tril(x)@np.tril(x).T-copies[i])/np.linalg.norm(copies[i]) < 1e-12))
   else:checks.append(bool(np.array_equal(x,copies[i])))
  outputs.append(hashlib.sha256(b''.join(arrays[i].tobytes() for i in sorted(live))).hexdigest())
 return dict(status='VALID' if all(checks) and outputs[0]==outputs[1] else 'INVALID',seed=seed,input_hash=checksum,output_hashes=outputs,max_abs_error=maxerr,atol=tol[0],rtol=tol[1],wall_s=time.perf_counter()-begin)
if __name__=='__main__':
 print(json.dumps(verify(sys.argv[1],sys.argv[2],int(sys.argv[3])),allow_nan=False))
