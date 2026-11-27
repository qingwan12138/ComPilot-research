"""Read artifacts only. Takes output directory. Source observed/current_env.sh first."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

p = Path("/root/ComPilot-research/feasibility-v1.1")
d = Path("/root/autodl-tmp/ComPilot-research/feasibility-v1.1")
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
kernel = "function_2mm_MEDIUM"

def cmd(*args):
    return subprocess.check_output([str(a) for a in args], text=True)
def h(data):
    return hashlib.sha256(data).hexdigest()
def file_record(path):
    return dict(path=str(path), resolved=str(path.resolve()), sha256=h(path.read_bytes()))
def elf_record(path):
    x=file_record(path)
    image=path.read_bytes()
    sections={}
    for line in cmd("objdump","-h",path).splitlines():
        m=re.match(r"\s*\d+\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+[0-9a-f]+\s+([0-9a-f]+)\s+",line)
        if m:
            name,size,vma,offset=m.groups()
            sections[name]=(int(size,16),int(vma,16),int(offset,16))
    size,vma,ofs=sections[".text"]
    x["text_sha256"]=h(image[ofs:ofs+size])
    x["linkage"]=[t.strip() for t in cmd("readelf","-d",path).splitlines()
                  if any(s in t for s in ("NEEDED","RUNPATH","RPATH"))]
    if path.suffix!=".o":
        x["resolved_libraries"]=[re.sub(r"\s+\(0x[\da-f]+\)","",t.strip()) for t in cmd("ldd",path).splitlines()]
    symbols=cmd("nm","-S",path)
    fn=re.search(r"^([0-9a-f]+) ([0-9a-f]+) [Tt] "+kernel+r"$", symbols,re.M)
    if fn:
        start,extent=map(lambda v:int(v,16),fn.groups())
        if ".text."+kernel in sections:
            _,vma,ofs=sections[".text."+kernel]
        begin=ofs+start-vma
        x["kernel_address_hex"]=hex(start)
        x["kernel_size_bytes"]=extent
        x["kernel_bytes_sha256"]=h(image[begin:begin+extent])
        if path.suffix!=".o":
            # Two arithmetic-loop ranges, including back edges. Extents determined
            # from objdump and archived alongside raw and normalized disassembly.
            x["first_loop_0x90_0x118_sha256"]=h(image[begin+0x90:begin+0x118])
            x["second_loop_0x130_0x1c0_sha256"]=h(image[begin+0x130:begin+0x1c0])
            dis=cmd("objdump","-dw","--no-show-raw-insn","--disassemble="+kernel,path)
            norm=[]
            for line in dis.splitlines():
                a=re.match(r"\s*([0-9a-f]+):\s*(.+)$",line)
                if not a: continue
                pc,ins=a.groups()
                ins=ins.split("#")[0].strip()
                if "%rip" in ins:
                    # Keep literal double values where dereferenced. Other RIP
                    # references are error-path strings or jump table addresses.
                    target=re.search(r"#\s*([0-9a-f]+)",line)
                    data=""
                    if target and ins.startswith("vmovsd"):
                        addr=int(target[1],16)
                        for length,va,off in sections.values():
                            if va<=addr<va+length:
                                data="["+image[off+addr-va:off+addr-va+8].hex()+"]"
                                break
                    ins=re.sub(r"-?0x[0-9a-f]+\(%rip\)","RIP"+data,ins)
                ins=re.sub(r"\b[0-9a-f]+ <([^>]+)>",r"<\1>",ins).replace("@plt>"," >").replace(" >",">")
                norm.append(hex(int(pc,16)-start)+" "+" ".join(ins.split()))
            text="\n".join(norm)+"\n"
            x["normalized_kernel_sha256"]=h(text.encode())
            (out/(x["sha256"][:12]+"-disassembly.txt")).write_text(dis)
            (out/(x["sha256"][:12]+"-normalized.txt")).write_text(text)
    return x

files={}
sources={}
for snapshot in ("native","native-current"):
    path=p/"analyses/P0"/snapshot/"2mm"
    for name in ("native_run","kern.so",kernel+".o"):
        files[snapshot+"/"+name]=elf_record(path/name)
    for name in (kernel+"_wrapper.cpp",kernel+"_wrapper.h",kernel+"_init.h",kernel+"_generator.cpp"):
        sources[snapshot+"/"+name]=file_record(path/name)
for seed in (11,23):
    path=d/f"confirm/P0-2mm-MEDIUM-s{seed}"
    for name in ("base","base.so","selected","selected.so"):
        if name=="selected.so":
            files[f"s{seed}/{name}"]=file_record(path/name)
        else:
            files[f"s{seed}/{name}"]=elf_record(path/name)
for f in (p/"dependencies/polybench-tiramisu/utilities").glob("*"):
    if f.is_file():
        sources["utilities/"+f.name]=file_record(f)
for f in ("paired.py","confirm_winners.py","current_env.sh","native_env.sh","verify_object.py"):
    sources["observed/"+f]=file_record(p/"observed"/f)
(out/"binaries.json").write_text(json.dumps(dict(files=files,sources=sources),indent=2)+"\n")

