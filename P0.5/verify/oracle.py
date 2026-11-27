"""Independent oracle and checks for the entire public ABI. Original C source is linked separately."""
import ctypes as C
from inputs import np,digest,V
class Type(C.Structure):_fields_=[('code',C.c_uint8),('bits',C.c_uint8),('lanes',C.c_uint16)]
class Dim(C.Structure):_fields_=[('min',C.c_int32),('extent',C.c_int32),('stride',C.c_int32),('flags',C.c_uint32)]
class Buf(C.Structure):_fields_=[('device',C.c_uint64),('interface',C.c_void_p),('host',C.c_void_p),('flags',C.c_uint64),('type',Type),('dimensions',C.c_int32),('dim',C.POINTER(Dim)),('padding',C.c_void_p)]
def buffer(a):
    dims=(Dim*a.ndim)(*[Dim(0,n,st//8,0) for n,st in zip(a.shape[::-1],a.strides[::-1])])
    return Buf(0,None,a.ctypes.data,0,Type(2,64,1),a.ndim,dims,None)
def call_candidate(so,spec,arrays):
    fn=getattr(C.CDLL(str(so)),spec['stem']);fn.argtypes=[C.POINTER(Buf)]*len(arrays);fn.restype=C.c_int
    args=[buffer(a) for a in arrays]
    return int(fn(*[C.byref(a) for a in args]))
def expected(spec,inputs):
    result=[a.copy() for a in inputs];steps=spec['steps']
    fn=C.CDLL(str(V/'bin'/(spec['stem']+'_ref.so'))).reference
    fn.argtypes=[C.POINTER(C.c_void_p),C.c_int];fn.restype=C.c_int
    def call(arrays,steps):
        args=(C.c_void_p*len(arrays))(*[a.ctypes.data for a in arrays])
        if fn(args,steps):raise RuntimeError('reference failed')
    last_step={}
    if not steps:call(result,0)
    else:
        call(result,steps-1)
        previous=[a.copy() for a in result]
        final_args=result.copy()
        if spec['kernel']=='fdtd-2d':final_args[-1]=result[-1][-1:]
        call(final_args,1)
        for name,old,new in zip(spec['names'],previous,result):
            if name in LIVE[spec['kernel']]:
                last_step[name]=float(np.max(np.abs(new-old)))
    return result,last_step
LIVE={'gemm':{'C'},'2mm':{'D'},'3mm':{'E'},'atax':{'y'},'mvt':{'x1','x2'},'covariance':{'data','cov'},'jacobi-2d':{'A','B'},'seidel-2d':{'A'},'fdtd-2d':{'ex','ey','hz'},'cholesky':{'A'},'ludcmp':{'A','y','x'},'durbin':{'y'}}
# Absolute plus relative bounds, calibrated for binary64 reduction lengths up to 2,100.
TOL={
 'gemm':(2e-11,5e-12),'2mm':(3e-10,1e-11),'3mm':(4e-10,1e-11),
 'atax':(2e-10,1e-11),'mvt':(2e-11,5e-12),'covariance':(2e-12,5e-12),
 'jacobi-2d':(3e-14,2e-12),'fdtd-2d':(2e-11,1e-11),'seidel-2d':(5e-14,2e-12),
 'cholesky':(1e-11,2e-12),'ludcmp':(3e-11,2e-12),'durbin':(2e-14,3e-12)}
def samebits(a,b):return np.array_equal(a.view('u8'),b.view('u8'))
def inspect(spec,src,actual,ref,last_step):
    k=spec['kernel'];atol,rtol=TOL[k];checks={};metrics={};detail={}
    for name,o,a,e in zip(spec['names'],src,actual,ref):
        finite=bool(np.isfinite(a).all() and np.isfinite(e).all())
        checks[name+'_finite']=finite
        if name in LIVE[k]:
            checks[name+'_all_values']=finite and bool(np.allclose(a,e,atol=atol,rtol=rtol,equal_nan=False))
            detail[name]={'role':'mutable','max_abs_error':float(np.max(np.abs(a-e))) if finite else None}
        else:
            checks[name+'_unchanged']=bool(samebits(a,o) and samebits(e,o))
            detail[name]={'role':'immutable','byte_equal':checks[name+'_unchanged']}
    if k in ('jacobi-2d','seidel-2d'):
        for name,o,a in zip(spec['names'],src,actual):
            checks[name+'_all_boundaries']=bool(samebits(a[[0,-1],:],o[[0,-1],:]) and samebits(a[:,[0,-1]],o[:,[0,-1]]))
    if k=='fdtd-2d':
        ex,ey,hz,fict=actual
        checks.update(ex_first_column=bool(samebits(ex[:,0],src[0][:,0])),ey_first_row_final_forcing=bool(np.all(ey[0]==src[-1][-1])),hz_last_row=bool(samebits(hz[-1],src[2][-1])),hz_last_column=bool(samebits(hz[:,-1],src[2][:,-1])))
    for name,difference in last_step.items():
        # A one-short candidate must differ from the reference beyond tolerance.
        idx=spec['names'].index(name)
        checks[name+'_distinguish_one_short']=bool(difference>atol+rtol*np.max(np.abs(ref[idx])))
    def residual(name,diff,den):
        v=float(np.linalg.norm(diff)/max(float(den),np.finfo(float).tiny))
        checks[name]=bool(np.isfinite(v) and v<=2e-12);metrics[name]=v if np.isfinite(v) else None
    if k=='cholesky':
        a=actual[0];lower=np.tril(a);original=src[0]
        checks['positive_diagonal']=bool(np.all(np.diag(a)>0))
        ix=np.triu_indices(len(a),1);checks['upper_unchanged']=bool(samebits(a[ix],original[ix]))
        residual('LLt_minus_A',lower@lower.T-original,np.linalg.norm(original))
    if k=='ludcmp':
        lu,b,y,x=actual;original=src[0]
        lower=np.tril(lu,-1)+np.eye(len(b));upper=np.triu(lu)
        checks['nonzero_diagonal']=bool(np.all(np.diag(upper)!=0))
        residual('LU_minus_A',lower@upper-original,np.linalg.norm(original))
        residual('Ly_minus_b',lower@y-b,np.linalg.norm(b))
        residual('Ux_minus_y',upper@x-y,np.linalg.norm(y))
        residual('Ax_minus_b',original@x-b,np.linalg.norm(b))
    if k=='covariance':checks['symmetry']=bool(np.array_equal(actual[1],actual[1].T))
    if k=='durbin':
        r,y=actual;col=np.r_[1.,r[:-1]]
        # Toeplitz residual from the convolution identity, independent of the recursion.
        times=np.convolve(y,np.r_[col[:0:-1],col],mode='full')[len(y)-1:2*len(y)-1]
        residual('Toeplitz_y_plus_r',times+r,np.linalg.norm(r))
    return checks,metrics,detail
