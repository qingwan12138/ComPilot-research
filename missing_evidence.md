# 正确性、失败与证据边界

## 候选判定

{'ran': 41, 'invalid': 176, 'no_proposal': 114, 'crash': 4, 'duplicate': 16, 'stop': 3, 'illegal': 19}

每个获准测速的已提交候选均保留原生对象哈希与 2 次同输入调用；验证器检查所有声明输入/输出和有限值。分解与 stencil 有额外检查。重复运行一致性属于有限样本检查。解析/结构拒绝项含无法构造下一棵树的前缀，不能从这个类别单独推算数学依赖非法率。候选全集和失败分母见每个 p*/candidate.json。

|run|合法且验对测速|解析/构造拒绝|原生拒绝|崩溃|数值失败/未知|无提案|重复|STOP|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|P0-2mm-MEDIUM-s11|9|19|0|2|0|11|1|0|
|P0-2mm-MEDIUM-s23|10|20|0|0|0|12|2|1|
|P0-cholesky-MEDIUM-s11|1|26|3|0|0|13|4|2|
|P0-cholesky-MEDIUM-s23|0|28|2|0|0|13|1|0|
|P0-gemm-MEDIUM-s11|3|26|1|0|0|12|0|0|
|P0-gemm-MEDIUM-s23|13|17|0|0|0|13|3|0|
|P0-jacobi2d-MEDIUM-s11|1|24|4|1|0|20|2|0|
|P0-jacobi2d-MEDIUM-s23|4|16|9|1|0|20|3|0|

## 崩溃与服务错误

- runs/P0-2mm-MEDIUM-s11/p019/candidate.json，crash，ps=['D_beta', 'D_prod'])|U(L2,4,comps=['tmp_init', 'tmp_prod'])"' returned non-zero exit status 134.
- runs/P0-2mm-MEDIUM-s11/p020/candidate.json，crash，,comps=['D_beta', 'D_prod'])|U(L2,4,comps=['D_beta', 'D_prod'])"' returned non-zero exit status 134.
- runs/P0-jacobi2d-MEDIUM-s11/p044/candidate.json，crash，Native build/execute failed before independent verification.
- runs/P0-jacobi2d-MEDIUM-s23/p017/candidate.json，crash，['A_comp'])|U(L2,16,comps=['B_comp'])|U(L2,16,comps=['A_comp'])"' returned non-zero exit status 134.

HTTP 非成功记录 0；明细 []。较常见的原始拒绝原因如下。

- 25 次 · Cannot update the loop tree for an illegal schedule prefix.
- 19 次 · Tiramisu rejected the dependencies or parallelization.
- 8 次 · Loop level L2 does not exist for comp00 in "comp00.Fuse(comp01,L2)": valid levels are L0 to L1 (or L-1 for the innermost).
- 7 次 · Parallelization in "comp02.Parallelize(L2)" targets L2, but only outer loops (L0 or L1) should be parallelized (deeper loops add too much threading ov
- 7 次 · Interchange requires perfectly nested loops (command "comp00.Interchange(L0,L1)").
- 5 次 · Loop level L2 does not exist for comp00 in "comp00.Tile2D(L1,L2,32,32)": valid levels are L0 to L1 (or L-1 for the innermost).
- 4 次 · Loop level L2 does not exist for comp00 in "comp00.Tile2D(L1,L2,30,35)": valid levels are L0 to L1 (or L-1 for the innermost).
- 4 次 · Loop level L1 does not exist for comp00 in "comp00.Fuse(comp01,L1)": valid levels are L0 to L0 (or L-1 for the innermost).

## 适用范围

24 行工作集是 kernel 声明缓冲区逻辑字节数；复杂依赖的 6 行 tile 缺少指定骨架，保留 UNKNOWN。24 个未调度实例均实际执行；独立数值验对覆盖四个闭环 MEDIUM 实例。其余 20 个实例只有执行证据，进入正式性能反馈前仍需逐实例独立验对。六个留出题只核查了 generator 与参考源码存在性。

计数器无权限，无法估算采集开销、multiplex 比例和实测 cache 驻留。当前 LARGE 集没有按容量保证溢出 LLC 的实例。8 个闭环仅为工程与吞吐样本；其正确率不外推至全矩阵。多项模式的验证 seed 固定可重放，模型 epoch 与 GPU 采样轨迹不保证位级确定性。

逐题原始错误包括旧 Tiramisu 与 TiraLibCpp 的编译接口不兼容、尚未安装时八次 setup 失败、最初未启用 auto-scheduler 而缺少库构建 target、perf 事件访问被拒。获取依赖时曾遇到 GitHub 直接连接超时和 Halide API 下载 403；随后使用固定源码存档、上游发布包或镜像，并核验实际构建及权重身份。

终验时发现 root 身份导入原版 Python 源码生成了两个未跟踪 .pyc。已将缓存移至数据盘，并设置 PYTHONDONTWRITEBYTECODE=1。逐一复核 13 个跟踪文件的 Git blob，全部匹配；reference 中无未跟踪文件，所有文件和目录均无写权限位。
