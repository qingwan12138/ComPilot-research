# R3.0B / R3.0C 唯一重试原生报告

执行提交 `77528c855705ce0a0318643d676c831c66b63ea3`；CPU `121.41.219.195`；仅一次授权重试；HTTP/LLM=0，未启动 GPU。原失败目录、源码和门限未修改。

## 原 2.20% 失败诊断

| 测试 | 50 点中位数 ms | IQR/median | 5 个块中位数 ms |
|---|---:|---:|---|
| GEMM noise-1T.json | 2.277374 | 0.762% | 2.277970, 2.272964, 2.276540, 2.280951, 2.275467 |
| GEMM noise-4T.json | 1.540900 | 2.205% | 1.518487, 1.552105, 1.542926, 1.552939, 1.539111 |

超标的是 GEMM 4T。4T 无 Tukey 1.5×IQR 离群点；首块中位数 1.51849 ms，后四块约 1.53911–1.55294 ms，表现为块间水平变化和分布变宽，不是单个尖峰，也不是严格单调漂移。1T 有少量高值，但 IQR 合格。

当前只读采样：15 个 1 秒 /proc/stat 样本 steal 全为 0，聚合忙碌率最高 0.125%；vmstat 后续样本 idle 100%、steal 0；load 0/0/0。未见活动 apt 升级；云助手、tuned、unattended-upgrade-shutdown 等驻留进程存在但快照 CPU 近 0。虚拟机未暴露 cpufreq governor，cpuinfo 快照为 2.8/3.6 GHz；不能据此证明历史频率恒定或排除历史宿主机干扰。当前平稳支持一次重试，不构成历史根因已确定。

## 新鲜噪声与同开机核对

| 门控 | IQR | 最大块中位数偏差 | 状态 |
|---|---:|---:|---|
| gemm/1T | 0.669% | 0.273% | PASS |
| gemm/4T | 0.925% | 0.401% | PASS |
| 3mm/1T | 0.487% | 0.211% | PASS |
| 3mm/4T | 0.944% | 0.714% | PASS |

boot_id：`adfdaf3d-05bb-4797-80b2-9168afeda1e4`。B/C/执行后完全一致；CPU 均 Xeon 6982P-C，8 vCPU / 4 核 / SMT×2。B/C 编排 affinity 均 `[1,3,5,7]`，冻结计时 profile 为主核 4、`[4,2,6,0]`。B 全部库指纹执行后不变；C 每个已产生回执的链接库 SHA 均匹配 B 预检记录。Durbin 未形成完整库回执，不能声称其独立 ROOT 认证通过。

## R3.0B：5 组同父对照

5/5 PASS；40 计划槽、32 组内唯一候选（8 个共享槽），24 个唯一候选执行 B/V/E，8 个认证拒绝。候选物理 B/V/E：v1 独有 7/7/7、v2 独有 10/10/10、共享 7/7/7；另有父状态、历史 incumbent、噪声和 Finalizer 成本，完整物理账本位于原包，不能把 24 当作全实验总编译数。21 个独立 Finalizer 均 PASS。不同参数候选之间未观察到同 ELF SHA 的重复组。

| Cohort | 父状态终验 | 原参数终验 | P v1 非原参数最高已终验 | P v2 非原参数最高已终验 |
|---|---:|---:|---:|---:|
| 01-gemm-MEDIUM-s17-C/c10 | 1.4901x | 1.5174x | 1.4935x | 1.4919x |
| 08-gemm-MEDIUM-s89-C/c1 | 1.0000x | 1.6935x | UNKNOWN / 未选终验 | 1.6943x |
| 08-gemm-MEDIUM-s89-C/c7 | 1.7000x | 0.4999x | UNKNOWN / 未选终验 | UNKNOWN / 未选终验 |
| 08-gemm-MEDIUM-s89-C/c13 | 1.6929x | 0.8980x | 1.4674x | 1.4674x |
| 24-3mm-MEDIUM-s17-C/c6 | 1.2651x | 1.2712x | 1.2828x | UNKNOWN / 未选终验 |

| 组数口径（严格数值 >） | P v1 | P v2 |
|---|---:|---:|
| 搜索超过原参数 | 3/5 | 3/5 |
| 搜索超过父状态 | 2/5 | 2/5 |
| 终验超过原参数 | 2/5 | 2/5 |
| 终验超过父状态 | 2/5 | 2/5 |
| 终验 >1.02×同机历史 incumbent 且 ELF 不同 | 0/5 | 1/5 |

严格数值比较不是统计显著性声明。P v2 的 incumbent 正例来自 c1：其历史 incumbent 是 ROOT，同机终验 1.000x，(120,110) 为 1.69434x；它不是超过原参数 (10,10) 的可靠性能证据，后者 1.69354x，差仅约 0.047%。

- Unroll(110)：CERTIFIED / VALID / 搜索 1.4714x；ELF 116,792 B，相比原 Unroll(2) 的 112,696 B 增加 4,096 B（3.63%）；未选独立终验，未观察到优势。
- Unroll(90)：CERTIFIED / VALID / 搜索 1.1571x；ELF 129,080 B，相比原 Unroll(4) 的 116,792 B 增加 12,288 B（10.52%）；未选独立终验，性能低于原参数。
- Tile2D 内点：(120,110) 搜索/终验 1.7068x/1.6943x；(120,2) 搜索 0.9507x、未选终验；(2,110) 搜索/终验 1.2426x/1.2473x。未观察到相对 (10,10) 超过噪声阈值的优势。
- Tile3D c7：两臂均 3/3 非原参数原生 legality 拒绝，没有改善；共享原参数可执行但终验约 0.4999x。
- P v1 的全 extent Unroll(220/22/180) 原生 legality 回执为 true，但状态绑定/坐标见证认证失败；不可混写成依赖合法性失败。P v2 对应内部因子消除了这些认证拒绝，但不保证更快。

## R3.0C：12 算子兼容性

24 个 MEDIUM/LARGE 条目全部尝试：22 COMPLETE，Durbin 两条 INCOMPLETE_OR_FAILED，总状态 COMPLETE_WITH_ERRORS。LARGE 只做 ROOT 构建/静态树检查，不是 LARGE 性能实验。MEDIUM 11/12 ROOT B/V/E 通过。未按性能筛选算子。

| 算子 | 分组 | ROOT B/V/E | 原生认证通过 | 原生非法 | 绑定/作用域拒绝 | 运行编译异常 | P 真回退/接口拒绝/无扩参/生成 |
|---|---|---|---:|---:|---:|---:|---|
| gemm | development | PASS | 15 | 6 | 9 | 0 | 0/3/0/6 |
| 3mm | development | PASS | 44 | 9 | 6 | 0 | 6/0/0/21 |
| atax | development | PASS | 9 | 17 | 6 | 0 | 0/2/0/6 |
| covariance | development | PASS | 23 | 15 | 11 | 0 | 5/4/0/7 |
| jacobi-2d | development | PASS | 12 | 10 | 18 | 0 | 0/4/0/8 |
| fdtd-2d | development | PASS | 18 | 19 | 20 | 0 | 0/7/0/14 |
| seidel-2d | development | PASS | 3 | 10 | 4 | 0 | 0/0/0/6 |
| cholesky | development | PASS | 2 | 28 | 16 | 0 | 5/4/0/4 |
| 2mm | holdout | PASS | 40 | 8 | 6 | 0 | 4/0/0/14 |
| mvt | holdout | PASS | 18 | 4 | 0 | 0 | 0/0/0/6 |
| durbin | holdout | UNKNOWN / ROOT认证失败 | 0 | 0 | 0 | 0 | UNKNOWN |
| ludcmp | holdout | PASS | 0 | 28 | 30 | 0 | 10/12/0/4 |

P 四分类通过保存 ROOT 上的冻结 G1.1/G2 只读复算得到，没有新增原生调用。边界回退包括 unknown/mixed static bounds 与 missing affected level；详细原因保留在 JSON。G2 通过且能生成参数不等于原生合法。Durbin 未进入参数探测，不能计为兼容或安全回退。

### 重点接口诊断与边界限制

- Cholesky：ROOT 通过；46 次探测仅 2 次认证、28 次原生非法、16 次绑定拒绝。原生树含 `c3 < c1`、`c5 < c3` 非矩形边界；14 个前置接口拒绝案例均未同时得到原生 CERTIFIED，因此尚不能确证误拒。
- FDTD-2D：ROOT 通过；18 认证、19 非法、20 绑定拒绝。18 个前置接口拒绝案例主要涉及不同计算节点不共享所选迭代器；无前拒后原生 CERTIFIED 的确证误拒。
- Seidel-2D：ROOT 通过；3 认证、10 非法、4 绑定拒绝；前置拒绝 Parallelize(L2)（接口仅支持 L0/L1），原生未认证成功，不能认定误拒。
- Durbin：两种规模均在 ROOT 别名/分区解析处失败，原始 BindingError、traceback 和全部资源记录保留；未修补未补跑。
- LUDCMP：ROOT 通过，但本次 ROOT 有界探测 0 认证、28 非法、30 绑定拒绝。不能将 ROOT 可运行等同于动作空间可用。
- 其他算子即使静态边界为数值，冻结报告仍可能标为 UNKNOWN_NUMERIC_EXTREMA_DO_NOT_PROVE_RECTANGULAR；不擅自将其提升为矩形证明。依赖登记为 ACCESS_METADATA_ONLY，不等于完整依赖关系证明。

### ROOT 单步 8 原语分布

每格依次为：认证通过 / 原生非法 / 绑定拒绝 / 运行编译异常。未探测记 UNKNOWN。

| 算子 | Parallelize | Tile2D | Tile3D | Unroll | Interchange | Reverse | Skew | Fuse |
|---|---|---|---|---|---|---|---|---|
| gemm | 3/1/1/0 | 1/0/2/0 | 0/0/1/0 | 3/2/0/0 | 1/0/3/0 | 4/1/0/0 | 1/0/2/0 | 2/2/0/0 |
| 3mm | 8/0/0/0 | 8/0/0/0 | 3/0/0/0 | 8/0/0/0 | 6/0/2/0 | 8/0/0/0 | 0/6/2/0 | 3/3/2/0 |
| atax | 2/4/0/0 | 0/0/2/0 | UNKNOWN | 3/3/0/0 | 0/0/2/0 | 2/4/0/0 | 0/0/2/0 | 2/6/0/0 |
| covariance | 7/1/0/0 | 3/2/0/0 | 0/1/0/0 | 3/5/0/0 | 3/0/3/0 | 7/1/0/0 | 0/3/2/0 | 0/2/6/0 |
| jacobi-2d | 2/2/2/0 | 2/0/2/0 | 0/0/2/0 | 0/2/4/0 | 2/0/4/0 | 4/2/0/0 | 0/2/2/0 | 2/2/2/0 |
| fdtd-2d | 4/4/0/0 | 3/0/4/0 | 0/0/3/0 | 2/4/2/0 | 1/0/7/0 | 4/4/0/0 | 0/3/4/0 | 4/4/0/0 |
| seidel-2d | 0/2/1/0 | 0/2/0/0 | 0/1/0/0 | 1/0/2/0 | 0/2/1/0 | 0/3/0/0 | 2/0/0/0 | UNKNOWN |
| cholesky | 0/7/1/0 | 0/1/3/0 | 0/0/1/0 | 0/6/2/0 | 0/0/5/0 | 0/8/0/0 | 0/0/4/0 | 2/6/0/0 |
| 2mm | 8/0/0/0 | 6/0/0/0 | 2/0/0/0 | 8/0/0/0 | 4/0/4/0 | 8/0/0/0 | 0/4/2/0 | 4/4/0/0 |
| mvt | 2/2/0/0 | 2/0/0/0 | UNKNOWN | 4/0/0/0 | 2/0/0/0 | 2/2/0/0 | 2/0/0/0 | 4/0/0/0 |
| durbin | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN |
| ludcmp | 0/8/0/0 | 0/4/4/0 | 0/0/2/0 | 0/8/0/0 | 0/0/8/0 | 0/8/0/0 | 0/0/8/0 | 0/0/8/0 |

## 封存与交付

- 原失败包：`r3-failed-77528c8-20261204.tar.gz`，83 文件核验；SHA-256 `adec732b500398591a3783b942f41d4391f43d164a0f32c74da19c3b381bfe00`。
- 唯一重试完整包：`r3-retry1-complete-77528c8.tar.gz`，2,615 个实验文件核验；SHA-256 `a347cd08063575cc4ef1d665617ab693b68ff591c3608856626e55977a761aaf`。包还包含独立系统诊断和执行后指纹记录。
- 原 R2.2 包 SHA-256 保持 `b160edae71c77948aa0985cb95fa07d025eca31d02781f776016ec7edbaef18f`。执行后隔离和原 R2 冻结检查 PASS，实验代码工作区保持干净 77528c8。
- 完整逐候选/ELF/终验索引见下文原生入口生成报告；各项回执路径相对包内 r3-0b。C 逐项原始回执位于 r3-0c/<kernel>-<size>/；四分类明细与全部 8 原语计数见同名 JSON。
- CPU 保持空闲，等待用户确认释放；未触发第三次尝试或其他研究阶段。

## 附：原生 R3.0B 逐候选及独立 Finalizer 原始汇总

# R3.0B native replay

Status: PASS
Fresh same-boot measurements only. Strict greater-than comparisons are point estimates, not significance claims.

| Cohort | Arm / slot | Delta | Status | ELF / bytes | Search speedup | Final speedup |
|---|---|---|---|---|---:|---:|
| 01-gemm-MEDIUM-s17-C/c10 | v1/0 | comp00.Unroll(@S4.comp00.j,2) | CONFIRMED | 565e7c217762981ecfc7bd826accf572d22af7e27424e197d9fd1385d433bdf5 / 112696 | 1.4756935503898259 | 1.5174280900196533 |
| 01-gemm-MEDIUM-s17-C/c10 | v1/1 | comp00.Unroll(@S4.comp00.j,220) | CERTIFICATION_REJECTED | UNKNOWN / UNKNOWN | UNKNOWN | NOT_CONFIRMED |
| 01-gemm-MEDIUM-s17-C/c10 | v1/2 | comp00.Unroll(@S4.comp00.j,44) | CONFIRMED | c8e398f71955853cd98a70163019e2c8a315e1fa5f6ed0f44e9194fd7562d5ce / 116792 | 1.499762717765192 | 1.4935308587072837 |
| 01-gemm-MEDIUM-s17-C/c10 | v1/3 | comp00.Unroll(@S4.comp00.j,10) | CONFIRMED | 644a3753f2f6e18f0280b3b4a9b0787502b4b28b66c5dbbf3aeafd13b9745f4b / 116792 | 1.4732600885023648 | NOT_CONFIRMED |
| 01-gemm-MEDIUM-s17-C/c10 | v2/0 | comp00.Unroll(@S4.comp00.j,2) | CONFIRMED | 565e7c217762981ecfc7bd826accf572d22af7e27424e197d9fd1385d433bdf5 / 112696 | 1.4756935503898259 | 1.5174280900196533 |
| 01-gemm-MEDIUM-s17-C/c10 | v2/1 | comp00.Unroll(@S4.comp00.j,110) | CONFIRMED | 6c15267adf8f1c8cb10f912b110f084bc1f05f01370ae9e4f491eab8f9852ab7 / 116792 | 1.471398250816586 | NOT_CONFIRMED |
| 01-gemm-MEDIUM-s17-C/c10 | v2/2 | comp00.Unroll(@S4.comp00.j,20) | CONFIRMED | 15b337b55de64fae5a2a33e2170d410066151528d7c6c154992301f2aaa0ec3f / 116792 | 1.485393321744008 | 1.491948775711969 |
| 01-gemm-MEDIUM-s17-C/c10 | v2/3 | comp00.Unroll(@S4.comp00.j,5) | CONFIRMED | 00d2874d4a01620b9d8383ec503af45be76c9d4611cba2c2df81569f24627ef3 / 112696 | 1.4818156631257804 | 1.4776275417133649 |
| 08-gemm-MEDIUM-s89-C/c1 | v1/0 | comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,10,10) | CONFIRMED | 3b7bed9b94f918aaf67ec7de0abdc870457ed9ba3cb65d0cebfadf9ad3cb9905 / 116728 | 1.7058923708288685 | 1.6935370796940643 |
| 08-gemm-MEDIUM-s89-C/c1 | v1/1 | comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,240,220) | UNCONFIRMED | fb7cc6011f848cd894b6b67e1c209eb490a0cfc83919ab060f9c7ab9771cd5ed / 116728 | 1.0008456901510137 | NOT_CONFIRMED |
| 08-gemm-MEDIUM-s89-C/c1 | v1/2 | comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,240,2) | CONFIRMED | 239ee430eef502026643df3e6d44e3d2503efdd68f004215f0729c250d1b8255 / 116728 | 0.8373567238754924 | NOT_CONFIRMED |
| 08-gemm-MEDIUM-s89-C/c1 | v1/3 | comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,2,220) | CONFIRMED | 6b593fe1536d3774032552cd13e80fffb82103f2c374485eaa77e7814f47e138 / 116728 | 0.9755448882327319 | NOT_CONFIRMED |
| 08-gemm-MEDIUM-s89-C/c1 | v2/0 | comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,10,10) | CONFIRMED | 3b7bed9b94f918aaf67ec7de0abdc870457ed9ba3cb65d0cebfadf9ad3cb9905 / 116728 | 1.7058923708288685 | 1.6935370796940643 |
| 08-gemm-MEDIUM-s89-C/c1 | v2/1 | comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,120,110) | CONFIRMED | 530ab088c232ea5cf6fd57283eb4e9f75d14990aa2682cafdd2809b64188f0b0 / 124920 | 1.7067961047271583 | 1.6943402881672354 |
| 08-gemm-MEDIUM-s89-C/c1 | v2/2 | comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,120,2) | CONFIRMED | 23634b44bd15fb7048731b1ebbd9c939b8da9dd90a3e49bab4e230cc1c4512cf / 116728 | 0.9507322985758055 | NOT_CONFIRMED |
| 08-gemm-MEDIUM-s89-C/c1 | v2/3 | comp01.Tile2D(@S0.comp01.k,@S0.comp01.j_0,2,110) | CONFIRMED | e9d8383021e562be8eff38aa65df0ad75b2f9396c7a5b054427a298698dc6095 / 124920 | 1.242606593322155 | 1.2473468952643871 |
| 08-gemm-MEDIUM-s89-C/c7 | v1/0 | comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,10,10,10) | CONFIRMED | afb394b29ea14aaf85fa0e0d5a884da3abc9e91f363bae3336680fa9b6bf2895 / 116728 | 0.5080883278270633 | 0.49989427709607026 |
| 08-gemm-MEDIUM-s89-C/c7 | v1/1 | comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,2,2,2) | CERTIFICATION_REJECTED | UNKNOWN / UNKNOWN | UNKNOWN | NOT_CONFIRMED |
| 08-gemm-MEDIUM-s89-C/c7 | v1/2 | comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,24,4,2) | CERTIFICATION_REJECTED | UNKNOWN / UNKNOWN | UNKNOWN | NOT_CONFIRMED |
| 08-gemm-MEDIUM-s89-C/c7 | v1/3 | comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,4,22,2) | CERTIFICATION_REJECTED | UNKNOWN / UNKNOWN | UNKNOWN | NOT_CONFIRMED |
| 08-gemm-MEDIUM-s89-C/c7 | v2/0 | comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,10,10,10) | CONFIRMED | afb394b29ea14aaf85fa0e0d5a884da3abc9e91f363bae3336680fa9b6bf2895 / 116728 | 0.5080883278270633 | 0.49989427709607026 |
| 08-gemm-MEDIUM-s89-C/c7 | v2/1 | comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,2,2,2) | CERTIFICATION_REJECTED | UNKNOWN / UNKNOWN | UNKNOWN | NOT_CONFIRMED |
| 08-gemm-MEDIUM-s89-C/c7 | v2/2 | comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,8,11,2) | CERTIFICATION_REJECTED | UNKNOWN / UNKNOWN | UNKNOWN | NOT_CONFIRMED |
| 08-gemm-MEDIUM-s89-C/c7 | v2/3 | comp01.Tile3D(@S1.comp01.k.outer,@S1.comp01.j_0.outer,@S1.comp01.k.inner,12,2,5) | CERTIFICATION_REJECTED | UNKNOWN / UNKNOWN | UNKNOWN | NOT_CONFIRMED |
| 08-gemm-MEDIUM-s89-C/c13 | v1/0 | comp01.Unroll(@S1.comp01.j_0.outer,10) | CONFIRMED | b7a3357444331a6d458013dd6482dfacc4f93fb6572248ddc65b6647ed0f52d8 / 120824 | 0.8999906297038387 | 0.8979515251160676 |
| 08-gemm-MEDIUM-s89-C/c13 | v1/1 | comp01.Unroll(@S1.comp01.j_0.outer,2) | CONFIRMED | f6cdb535cbfaac03368398400373226601e87627374c37e669799f9e9c93ef85 / 120824 | 1.501505511794283 | 1.4674384705803156 |
| 08-gemm-MEDIUM-s89-C/c13 | v1/2 | comp01.Unroll(@S1.comp01.j_0.outer,22) | CERTIFICATION_REJECTED | UNKNOWN / UNKNOWN | UNKNOWN | NOT_CONFIRMED |
| 08-gemm-MEDIUM-s89-C/c13 | v1/3 | comp01.Unroll(@S1.comp01.j_0.outer,4) | CONFIRMED | c7c67d83d344ba93d5d48158a8fec76fb34478cf98ab2907a023d6283023ef7b / 124920 | 1.2081071504424967 | 1.2016859538848235 |
| 08-gemm-MEDIUM-s89-C/c13 | v2/0 | comp01.Unroll(@S1.comp01.j_0.outer,10) | CONFIRMED | b7a3357444331a6d458013dd6482dfacc4f93fb6572248ddc65b6647ed0f52d8 / 120824 | 0.8999906297038387 | 0.8979515251160676 |
| 08-gemm-MEDIUM-s89-C/c13 | v2/1 | comp01.Unroll(@S1.comp01.j_0.outer,2) | CONFIRMED | f6cdb535cbfaac03368398400373226601e87627374c37e669799f9e9c93ef85 / 120824 | 1.501505511794283 | 1.4674384705803156 |
| 08-gemm-MEDIUM-s89-C/c13 | v2/2 | comp01.Unroll(@S1.comp01.j_0.outer,11) | CONFIRMED | e7dbc8ced24562e8df4df2909505b8bc707ae5d2ddf896a76de47a3b2c16c07b / 133112 | 1.0407181736045308 | 1.0343395149733838 |
| 08-gemm-MEDIUM-s89-C/c13 | v2/3 | comp01.Unroll(@S1.comp01.j_0.outer,4) | CONFIRMED | c7c67d83d344ba93d5d48158a8fec76fb34478cf98ab2907a023d6283023ef7b / 124920 | 1.2081071504424967 | 1.2016859538848235 |
| 24-3mm-MEDIUM-s17-C/c6 | v1/0 | comp01.Unroll(@S2.comp01.i,4) | CONFIRMED | 42d3dc030106df3f2d1cc2264acbbb3006387e5b8d13c511b9265177a2b031d1 / 116792 | 1.276992765871138 | 1.2712423255046983 |
| 24-3mm-MEDIUM-s17-C/c6 | v1/1 | comp01.Unroll(@S2.comp01.i,180) | CERTIFICATION_REJECTED | UNKNOWN / UNKNOWN | UNKNOWN | NOT_CONFIRMED |
| 24-3mm-MEDIUM-s17-C/c6 | v1/2 | comp01.Unroll(@S2.comp01.i,36) | CONFIRMED | 5d39d0783abeee223ec7d76b0f475e5f40f9b89d0fdba2562cf658e007d55b55 / 120888 | 1.2053911556918122 | NOT_CONFIRMED |
| 24-3mm-MEDIUM-s17-C/c6 | v1/3 | comp01.Unroll(@S2.comp01.i,9) | CONFIRMED | e8232dadb92d98bda32a6ac352268fcdfb71d8f515c05ed60a42014925bdcb69 / 116792 | 1.2794007352855454 | 1.282777120513763 |
| 24-3mm-MEDIUM-s17-C/c6 | v2/0 | comp01.Unroll(@S2.comp01.i,4) | CONFIRMED | 42d3dc030106df3f2d1cc2264acbbb3006387e5b8d13c511b9265177a2b031d1 / 116792 | 1.276992765871138 | 1.2712423255046983 |
| 24-3mm-MEDIUM-s17-C/c6 | v2/1 | comp01.Unroll(@S2.comp01.i,90) | CONFIRMED | 43543f9259c3aa32f151f60ade3930b1f28b0c9433a7541ab4effde9214aba08 / 129080 | 1.1571456909404292 | NOT_CONFIRMED |
| 24-3mm-MEDIUM-s17-C/c6 | v2/2 | comp01.Unroll(@S2.comp01.i,18) | CONFIRMED | 09da2986902e474c8400465a383c68eb194eacb68541bb25c095047e3a887836 / 116792 | 1.2385692862464985 | NOT_CONFIRMED |
| 24-3mm-MEDIUM-s17-C/c6 | v2/3 | comp01.Unroll(@S2.comp01.i,2) | CONFIRMED | c762f5beeab16780ce92cff6aeed1ae80bed7b0e6a2e3019ba8b544b1629f647 / 116792 | 1.2632716900632437 | NOT_CONFIRMED |

| Cohort | Independent Finalizer roles | Status | Speedup | Raw result |
|---|---|---|---:|---|
| 01-gemm-MEDIUM-s17-C/c10 | original:v1, original:v2 | PASS | 1.5174280900196533 | 01-gemm-MEDIUM-s17-C-c10/finalizers/c660dda670b8401d1c350efbdaee8e0b476f331c099eb84f1c44f1791b211d4e/result.json |
| 01-gemm-MEDIUM-s17-C/c10 | arm_best:v1, above_parent:v1, above_original:v1 | PASS | 1.4935308587072837 | 01-gemm-MEDIUM-s17-C-c10/finalizers/2be4adafdaaf3c03a1947155416f119d34e0ed655e6e5e34243c753d563f5831/result.json |
| 01-gemm-MEDIUM-s17-C/c10 | arm_best:v2, above_parent:v2, above_original:v2 | PASS | 1.491948775711969 | 01-gemm-MEDIUM-s17-C-c10/finalizers/c85a6c7547eb28f937a99e792d4da82fb771d0aaa5406e0d44920a295755eb34/result.json |
| 01-gemm-MEDIUM-s17-C/c10 | above_parent:v2, above_original:v2 | PASS | 1.4776275417133649 | 01-gemm-MEDIUM-s17-C-c10/finalizers/fb93702d4deb0947bcf78181d45be72b06ce23753c82d9c6872347fefe69ff35/result.json |
| 01-gemm-MEDIUM-s17-C/c10 | parent | PASS | 1.4900789850180787 | 01-gemm-MEDIUM-s17-C-c10/finalizers/control-c9b628bad02091e86073ade0d7c4e68c305c2312e505e7c2b4bb6617798e7e76/result.json |
| 01-gemm-MEDIUM-s17-C/c10 | historical_incumbent | PASS | 1.4862326866897817 | 01-gemm-MEDIUM-s17-C-c10/finalizers/control-36153077c22f469e7c3fafa7b7d49fb7ae38e92a20067b97fdb9e8eba1f5c9fb/result.json |
| 08-gemm-MEDIUM-s89-C/c1 | original:v1, arm_best:v1, original:v2 | PASS | 1.6935370796940643 | 08-gemm-MEDIUM-s89-C-c1/finalizers/7081ff018911507ccfe819d7827b020d721d51a6a514707c8fd2c46e9fdc12da/result.json |
| 08-gemm-MEDIUM-s89-C/c1 | arm_best:v2, above_parent:v2, above_original:v2 | PASS | 1.6943402881672354 | 08-gemm-MEDIUM-s89-C-c1/finalizers/f316c4b331643f050df6331cd53b8caadaccd1f18b371469a704a36dd7098cc2/result.json |
| 08-gemm-MEDIUM-s89-C/c1 | above_parent:v2 | PASS | 1.2473468952643871 | 08-gemm-MEDIUM-s89-C-c1/finalizers/53eda3ae74d1c31ba5dfc563077b332518346285ecd12cb66ad3088a4a5d0621/result.json |
| 08-gemm-MEDIUM-s89-C/c1 | parent, historical_incumbent | PASS | 1.0 | 08-gemm-MEDIUM-s89-C-c1/finalizers/control-4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945/result.json |
| 08-gemm-MEDIUM-s89-C/c7 | original:v1, arm_best:v1, original:v2, arm_best:v2 | PASS | 0.49989427709607026 | 08-gemm-MEDIUM-s89-C-c7/finalizers/1abdbc3d5838087cf5a6971393f3071b4b2ce1ed0e300e632ea64b0225eab5ab/result.json |
| 08-gemm-MEDIUM-s89-C/c7 | parent, historical_incumbent | PASS | 1.6999825580394339 | 08-gemm-MEDIUM-s89-C-c7/finalizers/control-7081ff018911507ccfe819d7827b020d721d51a6a514707c8fd2c46e9fdc12da/result.json |
| 08-gemm-MEDIUM-s89-C/c13 | original:v1, original:v2 | PASS | 0.8979515251160676 | 08-gemm-MEDIUM-s89-C-c13/finalizers/a1a18bae6ea9eb704a6162f513408a82e717374cb790dc876e39c1b0ec8e2dcb/result.json |
| 08-gemm-MEDIUM-s89-C/c13 | arm_best:v1, above_original:v1, arm_best:v2, above_original:v2 | PASS | 1.4674384705803156 | 08-gemm-MEDIUM-s89-C-c13/finalizers/3058e693a020fa0d764f4f3bf9b74f8d840709f3b1fa2db85e435e56fa6ae0e9/result.json |
| 08-gemm-MEDIUM-s89-C/c13 | above_original:v1, above_original:v2 | PASS | 1.2016859538848235 | 08-gemm-MEDIUM-s89-C-c13/finalizers/db3b15982e8c5911f3a3464dd58d22390eaad879830213915e976a76ef4aa99d/result.json |
| 08-gemm-MEDIUM-s89-C/c13 | above_original:v2 | PASS | 1.0343395149733838 | 08-gemm-MEDIUM-s89-C-c13/finalizers/4c404a74be0dd5380436513c1025f662866d13cff165621f1ac8d582a14af5c8/result.json |
| 08-gemm-MEDIUM-s89-C/c13 | parent, historical_incumbent | PASS | 1.692857100058121 | 08-gemm-MEDIUM-s89-C-c13/finalizers/control-7081ff018911507ccfe819d7827b020d721d51a6a514707c8fd2c46e9fdc12da/result.json |
| 24-3mm-MEDIUM-s17-C/c6 | original:v1, original:v2, arm_best:v2 | PASS | 1.2712423255046983 | 24-3mm-MEDIUM-s17-C-c6/finalizers/2aa985affe4d5689324a19a9dceeacfbfadfeabc78fdf8bf4b40a564f48b3035/result.json |
| 24-3mm-MEDIUM-s17-C/c6 | arm_best:v1, above_parent:v1, above_original:v1 | PASS | 1.282777120513763 | 24-3mm-MEDIUM-s17-C-c6/finalizers/ed7a5f934d541db5ec5facf8d290b4f4b0dd8bb38915042d13762b8cc965e3c9/result.json |
| 24-3mm-MEDIUM-s17-C/c6 | parent | PASS | 1.2651284211509013 | 24-3mm-MEDIUM-s17-C-c6/finalizers/control-58520c5db45ec6d4c823575994bb0da3e019637660982f8cecaed60db40beda8/result.json |
| 24-3mm-MEDIUM-s17-C/c6 | historical_incumbent | PASS | 1.2642322462100073 | 24-3mm-MEDIUM-s17-C-c6/finalizers/control-16236f9eac9f22e8498ecb4e95c76b44a63640c85c0b35e74f35d3df247b9cf9/result.json |
