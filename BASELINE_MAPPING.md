# ComPilot P0 基线映射

研究目录的 Git remote 为 qingwan12138/ComPilot-research。reference/ 是 Mascinissa/ComPilot 的独立只读 checkout。原版 compilot.py 从 generator 源码调用 TiramisuProgram.init_server，随后由 annots_to_c_prog 生成程序展示与 comp_ID。函数 server 走 FunctionServer 的编译入口。compiling_service.py 中另一条路径的 -O0 不能推断该 kernel 的优化等级。

P0 闭环复用固定版的程序注释、comp_ID 映射、compact 模板、文本解析、逐动作树更新、原生 TiraLib schedule 及合法性检查。每个独立 run 有私有缓存、独立 seed 标签、事件与 checkpoint，候选绑定保留变换前后树与实际参数。server 的 subset-unroll 检查与 execution_no_check 重放沿用固定版的序列化接口，仅在原生 legality 成功后进入重放。执行 wrapper 在同一对象上独立验对后测量，每候选记录 3 个 fresh-process 读数。最终交付另用独立输入、交错顺序复测。程序契约、配置和源哈希见 configs、working_set_report.csv 及 analyses/P0/workload-inventory。

本批是本地模型、独立验证与统一预算的 P0 工程闭环。P1 原版 N/C 校准使用不同 run_id；本轮记录不计入其分母。P0 未实现结构规划或参数选择策略。

## 源码与兼容性

- 固定 ComPilot 0344d337125541272edd068a3a05949ed0f39cd1，tree 14fc7de25df4ae728cb85db2adbc0e4ee57d7cf5。
- TiraLib 指定前缀解析为完整提交 679fd129f093f6861d69902b3ebbc7de7af45b6a。TiraLibCpp 为 822345c838bfd8ca832b07ab6ed2d8a76643fdcb。
- 初始机器无已安装的原生 Tiramisu 栈。论文提交 041afadf050899e33695600db6241024b2f46088 能生成四题未调度 kernel；构建 TiraLibCpp 时缺少 check_legality_of_parallelism。原始失败保存在 analyses/P0/build-native.log。
- 实验后端使用上游 ef8659c6dbd7b31e7d93e06df2a83d2b4bf31478，显式开启 USE_AUTO_SCHEDULER，Halide 14.0.0、ISL 0.24。源码、运行库和二进制身份见 analyses/P0/fingerprints.sha256。四道命名题通过注释与空调度功能测试，原生非空并行检查对 Jacobi 和 Cholesky 的探针返回 illegal。
- generator 来自作者仓库 polybench-tiramisu 2811a68a2adb22c74aaaa737de84008a8133ddc8；独立 C 参考为 PolyBench/C 4.2.1-beta 的发布包。设备原有 RC 模型是 DeepSeek-R1-Distill-Qwen-7B；本次独立准备 Qwen2.5-Coder-7B-Instruct。服务使用 RC 环境中的 vLLM 0.11.2 可执行程序，研究目录保留依赖清单。
- 测量分两份。独立对标在真实 generator 上生成未调度目标，捕获 Halide Target、IR、汇编，记录 Clang/原生配对结果。闭环通过原生 server 生成每个调度对象，存 SHA256，并在同一测量契约下独立验对、测速。

## 后续口径冻结

1. M4 以研究设计 §7.5 的 SKELETON_SINGLE_EDIT 为准。§7.6 样例的 STRUCTURE_SINGLE_CHANGE 已废弃。M2 关闭时，每个骨架以截至 as_of_T 的最佳已独立验对且实测的实例为代表；没有合格实例则标 UNKNOWN，handoff 标 M2_DISABLED。
2. P1 完整交付 154 个 run，上限 5430 T。独立 N/C 校准计入 16 个 run，N 与 C 各 8 个、各 240 T，合计 480 T。另有常规 120 个、长程 18 个。N/C 的四个代表实例在 P0 固定为 gemm、2mm、jacobi-2d、cholesky 各 MEDIUM，种子 11、23。
3. 容量统计按 2 MiB 单核 L2 与 60 MiB 本地共享 L3。W_program 是执行 kernel 的所有声明缓冲区含临时量，不含初始化临时矩阵、harness 缓存冲洗区、运行时和分配器。W_tile 是指定阶段的 16 边长内部示例及空间 halo，不代表跨所有阶段、时间步的峰值。表内 3 个复杂核的 tile 取决于具体骨架和有效域，各尺寸均标 FOOTPRINT_UNKNOWN。全部 12 个 LARGE 在本地 LLC 容量内；以后若必须覆盖确定超出 LLC 的实例，应由人工审阅工作负载或另行获得驻留证据。
