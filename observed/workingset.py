import re,math,hashlib,json,csv
from pathlib import Path
base=Path('dependencies/polybench-tiramisu')
kernels={'gemm':'gemm','2mm':'2mm','3mm':'3mm','atax':'atax','mvt':'mvt','covariance':'covariance','jacobi-2d':'jacobi2d','fdtd-2d':'fdtd_2d','seidel-2d':'seidel2d','cholesky':'cholesky','durbin':'durbin','ludcmp':'ludcmp'}
# Interior, single-stage illustrative footprints. No schedule search or legality assumption.
tiles={
'gemm':(768,'16x16x16 reduction microregion: A,B,C'),
'2mm':(768,'first product only, 16x16x16: A,B,tmp'), '3mm':(768,'first product only, 16x16x16: A,B,AB'),
'atax':(288,'16x16 first product: A[16,16],x[16],Ax[16]'),
'mvt':(288,'16x16 first product: A[16,16],y1[16],x1[16]'),
'covariance':(272,'centering phase: data[16,16],mean[16]'),
'jacobi-2d':(576,'one 16x16 five-point half-step: source 256+4*16, destination 256; excludes four diagonal corners'),
'seidel-2d':(324,'one 16x16 nine-point in-place step: (16+2)^2'),
'fdtd-2d':(528,'one 16x16 interior ey update: ey[16,16],hz[17,16]'),
'cholesky':(None,'triangular in-place region depends on chosen i,j,k and diagonal'),
'durbin':(None,'stage k and active reversed-index intervals are unspecified'),
'ludcmp':(None,'triangular solve stage and i,j,k alignment are unspecified')}
cache=Path('/sys/devices/system/cpu/cpu0/cache')
def capacity(level):
 s=next((d/'size').read_text().strip() for d in cache.glob('index*') if (d/'level').read_text().strip()==str(level));return int(s[:-1])*{'K':1024,'M':1024**2}[s[-1]]
l2,l3=capacity(2),capacity(3);rows=[]
for k,stem in kernels.items():
 for size in ['MEDIUM','LARGE']:
  g,=base.rglob(f'function_{stem}_{size}_generator.cpp'); c=g.read_text()
  a=re.findall(r'\bbuffer\s+(\w+)\s*\(\s*"[^"]+",\s*\{([^}]*)\}\s*,\s*p_(\w+),\s*(a_\w+)\)',c)
  assert len(a)==len(re.findall(r'^\s*buffer\s+\w+',c,re.M)) and a
  terms=[];total=0
  for name,ds,dt,role in a:
   shape=list(map(int,ds.split(',')));assert dt=='float64'
   total+=8*math.prod(shape);terms.append(f'{name}[{ds}]/{role}')
  t,why=tiles[k];rows.append(dict(kernel=k,size=size,generator=str(g),generator_sha256=hashlib.sha256(g.read_bytes()).hexdigest(),dtype='float64',buffers=';'.join(terms),W_program_bytes=total,C_L2_bytes=l2,C_L3_bytes=l3,W_over_L2=total/l2,W_over_L3=total/l3,capacity_class='CACHE_RESIDENT_CANDIDATE' if total<=l3 else 'EXCEEDS_LOCAL_LLC',fits_level='L2' if total<=l2 else ('L3' if total<=l3 else 'none'),W_tile_bytes=t*8 if t else 'FOOTPRINT_UNKNOWN',tile_scope=why))
with open('working_set_report.csv','w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print([(r['kernel'],r['size'],r['W_program_bytes'],r['fits_level']) for r in rows])
