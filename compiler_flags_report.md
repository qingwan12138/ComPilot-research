# P0-1 最终 kernel 与 Clang 对标

Tiramisu ef8659c、TiraLib 679fd12、TiraLibCpp 822345c、Halide 14.0.0。实际生成器、server、wrapper 与最终内核分开取证。Tiramisu 宿主库由 CMake 以 -g -O0 构建，TiraLib 函数 server 为 G++ -O3，独立基准 generator 为 G++ -O3 -std=c++17 -fno-rtti。server 的 execution_no_check 在独立原生合法性判定后重放同一调度，最终调用 tiramisu::codegen。TiraLibCpp 使用 g++ -shared 链接已生成的 .o。测速 wrapper 固定为 PolyBench 单次 fresh-process harness；TiraLib 自带随机常数输入 wrapper 不用于正确性标签。

Halide Module::compile 实际捕获的 target 为 x86-64-linux-avx-large_buffers-sse41。最终 LLVM IR triple 为 x86_64--linux-gnu。Halide 14 同版本源码 CodeGen_LLVM.cpp 将优化管线设为 O3，浮点 flags 由 Halide IR lowering 提供；这一步没有 clang -O 参数。四题均用不带观察器的正常构建和带观察器的构建对照，逐题对象 SHA256 完全相同。目标启用 AVX，最大有效寄存器宽度 32 字节，未启用 FMA feature。实际内核各指令和浮点 flags 可查逐题 .o.s、.o.ll、vector-evidence.json。未调度的四题没有并行调度标记。Halide 的并行运行时受 HL_NUM_THREADS 控制；wrapper 的 OpenMP 链接参数不能证明 kernel 已并行。使用 Halide 的 HL_LLVM_ARGS 重新生成四题对象，收集 LLVM vector pass 的成功、未矢量化和分析 remarks。四个输出对象均与原始对象哈希一致。vector-remarks.log 包含运行时辅助函数，逐 kernel 的结论结合优化后 IR 和入口汇编核对。实测 kernel 浮点运算的 IR flags 包括 reassoc、nnan、ninf、nsz、contract、afn；四个入口均未发现 FMA 指令。Clang 侧确实收集了成功及未矢量化 remarks。

对照使用 PolyBench/C 4.2.1-beta 的 clang-14 -O3 -march=native -fopenmp，固定 MEDIUM、float64、同一 CPU 集和 4 线程上限。原版 C kernel 没有增加 OpenMP pragma。原始初始化与计时窗口来自 PolyBench，两侧每块各一次新进程内的 kernel 调用，共 11 块。Clang 使用更宽的 native ISA，以下是各自实际后端的参考对照。独立数值检验另用有符号随机输入，Cholesky 使用正定矩阵，Jacobi 同时检验 A、B 及边界。

|MEDIUM|未调度 Tiramisu 中位 ms|Clang 中位 ms|入口汇编中的 ymm 引用数|
|---|---:|---:|---:|
|gemm|3.1209|1.7510|343|
|2mm|8.8320|18.3930|0|
|jacobi2d|7.2389|5.4940|105|
|cholesky|9.2700|12.7360|0|

原始交错顺序及计时见 analyses/P0/native-current/paired.csv。目标、IR、汇编、输出校验和与验证误差均在同目录的分题子目录。Clang 的命令、remarks 和 IR 在 analyses/P0/clang/。
