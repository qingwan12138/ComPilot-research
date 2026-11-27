# 2mm MEDIUM 未调度基线复核

**结论。** 原始 24–25% 差距的量级可由这台机器上的实际运行核心重现。0–3 掩码允许同一单线程未调度对象在四个核心中的任一个上启动。复测时 CPU1/2 的 19 个样本均在 8.772–9.840 ms，CPU0/3 的 17 个样本均在 10.862–11.030 ms。在单核固定的复测中，三份实际可执行文件均重现该分组。历史记录只有允许掩码，无法恢复每一块的实际核心、频率和系统负载。Gate A 可以保留每个 run 自身的块内配对比；跨表的绝对时间需要匹配实际核心和测量时段。

## 原始读数

下表直接取每个块中身份为 `tiramisu` 或 `base` 的原始毫秒数。各系列内共 11 块。MAD 一列为 1.4826 × median(|x − median(x)|)。每次启动独立进程，时间单位为 ms。[逐条读数](historical_raw.csv) · [汇总与验证哈希](historical_summary.json)

|档案系列|配对对象|基线中位数|稳健波动|范围|基线先跑中位数|基线后跑中位数|
|---|---|---:|---:|---:|---:|---:|
|native，旧 Tiramisu 快照|Clang|10.831118|0.133616|8.901–11.003|10.830|10.886|
|native-current，Gate A 独立表|Clang|8.831978|0.220925|8.683–10.904|9.046|8.800|
|s11 confirmation|本 seed 交付对象|10.964155|0.133262|10.839–14.175|10.951|11.023|
|s23 confirmation|本 seed 交付对象|11.018991|0.094734|10.868–11.109|11.009|11.019|

两个 confirmation 基线相对独立表分别高 **24.14% / 24.76%**。原报告的加速比来自块内 `base/selected` 的中位数。用它乘以 selected 的边际中位数，一般得不到 base 的边际中位数。旧快照的同一 standalone 也出现 8.90–11.00 ms 两档。native-current 前两块为 10.904、10.830，此后九块都在 8.683–9.351 ms；两组 confirmation 的不同先后顺序都集中在约 11 ms。时间段和搭配任务均有变化，历史记录本身无法分离两者。

同一路径的 Clang 对照也从旧批次 22.777 降到当前批次 18.393 ms（旧/新 1.238×），与 Tiramisu 旧/新 1.226× 同向。服务器保留的 Clang ELF 的修改时间为 09:30，旧、当前配对 CSV 分别归档于 09:42、09:43，confirmation 约在 10:00。这支持批次运行条件影响，有别于单一 Tiramisu 编译产物差异。旧批次没有每个进程的可执行文件快照或时钟频率记录。

|其他 MEDIUM 核|standalone|s11 confirmation base|相对差异|s23 confirmation base|相对差异|
|---|---:|---:|---:|---:|---:|
|gemm|3.120899|3.283978|+5.23%|3.309965|+6.06%|
|jacobi2d|7.238865|6.989002|−3.45%|7.487536|+3.44%|
|cholesky|9.269953|9.290218|+0.22%|9.280920|+0.12%|

gemm 的两组偏差也超过 5%。各行均采用各确认系列全部实际 `base` 行，部分核有 40 块。[计算与出处](other_kernels.csv)

## 构建、输入与测量口径

- 旧版及当前版 standalone 可执行文件 SHA-256 都是 `1fbb92018b51…`，生成的 `.o` 都是 `3b56f8dcf033…`。两个 confirmation `base` 可执行文件都是 `9afbfcf87a93…`，通过 `$ORIGIN` 装载的 `base.so` 都指向同一个内容寻址对象 `8d5eab6920bf…`，两个 standalone 保存的 `kern.so` 也与之逐字相同。相同的 g++ `-O3 -std=c++17 -fno-rtti` 主程序源码与 2mm 初始化头文件，standalone 直接把 `.o` 链入 ELF，confirmation 用 `-l:base.so`。两者加载相同位置的 Halide 运行库。[目标、源文件、依赖、逐段哈希](provenance/binaries.json)
- 两种链接后，kernel 符号同为 558 B，两个算术循环机器码区间（相对函数地址 `[0x90,0x118)`、`[0x130,0x1c0)`）逐字相同。完整函数的原始字节因重定位而不同。保留寄存器、局部分支偏移与两枚 double 常量，将 RIP 地址及 PLT 标记归一化后，指令摘要均为 `4403c146617a…`。函数内没有并行调度调用。[standalone 汇编](provenance/1fbb92018b51-disassembly.txt) · [base.so 汇编](provenance/8d5eab6920bf-disassembly.txt)
- 计时 wrapper 的固定数组为 A[180,210]、B[210,190]、C[190,220]、D[180,220]，float64，初始值来自 PolyBench 的四条模运算，α=1.5、β=1.2。每个新进程分配并初始化数组，执行配置为 32,770 KiB 的 PolyBench 缓存冲洗例程，然后以 gettimeofday 环绕一次 kernel 调用。每进程无单独 kernel 预热。冲洗例程读 calloc 区，配置大小不能证明每个层级冷缓存。独立比较在四个核程序之间穿插，confirmation 在同一程序的 base/selected 间随机近似平衡先后顺序。归档版 `paired.py` 与 native-current 的顺序一致。旧快照 partner 的实际先后以 CSV 为准。
- 正确性使用另一进程。独立 standalone 验证 seed 191，搜索阶段未调度候选用 11/23，confirmation 用 47011/47023。NumPy 的 uniform 初始化生成独立验证数组，计时 wrapper 不读取这些随机种子。搜索阶段只取三次中的最小值反馈给模型，s11 原始读数为 9.315014、11.030912、10.886192，s23 为 10.868073、9.245872、9.510040。两种链接路径均曾测得快、慢档。[验证字段、搜索原始读数](historical_summary.json)

## 服务器交叉复测

2026-11-27 北京时间 10:33:56–10:34:10，取得项目独占计时锁后顺序运行。复用了三份真实 ELF 和原计时入口，未重新链接。控制进程限 CPU4–9，干净计时不注入探针。原配置的线程上限均为 4，OMP_PROC_BIND=close、OMP_PLACES=cores、NUMA 使用继承的 first-touch 策略。三份 ELF 的计时时刻输入均逐字等于按四条 PolyBench 公式重建的 1,272,800 字节，SHA-256 为 `f7e3a71cc6a7…`，输出 D 的哈希也同为 `64d3ffb15658…`。这些哈希来自额外运行的输入探针，不计入测速。[会话、输入和输出哈希](crossover-1/session.json)

每个主试验块包含 standalone、s11 base、s23 base 的全体，三者的六种排列各出现四次，合计 24 块、72 个新进程。各自边际中位数为 10.611、8.956、10.884 ms，三个范围分别为 8.662–13.749、8.731–13.038、8.711–11.105 ms。块内 `s11 base/standalone` 中位比为 **1.0060**，`s23 base/standalone` 为 **1.0044**，两个字节相同的 base 之比为 **1.0099**。前两者的名义 95% 次序统计量区间分别为 [0.814, 1.173]、[0.833, 1.233]，足以说明本次点估计接近 1，区间宽度不足以断言两条路径处处等效。持续漂移会影响独立块假设。[原始行](crossover-1/crossover.csv) · [完整分布及次序统计量](crossover-1/summary.json)

独立改变前驱任务，12 块中每块各执行一次 3 种前驱 × 2 种基线的全部组合。前驱取真实 Clang、s11 selected、s23 selected。三个条件下 `s11 base/standalone` 的块内中位比分别为 1.008、0.997、1.217，最后一种在 12/12 块中大于 1。前驱实验保留原 CPU0–3 掩码且未注入探针，单次具体落点未知。因此，顺序/前驱与调度落点仍可能耦合；单一配对顺序下的中位差不能概括所有条件。

诊断阶段先保持 CPU0–3 掩码共 36 次，随后随机化四种单核固定 × 三种 ELF，共做六块、72 次。表中自由落点按诊断记录的实际 CPU 分组，固定核的每一格都是六次 kernel 时间的中位数（ms）。

|实际 CPU|自由落点 n|自由落点中位|自由落点范围|固定 standalone|固定 s11 base|固定 s23 base|自由落点末端频率中位 GHz|
|---:|---:|---:|---:|---:|---:|---:|---:|
|0|8|10.992|10.896–11.030|13.252|11.050|11.041|2.100|
|1|11|8.837|8.772–9.840|9.053|8.808|8.912|2.385|
|2|8|8.950|8.934–9.002|8.974|8.931|8.963|2.358|
|3|9|10.889|10.862–10.949|10.906|10.959|10.894|2.099|

自由落点慢组/快组为 10.911/8.940，即 **1.220×**。固定 CPU3 与 CPU1 上三种 ELF 均重现约 2 ms 的差距，CPU0 偶有超过 18 ms 的读数。108/108 个诊断进程在 kernel 始末只有一个线程，有效掩码符合分组，起止落点一致，`se.nr_migrations` 增量为零。抽到的非文件匿名映射页在节点 1 的计数始终为零，采样覆盖整个进程的这类映射，无法定位每个数组或缓存层级。整个实验 cgroup 的 quota throttle 计数保持 4 次未增加。sysfs 频率是端点附近读数，未测整个 kernel 的平均周期。CPU0–3 的 intel_pstate governor、800 MHz 至 3.4 GHz 上下限相同。旧样本缺少这些诊断量，无法再分解当时的动态频率、SMT 竞争及主机负载。[原始诊断与分组](crossover-1/crossover.csv) · [CPU 策略](crossover-1/cpufreq-post.txt)

**后续比较口径。** 对单线程 2mm 的跨表绝对时间校准，采用同一固定物理核心并交错重跑两个未调度制品。对原本可并行的 selected 对象继续保留四核配置，报告同 run、同窗口的块内配对比，记录 base 的实际起止 CPU、迁移和轮次。若二者需要对照，应同时保留单核校准结果和四核交付结果。避免用 8.832 ms 替换其他时段的分母。

## 复现

本地在本目录执行 `python audit_history.py`。脚本默认读取上两级的原始压缩包，并重新生成三份历史数据。服务器路径固定为本次 P0 项目及其数据卷。

```bash
cd /root/ComPilot-research/feasibility-v1.1
source observed/current_env.sh
d=/root/autodl-tmp/ComPilot-research/feasibility-v1.1/gateA-followup-2mm-drift
/root/miniconda3/bin/python "$d/scripts/audit_binaries.py" "$d/provenance"
# 使用尚不存在的输出目录。脚本取得项目 configs/timing.lock 后才执行。
/root/miniconda3/bin/python "$d/scripts/crossover.py" "$d/repeat-$(date +%s)"
```

`crossover.py` 与 `clock_probe.c`、`input_probe.c` 一起放在同一目录。下载结果目录后运行 `python analyze_crossover.py 结果目录`。正式计时直接使用旧实际可执行文件，诊断运行才加载探针。[实验驱动](crossover.py) · [时钟边界探针](clock_probe.c) · [实际输入探针](input_probe.c) · [配对统计](analyze_crossover.py)

