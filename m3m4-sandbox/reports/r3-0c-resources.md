# R3.0C 资源清单（仅离线）

**补充更新（2026-12-04）：** 原始 PolyBench C 源码已保存为独立的
`r3-0c-polybench-c-reference.tar.gz`，12/12 个算子源码匹配冻结 SHA-256。
下表 MISSING 指规范工作目录尚未展开；可用包信息已加入同名 JSON 的
`reference_supplement` / `supplemental_package` 字段，详见 `r3-0c-reference-supplement.md`。

原生结果均为 UNKNOWN；本清单不代表原生兼容性已通过。
开发集与留出集使用同一普查规则，未按性能筛除任何算子。

| 算子 | 分组 | 规模 | 元数据 | 本地源码/输入就绪 | 缺件数 | 环境包生成器 |
|---|---|---|---|---|---:|---|
| gemm | development | MEDIUM | PRESENT | False | 6 | VERIFIED |
| gemm | development | LARGE | PRESENT | False | 6 | VERIFIED |
| 3mm | development | MEDIUM | PRESENT | False | 6 | VERIFIED |
| 3mm | development | LARGE | PRESENT | False | 6 | VERIFIED |
| atax | development | MEDIUM | PRESENT | False | 6 | VERIFIED |
| atax | development | LARGE | PRESENT | False | 6 | VERIFIED |
| covariance | development | MEDIUM | PRESENT | False | 6 | VERIFIED |
| covariance | development | LARGE | PRESENT | False | 6 | VERIFIED |
| jacobi-2d | development | MEDIUM | PRESENT | False | 6 | VERIFIED |
| jacobi-2d | development | LARGE | PRESENT | False | 6 | VERIFIED |
| fdtd-2d | development | MEDIUM | PRESENT | False | 6 | VERIFIED |
| fdtd-2d | development | LARGE | PRESENT | False | 6 | VERIFIED |
| seidel-2d | development | MEDIUM | PRESENT | False | 6 | VERIFIED |
| seidel-2d | development | LARGE | PRESENT | False | 6 | VERIFIED |
| cholesky | development | MEDIUM | PRESENT | False | 6 | VERIFIED |
| cholesky | development | LARGE | PRESENT | False | 6 | VERIFIED |
| 2mm | holdout | MEDIUM | PRESENT | False | 6 | VERIFIED |
| 2mm | holdout | LARGE | PRESENT | False | 6 | VERIFIED |
| mvt | holdout | MEDIUM | PRESENT | False | 6 | VERIFIED |
| mvt | holdout | LARGE | PRESENT | False | 6 | VERIFIED |
| durbin | holdout | MEDIUM | PRESENT | False | 6 | VERIFIED |
| durbin | holdout | LARGE | PRESENT | False | 6 | VERIFIED |
| ludcmp | holdout | MEDIUM | PRESENT | False | 6 | VERIFIED |
| ludcmp | holdout | LARGE | PRESENT | False | 6 | VERIFIED |

## 逐项缺件（完整相对路径和 SHA-256 见 JSON）

- gemm/MEDIUM: 缺失 generator, initializer, reference, function_gemm_MEDIUM_init.so, function_gemm_MEDIUM_ref.so, time_kernel；哈希异常 无。
- gemm/LARGE: 缺失 generator, initializer, reference, function_gemm_LARGE_init.so, function_gemm_LARGE_ref.so, time_kernel；哈希异常 无。
- 3mm/MEDIUM: 缺失 generator, initializer, reference, function_3mm_MEDIUM_init.so, function_3mm_MEDIUM_ref.so, time_kernel；哈希异常 无。
- 3mm/LARGE: 缺失 generator, initializer, reference, function_3mm_LARGE_init.so, function_3mm_LARGE_ref.so, time_kernel；哈希异常 无。
- atax/MEDIUM: 缺失 generator, initializer, reference, function_atax_MEDIUM_init.so, function_atax_MEDIUM_ref.so, time_kernel；哈希异常 无。
- atax/LARGE: 缺失 generator, initializer, reference, function_atax_LARGE_init.so, function_atax_LARGE_ref.so, time_kernel；哈希异常 无。
- covariance/MEDIUM: 缺失 generator, initializer, reference, function_covariance_MEDIUM_init.so, function_covariance_MEDIUM_ref.so, time_kernel；哈希异常 无。
- covariance/LARGE: 缺失 generator, initializer, reference, function_covariance_LARGE_init.so, function_covariance_LARGE_ref.so, time_kernel；哈希异常 无。
- jacobi-2d/MEDIUM: 缺失 generator, initializer, reference, function_jacobi2d_MEDIUM_init.so, function_jacobi2d_MEDIUM_ref.so, time_kernel；哈希异常 无。
- jacobi-2d/LARGE: 缺失 generator, initializer, reference, function_jacobi2d_LARGE_init.so, function_jacobi2d_LARGE_ref.so, time_kernel；哈希异常 无。
- fdtd-2d/MEDIUM: 缺失 generator, initializer, reference, function_fdtd_2d_MEDIUM_init.so, function_fdtd_2d_MEDIUM_ref.so, time_kernel；哈希异常 无。
- fdtd-2d/LARGE: 缺失 generator, initializer, reference, function_fdtd_2d_LARGE_init.so, function_fdtd_2d_LARGE_ref.so, time_kernel；哈希异常 无。
- seidel-2d/MEDIUM: 缺失 generator, initializer, reference, function_seidel2d_MEDIUM_init.so, function_seidel2d_MEDIUM_ref.so, time_kernel；哈希异常 无。
- seidel-2d/LARGE: 缺失 generator, initializer, reference, function_seidel2d_LARGE_init.so, function_seidel2d_LARGE_ref.so, time_kernel；哈希异常 无。
- cholesky/MEDIUM: 缺失 generator, initializer, reference, function_cholesky_MEDIUM_init.so, function_cholesky_MEDIUM_ref.so, time_kernel；哈希异常 无。
- cholesky/LARGE: 缺失 generator, initializer, reference, function_cholesky_LARGE_init.so, function_cholesky_LARGE_ref.so, time_kernel；哈希异常 无。
- 2mm/MEDIUM: 缺失 generator, initializer, reference, function_2mm_MEDIUM_init.so, function_2mm_MEDIUM_ref.so, time_kernel；哈希异常 无。
- 2mm/LARGE: 缺失 generator, initializer, reference, function_2mm_LARGE_init.so, function_2mm_LARGE_ref.so, time_kernel；哈希异常 无。
- mvt/MEDIUM: 缺失 generator, initializer, reference, function_mvt_MEDIUM_init.so, function_mvt_MEDIUM_ref.so, time_kernel；哈希异常 无。
- mvt/LARGE: 缺失 generator, initializer, reference, function_mvt_LARGE_init.so, function_mvt_LARGE_ref.so, time_kernel；哈希异常 无。
- durbin/MEDIUM: 缺失 generator, initializer, reference, function_durbin_MEDIUM_init.so, function_durbin_MEDIUM_ref.so, time_kernel；哈希异常 无。
- durbin/LARGE: 缺失 generator, initializer, reference, function_durbin_LARGE_init.so, function_durbin_LARGE_ref.so, time_kernel；哈希异常 无。
- ludcmp/MEDIUM: 缺失 generator, initializer, reference, function_ludcmp_MEDIUM_init.so, function_ludcmp_MEDIUM_ref.so, time_kernel；哈希异常 无。
- ludcmp/LARGE: 缺失 generator, initializer, reference, function_ludcmp_LARGE_init.so, function_ludcmp_LARGE_ref.so, time_kernel；哈希异常 无。

## 口径与用法

历史 annotations/作用域文本仅供资源与语义可提取性登记，不能替代本轮 ROOT 认证。
输入由冻结 initializer + inputs.py/oracle.py/specs 确定；缺少已编译 init/ref.so 属于原生部署缺件。
LARGE Cholesky/LUDCMP 的外部缓存单列，当前不宣称已就绪；可选 LARGE ROOT 模式不验对或计时。
每原语最多 8 个目标，按 receiver 轮转、轴深度顺序；未覆盖目标不记作非法。P v2 对所有可构造目标只生成不测量。
原生异常不会使算子从清单消失；逐项保留错误且最终返回非零。接口误拒只有完整冻结 binder CERTIFIED 才确认。

```text
python -B m3m4-sandbox/scripts/run_r3_0c_census.py
python -B m3m4-sandbox/scripts/run_r3_0c_census.py --bundle <环境包.tar.gz> --report-out <新目录>
# 未来 CPU 上，先运行 R3.0B，再在同一开机环境单独运行：
taskset -c 1,3,5,7 python -B m3m4-sandbox/scripts/run_r3_0c_census.py --execute --snapshot <冻结快照> --pilot <冻结pilot> --out <全新外部目录>
# 可加 --large-root，仅增加 LARGE ROOT 认证/静态树，不做 LARGE 测速。
```
