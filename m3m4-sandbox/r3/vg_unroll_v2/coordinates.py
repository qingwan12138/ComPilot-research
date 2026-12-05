"""Prove whole-domain equality of consecutive native schedule coordinate maps."""
from hashlib import sha256
from pathlib import Path
import fcntl
import math
import subprocess

HERE = Path(__file__).resolve().parent
CACHE = Path("/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.6-final/vg/witnesses")

def executable(program):
    from tiralib.config import BaseConfig
    config = BaseConfig.base_config
    source = (HERE / "coordinate_witness.cpp.in").read_text().replace("@PROGRAM_BODY@", program.body)
    source=source.replace("@BUFFERS@",",".join("&"+name for name in program.IO_buffer_names))
    digest = sha256(source.encode()).hexdigest()
    directory = CACHE / digest
    directory.mkdir(parents=True, exist_ok=True)
    binary = directory / "coordinate_witness"
    with (directory / "build.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not binary.is_file():
            cpp = directory / "source.cpp"
            cpp.write_text(source)
            includes = ["-I"+p for p in config.dependencies.includes]
            libraries = ["-L"+p for p in config.dependencies.libs]
            rpath = "-Wl,-rpath," + ":".join(config.dependencies.libs)
            cmd = [config.env_vars["CXX"], "-std=c++17","-fno-access-control","-O1",str(cpp),*includes,*libraries,rpath,
                   "-ltiramisu","-ltiramisu_auto_scheduler","-lHalide","-lisl","-lTiraLibCPP",
                   "-lz","-o",str(directory/"building")]
            subprocess.run(cmd, cwd=directory, check=True, capture_output=True, timeout=100)
            (directory/"building").replace(binary)
    return binary

def capture(binary, schedule, roles, details=None):
    args = [str(binary), schedule]
    for name,row in roles.items():
        args.extend([name,str(len(row))])
    completed = subprocess.run(args, cwd=binary.parent, capture_output=True, text=True, timeout=60)
    if completed.returncode:
        raise ValueError(f"coordinate witness exited {completed.returncode}: {completed.stderr[-600:]}")
    out = completed.stdout
    ast = out.split("AST_BEGIN\n",1)[1].split("AST_END\n",1)[0]
    if details is not None:
        details["isl_c_ast"]=out.split("C_AST_BEGIN\n",1)[1].split("\nC_AST_END",1)[0]
        details["source_computations"]={}
        for line in out.splitlines():
            if line.startswith("OWNER\t"):
                _,child,parent=line.split("\t")
                if child in details["source_computations"]:
                    raise ValueError("native computation has multiple source owners")
                details["source_computations"][child]=parent
    maps = {}
    for line in out.splitlines():
        if line.startswith("MAP\t"):
            _,name,m = line.split("\t")
            maps[name] = m
    if set(maps) != set(roles):
        raise ValueError("witness computation membership mismatch")
    return ast,maps

def unroll_origin(binary, prior, level):
    """Read the lower bound of the trusted, *current* preceding schedule axis.

    The binder supplies its verified preceding map, never a proposal or source
    annotation. The frozen extrema witness rejects nonconstant/unbounded values.
    """
    if not isinstance(prior,str) or not prior.strip() or prior=='IDENTITY':
        raise ValueError('Unroll requires a certified preceding coordinate map')
    if type(level) is not int or level<0:
        raise ValueError('Unroll coordinate index is not certified')
    bounds=extrema(binary,prior,level)
    if (type(bounds.get('lower')) is not int or type(bounds.get('upper')) is not int
            or bounds['lower']>=bounds['upper']):
        raise ValueError('Unroll preceding coordinate origin is not provable')
    return bounds['lower']


def coordinate_change(rank, op, levels, factors, *, unroll_lower=None):
    initial = [f"x{i}" for i in range(rank)]
    result = initial.copy()
    if op == "Interchange":
        i,j = levels
        result[i],result[j] = result[j],result[i]
    if op == "Reverse":
        i, = levels
        result[i] = "-"+initial[i]
    if op in ("Unroll","Tile2D","Tile3D"):
        padded=op.startswith("Tile") and rank==levels[-1]
        axes = [initial[i] if i<rank else "0" for i in levels]
        if op=='Unroll':
            if type(unroll_lower) is not int:
                raise ValueError('Unroll requires a proven integer coordinate origin')
            if len(levels)!=1 or not 0<=levels[0]<rank:
                raise ValueError('invalid certified Unroll axis')
            if unroll_lower:axes=[f'{axis}-({unroll_lower})' for axis in axes]
        outer = [f"floor(({axis})/{size})" for axis,size in zip(axes,factors)]
        # mod binds to a term: bracket the entire translated Unroll operand.
        # Leave zero-origin Unroll and every Tile expression byte-identical.
        inner = [f"(({axis}) mod {size})" if op == 'Unroll' and unroll_lower
                 else f"({axis} mod {size})" for axis,size in zip(axes,factors)]
        result[levels[0]:levels[-1]+1] = outer + (inner[:-1] if padded else inner)
    if op == "Skew":
        i,j=levels
        a,b=factors
        gcd=math.gcd(a,b)
        a,b = a//gcd,b//gcd
        if b==1 or a==1:
            c,d = a-1,1
        elif b==-1 and a>1:
            c,d = 1,0
        else:
            d = next(d for d in range(1,102) if d*a % abs(b)==1)
            c = (d*a-1)//b
        result[i] = f"{a}*{initial[i]}+{b}*{initial[j]}"
        result[j] = f"{c}*{initial[i]}+{d}*{initial[j]}"
    return "{ ["+",".join(initial)+"] -> ["+",".join(result)+"] }"

def prove(binary, prior, current, change,piece=False):
    cmd = [str(binary),"--prove-piece" if piece else "--prove",prior,change,current]
    result = subprocess.run(cmd,cwd=binary.parent,capture_output=True,text=True,timeout=10)
    if result.returncode or result.stdout.strip()!="1":
        raise ValueError(f"native schedule coordinates disagree with {change}: {result.stderr[-400:]} ({current})")


def extrema(binary, relation, level):
    command=[str(binary),"--extrema",relation,str(level)]
    result=subprocess.run(command, cwd=binary.parent, capture_output=True, text=True, timeout=10)
    if result.returncode:
        raise ValueError("native representative coordinate extrema unavailable")
    lower,upper=map(int,result.stdout.split())
    return {"lower":lower, "upper":upper}
