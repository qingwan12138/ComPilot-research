# R3.1C 八开发算子总报告（seed=102）

日期：2026-12-05。**整体未全部通过：5个完成原生候选闭环，2个覆盖失败，1个未执行。** 各批次独立保留，不能将Sentinel PASS外推为8算子PASS。

执行提交：Sentinel/原remaining为 `32b5902`；获批子集与单次重试为 `f29cca0`。仅此前授权的CLI种子/子集接线变动，冻结机制/Prompt/P v2/门限不变。MEDIUM、CSE ON、seed102；每算子至多6HTTP/12候选；未读取留出集或启动R3.2。

## 八算子状态总表

| 算子 | 覆盖状态 | 首次input tokens / ROOT断言 | HTTP/候选 | 非ROOT CSE继续决策 | Finalizer | 停止原因 |
|---|---|---|---:|---|---|---|
| gemm | 完成闭环 | 3258 / PASS | 6/12 | 是 | 1.681886× / CONFIRMED | 6 HTTP/12候选预算耗尽；完成多步推进 |
| covariance | 完成闭环 | 4738 / PASS | 2/1 | 否 | 1.000000× / CONFIRMED | 严重退化候选保留，ROOT不推进；第2轮STOP |
| 3mm | 完成闭环 | 4683 / PASS | 2/1 | 是 | 1.263406× / CONFIRMED | 推进S1后第2轮STOP |
| atax | 完成闭环 | 3434 / PASS | 6/6 | 否 | 1.000000× / CONFIRMED | 6 HTTP预算耗尽；ROOT最终交付 |
| jacobi-2d | 完成闭环 | 3583 / PASS | 6/6 | 否 | 1.000000× / CONFIRMED | 6 HTTP预算耗尽；ROOT最终交付 |
| fdtd-2d | **覆盖失败** | 4328 / PASS | 2/1 | 否 | 1.000000× / CONFIRMED（仅基线，不构成候选覆盖） | 并行候选认证拒绝，第2轮STOP；覆盖不足导致批次停止 |
| seidel-2d | **覆盖失败** | 3186 / PASS | 6/9 | 否 | 1.000000× / CONFIRMED（仅基线，不构成候选覆盖） | 8次认证拒绝+1次批次不独立；覆盖不足导致重试批次停止 |
| Cholesky | **未执行** | — | 0/0 | 未覆盖 | — | 前序FDTD失败、随后噪声失败、单次重试Seidel失败依次阻断；从未发出请求 |

ROOT断言PASS指BOUND、访问表达式非空、proven_dependences UNKNOWN、8原语native tested全部0。ATAX/Jacobi/Covariance虽然交付1.000×，存在真实候选B/V/E；FDTD/Seidel的基线Finalizer PASS不能弥补候选覆盖不足。未执行Cholesky不代表不兼容或性能失败。

## 各批次与失败留痕

| 批次 | Gate | 文件校验 | 原因 |
|---|---|---:|---|
| sentinel | PASS | 254/254 PASS | 两算子覆盖与终验通过 |
| remaining | FAIL | 277/277 PASS | RuntimeError('native coverage UNKNOWN; stop without selective retry') |
| last2-noise-fail | FAIL | 50/50 PASS | ValueError('50-point IQR noise ratio 0.015501345221818539 is not strictly <1.5%') |
| last2-retry1 | FAIL | 118/118 PASS | RuntimeError('native coverage UNKNOWN; stop without selective retry') |

原seed101：GEMM首轮STOP，1HTTP/0候选，单独保留；不纳入seed102统计。随后12次纯推理探针0/12 STOP，同seed/温度GEMM CSE OFF/ON回复一致；仅支持未观察到稳定CSE诱发STOP，不证明唯一因果。诊断不计入正式在线预算、没有原生执行。

## 预算与成本

| 算子 | HTTP/候选 | 输入/输出Token | 搜索B/V/E | G3/native legality/前缀步数 | 认证秒 | Run秒（含Finalizer） |
|---|---:|---:|---|---|---:|---:|
| gemm | 6/12 | 28970/303 | 9/9/9 | 10/129/23 | 3.321849 | 37.316807 |
| covariance | 2/1 | 10034/58 | 1/1/1 | 1/20/1 | 0.482376 | 6.577263 |
| 3mm | 2/1 | 9921/55 | 1/1/1 | 1/16/1 | 0.409287 | 7.076026 |
| atax | 6/6 | 24545/293 | 1/1/1 | 6/72/6 | 1.123237 | 12.286942 |
| jacobi-2d | 6/6 | 26150/314 | 1/1/1 | 6/42/6 | 1.665581 | 13.922750 |
| fdtd-2d | 2/1 | 9363/55 | 0/0/0 | 1/7/1 | 0.284561 | 3.718663 |
| seidel-2d | 6/9 | 25834/314 | 0/0/0 | 8/42/8 | 3.227134 | 14.344329 |

seed102在线合计：**30 HTTP、36候选、134817输入 + 1392输出 = 136209 tokens**。分批预算分别核查，不能将新的授权子集视为原失败批次续跑PASS。

| 算子 | baseline B/V/E；timer预热/有效 | 搜索timer预热/有效 | Finalizer B/V/E；timer预热/有效 |
|---|---|---|---|
| gemm | 1/1/1；2/6 | 18/54 | 0/2/2；4/44 |
| covariance | 1/1/1；2/6 | 2/6 | 0/2/2；4/44 |
| 3mm | 1/1/1；2/6 | 2/6 | 0/2/2；4/44 |
| atax | 1/1/1；2/6 | 2/6 | 0/2/2；4/44 |
| jacobi-2d | 1/1/1；2/6 | 2/6 | 0/2/2；4/44 |
| fdtd-2d | 1/1/1；2/6 | 0/0 | 0/2/2；4/44 |
| seidel-2d | 1/1/1；2/6 | 0/0 | 0/2/2；4/44 |

Finalizer复用锁定ELF，独立验证baseline与selected并配对确认。三个通过预检的批次各300噪声timer calls；噪声失败批次已完成GEMM 1T/4T各75次，合计150。以上仅噪声专用timer，共1050次；预检内部baseline测量、Target构建等额外成本保留原始证据，不混入搜索或宣称为零。预检完整编译/认证聚合数与分阶段墙钟未由冻结入口统一登记，标记UNKNOWN。

## 关键观测与限制

- GEMM：外层并行后，Unroll原参数2扩展为2/110/20/5；110成为冠军，搜索1.698764×、独立终验1.681886×。后续1.724145×处于刷新门限内，受控探索但未替换incumbent。
- Covariance：并行候选0.578126×，SEVERE_RETAINED，active/incumbent保持ROOT。
- FDTD：`comp00.Parallelize(@S0.comp00.t)` CERTIFICATION_REJECTED后STOP。
- Seidel：Parallelize(t)、Interchange(i,j)、Unroll(i,2/199/16/64)、Reverse(j)、再Parallelize(t)共8个认证拒绝；Unroll+Tile批次1个BATCH_NOT_INDEPENDENT。始终S0。认证拒绝不直接等价于框架缺陷，需另行只读根因审计。
- 子集首试GEMM4T噪声1.5501%失败；获批单次新鲜预检4/4通过，但在Seidel覆盖不足处终止。没有自动再试、跳过或启动Cholesky。

## 证据索引与可复核性

完整二进制证据包保留于本地Downloads，未上传Git大文件；Git中提交包SHA、完整逐文件SHA、原gate和逐轮JSON。逐轮detail记录原始回复、事件行号、输入状态、候选结果及active/incumbent；原始绝对路径作为执行来源保留，不代表其他机器可直接访问。

| 文件名 | SHA-256 |
|---|---|
| `r31c-sentinel-s102-evidence.tar.gz` | `703524de393e7d6cb57c65fa1a7e10861b4a117ffdd7cffa36344dd8d44ab0a6` |
| `r31c-remaining-s102-evidence.tar.gz` | `9da0540dac250b8dfb0135320e242961cc8e89449de83c81ba6cbf763714044d` |
| `r31c-last2-s102-evidence.tar.gz` | `a486479992de1828a937465d061139e42c52d47b5d81591b1bdefced86d373b7` |
| `r31c-last2-retry1-s102-evidence.tar.gz` | `6228aee853c26540ad7724370d29bb36bb1a56073085a3617e807acd6fd87ddb` |
| `r31c-sentinel-7ff979f-results.tar.gz`（seed101） | `0635d2894a0c627a9ec7ca54030dece42ac0c6de5d4320f378098ca4b1319e9d` |

本次报告整理没有连接云机、发起模型请求或执行原生编译/测速。两台云机保持运行，等待用户决定。
