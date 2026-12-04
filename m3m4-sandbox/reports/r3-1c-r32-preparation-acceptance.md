# R3.2-Preparation 验收报告（Commit 3）

范围：纯本地离线冻结准备，未启动 R3.2A、云主机、GPU、LLM、原生编译或新测速。

## 三个独立提交

| 提交 | 内容 |
|---|---|
| `31ecf58` | 反馈身份、共享历史与上下文硬门控 |
| `2ac06e3` | 独立 Unroll origin v2 版本及原生功能验收计划 |
| 本报告所在 Commit 3（交付回执提供完整 hash） | 中立 Prompt、24-run 配置、配置哈希与终止分流 |

Commit 3 的可复算定位命令：`git log -1 --format=%H -- m3m4-sandbox/r3/r32a.frozen.json`。不额外创建第四个报告提交来回写自引用 hash。

## 冻结配置

配置 SHA-256：`77f9b18d22fe0a0bd66ec8692b01e4b285fae6feb04cb6903ca6fd68aca4fb82`。配置文件：[r32a.frozen.json](../r3/r32a.frozen.json)。采用解析 CLI 后的实际有效配置 canonical JSON（UTF-8、排序键、紧凑分隔符）计算，不对命令行原始字符串或模板单独取哈希。

- 4 算子 × 3 seeds × B/C = 24 runs / 12 paired blocks；Cholesky 明确延后 R3.2B。
- MEDIUM；seeds 301/401/501；B CSE OFF、C CSE ON。
- 每 run 15 HTTP / 30 candidates；总上限 360 / 720。
- Qwen/Qwen2.5-Coder-7B-Instruct，revision c03e6d358207e414f1eca0bb1891e29f1db0e242；temperature=1.0、top_p=1.0，HTTP seed=run seed + zero-based post index。
- 8192 context / 512 output，input soft=7168、hard=7680。历史 model_profile.yaml 的384输出设置未修改；本次有效配置明确锁定512，最终 transport 必须一致。
- 相同 P v2、状态阈值、Finalizer、共享历史策略、r3.2-unroll-origin-v2 认证工厂；在线额外原生预探测0，NOT_PROBED，不注入历史合法性/加速比/优选参数。
- 哈希绑定模型 revision、完整模型/Tokenizer 指纹、Prompt、认证补丁 manifest、真实选定算子/seeds/Arms/预算、历史策略与完整运行顺序，以及64个语义依赖源码/Prompt文件。包含异常停止策略 r2/execution.py；任何变更均需新的冻结审查。

## 24-run 执行顺序

seed-major；每个 seed 按 gemm、covariance、jacobi-2d、seidel-2d；配对内交替 B→C / C→B，无性能驱动重排。

| 顺序 | 配对 | seed | 算子 | Arm | CSE | HTTP / candidates |
|---:|---:|---:|---|---|---|---|
| 1 | 1 | 301 | gemm | B | OFF | 15 / 30 |
| 2 | 1 | 301 | gemm | C | ON | 15 / 30 |
| 3 | 2 | 301 | covariance | C | ON | 15 / 30 |
| 4 | 2 | 301 | covariance | B | OFF | 15 / 30 |
| 5 | 3 | 301 | jacobi-2d | B | OFF | 15 / 30 |
| 6 | 3 | 301 | jacobi-2d | C | ON | 15 / 30 |
| 7 | 4 | 301 | seidel-2d | C | ON | 15 / 30 |
| 8 | 4 | 301 | seidel-2d | B | OFF | 15 / 30 |
| 9 | 5 | 401 | gemm | B | OFF | 15 / 30 |
| 10 | 5 | 401 | gemm | C | ON | 15 / 30 |
| 11 | 6 | 401 | covariance | C | ON | 15 / 30 |
| 12 | 6 | 401 | covariance | B | OFF | 15 / 30 |
| 13 | 7 | 401 | jacobi-2d | B | OFF | 15 / 30 |
| 14 | 7 | 401 | jacobi-2d | C | ON | 15 / 30 |
| 15 | 8 | 401 | seidel-2d | C | ON | 15 / 30 |
| 16 | 8 | 401 | seidel-2d | B | OFF | 15 / 30 |
| 17 | 9 | 501 | gemm | B | OFF | 15 / 30 |
| 18 | 9 | 501 | gemm | C | ON | 15 / 30 |
| 19 | 10 | 501 | covariance | C | ON | 15 / 30 |
| 20 | 10 | 501 | covariance | B | OFF | 15 / 30 |
| 21 | 11 | 501 | jacobi-2d | B | OFF | 15 / 30 |
| 22 | 11 | 501 | jacobi-2d | C | ON | 15 / 30 |
| 23 | 12 | 501 | seidel-2d | C | ON | 15 / 30 |
| 24 | 12 | 501 | seidel-2d | B | OFF | 15 / 30 |

## Prompt 与终止分流

新版本 `r3.2a-neutral-v1` 使用用户批准的五行英文原文。NeutralPost 在共同冻结基础 system Prompt 后追加完全相同的说明，最终真实 tokenizer 计数发生在追加之后；B/C 系统消息逐字一致，基础 request 保持相同，唯一主变量是 compiler_semantic_environment。旧基础 Prompt 和旧 Smoke 配置未改。

Session 将 MODEL_STOP、HTTP_BUDGET_EXHAUSTED、CANDIDATE_BUDGET_EXHAUSTED、CONTEXT_BUDGET_EXHAUSTED 记录为明确结束原因。NO_LEGAL_CANDIDATE 和 ALL_CANDIDATES_DEGRADED 是搜索结果标签，不引入新的提前停止策略。全部正常结束仍对 incumbent 执行 Finalizer；批次不再因缺少原生覆盖而停止。数值 INVALID、证据/环境/基础设施错误及 Finalizer 失败继续熔断，保存已完成运行和失败现场，不补跑。

离线 CLI：`PYTHONPATH=m3m4-sandbox python -B -m r3.pilot --check`；默认只输出冻结计划，**没有 --execute**。注入式 run_batch 与 make_session 用于本地 Mock 验证和后续经审查的部署接线，本轮不提供自动云端部署。未来真实工厂须明确使用认证补丁版本、核验新鲜环境/模型回执；离线配置哈希不能代替实机来源证明。

## 窗口与回归证据

- Commit 1：15轮/30候选压力轨迹，含5个四候选cohort和10个单候选；真实Qwen边界7168/7169/7680/7681；超窗不扣HTTP、不发送，Finalizer保留。
- Commit 1 封存wire投影重放：30请求/36候选，C最大压缩后7793，1条超窗。该数值对应尚未追加本次共同Prompt的视图。
- 本次追加新Prompt重新用本地 hash-pinned Qwen tokenizer 统计：B最大7091（0条阻断）；C最大12901→7929（2条阻断）。详见 [r3-1c-r32a-context-neutral.json](r3-1c-r32a-context-neutral.json)。只读旧请求的历史投影重放，不是新的模型结果或原生性能。
- 无语义截断、无更换模型token计数口径、无强制STOP/去重。窗口耗尽正常结束该run，Finalizer成功后继续下一run。

## 坐标补丁与后续零LLM原生验收

Commit 2 专项34 passed；四个Seidel封存案例 f=2/199/16/64 的有限整数坐标检查及Mock证明调用通过，zero-origin/Tile/Skew行为不变，错误偏移/绑定/分区和legality=false仍拒绝。**尚未完成新的原生认证/编译/数值验对，不声称已原生CERTIFIED。**

后续按 [r3-1c-r32-unroll-native-plan.md](r3-1c-r32-unroll-native-plan.md)：Seidel四个固定Unroll、GEMM零下界factor2对照、Seidel原生非法Parallelize负例，总6个认证提案、最多5个候选编译/数值验对，另计2个ROOT初始化；全程0 LLM，不做性能排名，不选择性重跑。需另行授权，本轮不执行。

## 本地验收与隔离

- 全量pytest：1138 passed / 5 skipped / 190 subtests passed。随后补齐5个间接依赖漂移测试，专项33 passed；未把追加5项冒充已纳入先前全量计数。
- 最终代码与配置下复跑全部 R3 相关测试：379 passed / 1 skipped；包含新增漂移负例、共享 Prompt、终止分流、上下文与坐标补丁回归。
- check_r3_isolation.py PASS；冻结d77c013 checker PASS；P v2、状态阈值、旧Prompt、R2与原VG源码零diff。
- 独立审查曾发现间接源码指纹遗漏，已修复并复核关闭；当前配置绑定64文件。
- 三个本轮读到的在线归档哈希读取前后均不变；六个历史包完整性另核验留档。
- 提交后停止等待Review，不启动正式R3.2A或下一阶段。
