# R3.0C PolyBench C 参考源码补齐

2026-12-04：按用户授权补齐独立源码资源包，未覆盖冻结 dependencies、原始归档或运行时。

- 来源：[MatthiasJReisinger/PolyBenchC-4.2.1 固定提交](https://github.com/MatthiasJReisinger/PolyBenchC-4.2.1/tree/3e872547cef7e5c9909422ef1e6af03cf4e56072)。
- 包：`r3-0c-polybench-c-reference.tar.gz`。
- SHA-256：`978f67b52f1e4954f78285ee0bf494c0c1f9865d4475459cb6199ef78649e8a9`。
- 文件清单与逐文件指纹：`r3-0c-reference-supplement.json`。
- 42 个文件：12 个算子的原始 `.c` 和 `.h`，以及上游公共 utilities、LICENSE.txt、AUTHORS、README、CHANGELOG、THANKS。上游文件字节未改写。

| 分组 | 算子 | C 源码对冻结规格 | MEDIUM/LARGE 宏 |
|---|---|---|---|
| 开发 | GEMM、3mm、ATAX、Covariance、Jacobi-2D、FDTD-2D、Seidel-2D、Cholesky | 8/8 一致 | 全部存在 |
| 留出 | 2mm、MVT、Durbin、LUDCMP | 4/4 一致 | 全部存在 |

12 个 `.c` 的 SHA-256 与冻结 `P0.5/verify/specs.json` 的 reference_sha256
逐项完全一致。MEDIUM/LARGE 共用源码，由原头文件的规模宏选择尺寸。
公共工具的上游 benchmark_list/spec 仍保留完整套件元数据；这不增加实验算子，
包内仅包含指定 12 个算子的源码/头文件。

本补充包使原始 C 源码从“未找到”变为“已核验且可部署”。当前规范 dependencies
路径仍未展开，因此初始资源清单中的本地 MISSING 保留；JSON 新增 supplemental_package
字段记录可用包及成员。环境包中的 Tiramisu 生成器、初始化文件和原生二进制仍按原方案使用。

后续部署时先将本包解压到新的暂存目录，按 manifest 逐文件核验，再由部署流程放置
到尚不存在的依赖路径；不要直接覆盖任何已封存快照。包不包含新的原生性能或合法性结论。
本轮无云机连接、LLM 请求、原生编译或测速，R3.0B / R3.0C 入口和核心算法均未修改。
