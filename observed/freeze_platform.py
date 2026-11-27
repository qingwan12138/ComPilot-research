from pathlib import Path
import json,os,platform,hashlib,re,csv,statistics,subprocess,yaml
p=Path.cwd()
def sh(c):return subprocess.check_output(c,text=True).strip()
def emit(f,k,d): Path(f).write_text(yaml.safe_dump({k:d},allow_unicode=True,sort_keys=False))
f=Path('analyses/P0/native-current')
attrs=Path('/proc/cpuinfo').read_text().split('\n\n')[0]
cache=Path('/sys/devices/system/cpu/cpu0/cache')
caches={}
for d in cache.glob('index*'):
 raw={k:(d/k).read_text().strip() for k in ['level','type','size','coherency_line_size','shared_cpu_list']}
 caches[(raw['level'],raw['type'])]=raw
def size(level,typ):
 s=caches[str(level),typ]['size'];return int(s[:-1])*{'K':1024,'M':1048576}[s[-1]]
targets={x.read_text().strip() for x in f.rglob('*.target')};assert targets=={'x86-64-linux-avx-large_buffers-sse41'}
t=dict(arch=platform.machine(),cpu_model=re.search(r'model name\s*:\s*(.+)',attrs)[1],l1d_bytes_per_core=size(1,'Data'),l2_bytes_per_core=size(2,'Unified'),l3_bytes=size(3,'Unified'),cache_line_bytes=int(caches['1','Data']['coherency_line_size']),l3_sharing_topology=sorted({x.read_text().strip() for x in Path('/sys/devices/system/cpu').glob('cpu[0-9]*/cache/index3/shared_cpu_list')}),cpu_reported_isa=re.search(r'^flags\s*:\s*(.+)',attrs,re.M)[1].split(),compiler_target=next(iter(targets)),compiler_triple='x86_64--linux-gnu',enabled_isa=['sse41','avx'],simd_width_bytes_effective=32,simd_basis='maximum register width enabled in emitted kernel Target; actual instruction mix is per kernel',perf_counters_available=False)
emit('target_profile.yaml','target_profile',t)
emit('execution_profile.yaml','execution_profile',dict(num_threads=4,cpu_affinity=[0,1,2,3],numa_policy='inherited default; first touch on node 0 for fresh benchmark processes; no explicit membind',omp_num_threads=4,halide_num_threads=4,omp_proc_bind='close',omp_places='cores',openblas_verify_threads=1,build_affinity_smoke='4-9',build_affinity_toolchain='4-15',model_service_affinity='10-15',kernel_workers_simultaneous=1,cgroup_cpu_quota=Path('/sys/fs/cgroup/cpu.max').read_text().strip(),cgroup_memory_max=int(Path('/sys/fs/cgroup/memory.max').read_text()),gpu=sh(['nvidia-smi','--query-gpu=name,memory.total,driver_version','--format=csv,noheader'])))
perf=Path('analyses/P0/perf-raw.txt').read_text()
events=['cycles','instructions','L1-dcache-load-misses','LLC-load-misses','branch-misses']
assert all(perf.count('No permission to enable '+e+' event.')==3 for e in events)
Path('perf_capability_report.md').write_text('# P0-3 计数器校验\n\n本容器 perf_event_paranoid=4。用原生 perf stat 逐项独立申请计数器，每项 3 次。\n\n|事件|证据|\n|---|---|\n'+''.join('|'+e+'|3/3 权限拒绝，退出码 255|\n' for e in events)+'\n事件打开前即失败。硬件支持性、multiplex 比例、读数重复性、采集开销与 <3% 阈值均不可测。冻结 perf_counters_available=false，后续 M4 限 Tier-1 静态模式。原始输出见 analyses/P0/perf-raw.txt。\n')
rows=list(csv.DictReader((f/'paired.csv').open()))
notes=[]
for k in ['gemm','2mm','jacobi2d','cholesky']:
 vals={m:[float(r['ms']) for r in rows if r['kernel']==k and r['toolchain']==m] for m in ['tiramisu','clang']}
 assert all(len(v)==11 for v in vals.values())
 l=next((f/k).glob('*.o.ll')).read_text();a=next((f/k).glob('*.o.s')).read_text();fn='function_'+k+'_MEDIUM'
 body=a.partition('\n'+fn+':')[2].partition('.Lfunc_end')[0]
 ir=l.partition('@'+fn+'(')[2].partition('\n}')[0]
 evidence=dict(kernel=k,entry_asm_found=bool(body),xmm=body.count('%xmm'),ymm=body.count('%ymm'),zmm=body.count('%zmm'),fma_mnemonics=len(re.findall(r'\bvfn?m(?:add|sub)\w*',body)),op_flags=sorted(set(re.findall(r'\bf(?:add|sub|mul|div) ((?:(?:fast|nnan|ninf|nsz|arcp|contract|afn|reassoc) )*)',ir))),vector_fp_ir=sorted(set(re.findall(r'<\d+ x double>',ir))))
 (f/k/'vector-evidence.json').write_text(json.dumps(evidence,indent=1))
 notes.append('|'+k+'|'+ '|'.join(f'{statistics.median(vals[m]):.4f}' for m in ['tiramisu','clang'])+'|'+str(evidence['ymm'])+'|')
Path('compiler_flags_report.md').write_text('''# P0-1 最终 kernel 与 Clang 对标

Tiramisu ef8659c、TiraLib 679fd12、TiraLibCpp 822345c、Halide 14.0.0。实际生成器、server、wrapper 与最终内核分开取证。Tiramisu 宿主库由 CMake 以 -g -O0 构建，TiraLib 函数 server 为 G++ -O3，独立基准 generator 为 G++ -O3 -std=c++17 -fno-rtti。server 的 execution_no_check 在独立原生合法性判定后重放同一调度，最终调用 tiramisu::codegen。TiraLibCpp 使用 g++ -shared 链接已生成的 .o。测速 wrapper 固定为 PolyBench 单次 fresh-process harness；TiraLib 自带随机常数输入 wrapper 不用于正确性标签。

Halide Module::compile 实际捕获的 target 为 x86-64-linux-avx-large_buffers-sse41。最终 LLVM IR triple 为 x86_64--linux-gnu。Halide 14 同版本源码 CodeGen_LLVM.cpp 将优化管线设为 O3，浮点 flags 由 Halide IR lowering 提供；这一步没有 clang -O 参数。四题均用不带观察器的正常构建和带观察器的构建对照，逐题对象 SHA256 完全相同。目标启用 AVX，最大有效寄存器宽度 32 字节，未启用 FMA feature。实际内核各指令和浮点 flags 可查逐题 .o.s、.o.ll、vector-evidence.json。未调度的四题没有并行调度标记。Halide 的并行运行时受 HL_NUM_THREADS 控制；wrapper 的 OpenMP 链接参数不能证明 kernel 已并行。使用 Halide 的 HL_LLVM_ARGS 重新生成四题对象，收集 LLVM vector pass 的成功、未矢量化和分析 remarks。四个输出对象均与原始对象哈希一致。vector-remarks.log 包含运行时辅助函数，逐 kernel 的结论结合优化后 IR 和入口汇编核对。实测 kernel 浮点运算的 IR flags 包括 reassoc、nnan、ninf、nsz、contract、afn；四个入口均未发现 FMA 指令。Clang 侧确实收集了成功及未矢量化 remarks。

对照使用 PolyBench/C 4.2.1-beta 的 clang-14 -O3 -march=native -fopenmp，固定 MEDIUM、float64、同一 CPU 集和 4 线程上限。原版 C kernel 没有增加 OpenMP pragma。原始初始化与计时窗口来自 PolyBench，两侧每块各一次新进程内的 kernel 调用，共 11 块。Clang 使用更宽的 native ISA，以下是各自实际后端的参考对照。独立数值检验另用有符号随机输入，Cholesky 使用正定矩阵，Jacobi 同时检验 A、B 及边界。

|MEDIUM|未调度 Tiramisu 中位 ms|Clang 中位 ms|入口汇编中的 ymm 引用数|
|---|---:|---:|---:|
'''+ '\n'.join(notes)+'\n\n原始交错顺序及计时见 analyses/P0/native-current/paired.csv。目标、IR、汇编、输出校验和与验证误差均在同目录的分题子目录。Clang 的命令、remarks 和 IR 在 analyses/P0/clang/。\n')
