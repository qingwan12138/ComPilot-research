# R3.2 CPU-only 0-LLM 原生功能验收（括号修复后）

**裁决：PASS，6/6 固定提案满足功能验收。没有启动正式 R3.2A。**

执行提交 `d3aa777d11385459c04212b650c07d4e4d87fc7c`；真实工厂 `r3/runtime_v2.py::open_native_v2` / `r3.2-unroll-origin-v2`。
坐标源码 SHA-256 `91931a2502741b30c6227ccfd3359d1b00f567a19a6a3a22611d8c9b54aedbe3`。
有效配置 SHA-256 `4336650b29e8062aceb8a66b2467594101f891a0ba4fa66bae36c560cfc096fc`。
CPU `121.41.219.195`，Xeon 6982P-C，8 vCPU/4 核/SMT×2；boot_id 前后一致 `09d163d8-f34f-4d2d-b155-891117a3b71c`。
编排亲和性 `1,3,5,7`，测量按冻结 execution profile；库/Target/flock/磁盘及执行前后隔离检查 PASS。
无卡4090只作部署/传输跳板，未启动GPU/模型服务，HTTP/LLM=0，重试=0。

## 六项完整结果

表中 level 是冻结原生层级：Seidel L1 即 i，GEMM L2 即 k。所有提案独立从各自原始 ROOT 执行。

| 编号 | 固定动作（level,factor） | 认证 | 数值验对 | 候选 B/V/E | 特殊证明 |
|---:|---|---|---|---|---|
| 1 | seidel-2d Unroll(1,2) | CERTIFIED | VALID | 1/1/1 | lower=1，真实坐标等价证明 PASS |
| 2 | seidel-2d Unroll(1,199) | CERTIFIED | VALID | 1/1/1 | lower=1，真实坐标等价证明 PASS |
| 3 | seidel-2d Unroll(1,16) | CERTIFIED | VALID | 1/1/1 | full/tail 覆盖/互斥及坐标证明 PASS |
| 4 | seidel-2d Unroll(1,64) | CERTIFIED | VALID | 1/1/1 | full/tail 覆盖/互斥及坐标证明 PASS |
| 5 | gemm Unroll(2,2) | CERTIFIED | VALID | 1/1/1 | 零下界旧新映射逐字一致 |
| 6 | seidel-2d Parallelize(0) | CERTIFICATION_REJECTED | 不执行 | 0/0/0 | 原生 legality=false，ROOT 不变 |

实际顺序 `1/2/3/4/6/5`，固定认证6次、候选编译5次/验对5次/配对计时5次、固定ROOT初始化2次。
新鲜噪声的两个辅助ROOT单列，不混入固定提案或固定ROOT上限。无扩样、无选择性补跑、无代码修改。

首项修复现已通过真实 libisl 全域坐标证明：`floor((x1-(1))/2)` 与 `((x1-(1)) mod 2)`，
证据在 `seidel-2d/case-1/certification.json → transition.steps[0].compiler_receipt.steps[0].coordinate_proofs`。
四项 Seidel 的可信前序原点均为1；GEMM 为0。f16/f64 原始 partition_proofs 同时证明分区覆盖与互斥，未跳过等价检查。
两个固定 factory.json 的 ROOT 证书 canonical SHA-256 均已本地独立复算一致。

## ELF 与原始回执

| case | 实际 ELF SHA-256（本地独立复算） | bytes | 配对测量状态 |
|---:|---|---:|---|
| 1 | `3becbeb24c6c65b3a81f4be2cdb6f74c563a5586928b93391f145232d51094ab` | 112648 | UNCONFIRMED |
| 2 | `359745517a2795fe6654724a3f662fae5e1c33bea316c6050d845c58ce3dfb2d` | 137224 | UNCONFIRMED |
| 3 | `f55b9022f1ccc6b53215e3855a3bf1df5848e31d91404b29253197a9466cb9a7` | 116744 | UNCONFIRMED |
| 4 | `84d20abf1326e612ff82bf7896857cb7aacead4c75ea6cdbb52bc912b4a022e4` | 120840 | UNCONFIRMED |
| 5 | `471aa7e356dd889f8582bac0eae269faa844e9c5af19a504683e6cc64756732f` | 116728 | CONFIRMED |

**四项 Seidel 均为 UNCONFIRMED，原样保留。** 本任务准入要求为 CERTIFIED+VALID，不要求提速；
不将这些计时解读为性能收益、不做排名。GEMM 的 CONFIRMED 亦不代表提速。本轮不额外执行性能 Finalizer，未产生正式 Pilot 结论。

以下路径均相对证据根目录；完整认证/ROOT/factory、原始 validation、measurement、times.jsonl 与指纹均封存：

- case 1: ELF `seidel-2d/native/run/native-artifacts/3becbeb24c6c65b3a81f4be2cdb6f74c563a5586928b93391f145232d51094ab`；验证 `seidel-2d/native/run/verify-6des5237/validation.json`；计时 `seidel-2d/native/run/paired-76xr02n8/times.jsonl`。
- case 2: ELF `seidel-2d/native/run/native-artifacts/359745517a2795fe6654724a3f662fae5e1c33bea316c6050d845c58ce3dfb2d`；验证 `seidel-2d/native/run/verify-obmc7ori/validation.json`；计时 `seidel-2d/native/run/paired-upct8dmq/times.jsonl`。
- case 3: ELF `seidel-2d/native/run/native-artifacts/f55b9022f1ccc6b53215e3855a3bf1df5848e31d91404b29253197a9466cb9a7`；验证 `seidel-2d/native/run/verify-3g96b83v/validation.json`；计时 `seidel-2d/native/run/paired-uopuwzsq/times.jsonl`。
- case 4: ELF `seidel-2d/native/run/native-artifacts/84d20abf1326e612ff82bf7896857cb7aacead4c75ea6cdbb52bc912b4a022e4`；验证 `seidel-2d/native/run/verify-fmx6q02c/validation.json`；计时 `seidel-2d/native/run/paired-b2fbni_v/times.jsonl`。
- case 5: ELF `gemm/native/run/native-artifacts/471aa7e356dd889f8582bac0eae269faa844e9c5af19a504683e6cc64756732f`；验证 `gemm/native/run/verify-s563rjeu/validation.json`；计时 `gemm/native/run/paired-novmmldt/times.jsonl`。

## 新鲜噪声门控

每组50实测点、25预热，冻结 IQR <1.5%、最大 block median 偏差 <2%，未复用前次记录。

| 门控 | IQR/median | 最大 block median 偏差 | 结果 |
|---|---:|---:|---|
| gemm/1T | 1.2626% | 0.6211% | PASS |
| gemm/4T | 1.4044% | 0.8171% | PASS |
| 3mm/1T | 0.2485% | 0.6225% | PASS |
| 3mm/4T | 1.0078% | 0.6575% | PASS |

## 物理成本分列

| 范围 | G3 binder | 原生认证/witness | prefix steps | 认证秒 | B/V/E / timer |
|---|---:|---:|---:|---:|---|
| 6固定候选增量 | 6 | 45 | 6 | 2.684341 | 5/5/5；40 timer calls |
| 固定 Seidel ROOT | 0 | 3 | 0 | 2.432680 | 原始初始化回执1/1/1 |
| 固定 GEMM ROOT | 0 | 4 | 0 | 2.183991 | 原始初始化回执1/1/1 |
| GEMM 噪声累计（含辅助ROOT） | 1 | 12 | 1 | 2.339086 | observer B1/V2，150 timer calls |
| 3mm 噪声累计（含辅助ROOT） | 3 | 80 | 6 | 4.115930 | observer B1/V2，150 timer calls |

两个辅助ROOT的原始初始化回执另各1/1/1，VALID；初始化发生在 NativeMeter 安装前，不能称作 observer 数据。
Target 探针物理编译另存 environment-target/target-3mm。固定候选拒绝也计认证；native_legality_calls 含 witness 物理调用，不等于纯 legality 判定次数。
验收进程墙钟 **70.989秒**，不含环境传输恢复。无性能搜索、无模型消耗。

## 封存与停止

完整包 `r3-1c-r32-native-acceptance-d3aa777.tar.gz`，SHA-256 `3fd5077761e2cb340843d84621dbb97e563a4d42eea1593a8043fad3089aa664`，1753235 bytes。
本地封存路径 `C:/Users/2025111355/Downloads/r32-native-d3aa777-20261205/r32-native-d3aa777-20261205.tar.gz`。
包级校验与 **206/206** inventory文件SHA-256/大小均PASS；附加部署日志由整包哈希保护。
原始 `native-acceptance.json` 保留 status/config_sha256/certification_version/boot_id，结构符合 `run_r3_2a.py --native-acceptance`；
本次仅提交功能验收，不代替最终人工放行。原 `efc1b32` FAIL 包未改动、未覆盖。
前后源码工作区干净，冻结R2与隔离检查PASS。研究分支保持d3aa777，报告与完整包推送独立报告分支。

证据回传完成后已通知用户可关闭CPU；本轮已停止，等待最终简短Review，绝不自动启动R3.2A。
