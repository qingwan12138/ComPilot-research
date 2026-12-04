# R3.0C 本地准备验收

状态：LOCAL_PREPARATION_PASS；所有新原生兼容性结论仍为 UNKNOWN。
独立分支 `research/r3-0c-census`，基于 `ceba582`。没有连接云机、调用 LLM、
启动 GPU、执行原生编译或测速。R3.0B 五组重放入口及规格、P v2、冻结 R2 保持不变。

## 实现

新增 `scripts/run_r3_0c_census.py`，默认只读资源普查。显式 `--execute` 才在 Linux
CPU 调用冻结原生执行器；每算子独立进程和目录，记录 ROOT B/V/E、真实 ELF、
原始计时、完整循环树、SCOPE_GROUPS、源注释边界、可用访问元数据、单步 G11/G2
与冻结 binder 回执，以及 P v2 参数生成/安全回退。数值极值不替代非矩形源边界。

8 个开发算子与 4 个留出算子执行同一规则。每种原语最多 8 个目标，固定 receiver
轮转与轴顺序；未覆盖数量单列，不宣称穷尽全部动作。P v2 对所有可构造的参数化
目标只生成，不测量替代参数。ROOT 基础测速不用于性能筛选。

LARGE 默认只登记资源；`--large-root` 只启用原生 ROOT/静态树，绕开包含基线测速
的 NativeRuntime，不执行 LARGE 数值验证或计时。算子级失败保留原始异常且继续
登记其余算子，最终普查有异常则返回非零；没有选择性补跑或删除算子的路径。

## 资源事实

详细逐算子、逐规模、逐路径结果见 `r3-0c-resources.json/md`。

| 项目 | 已核验组数 / 24 |
|---|---:|
| 仓库清单与验对规格 | 24 |
| 仓库历史 annotations / program.json | 24 |
| 仓库生成的 C 验对源码 | 24 |
| 环境包 Tiramisu generator | 24 |
| 环境包 initializer 头文件 | 24 |
| 环境包 init/ref.so 与 time_kernel | 24 |
| 原始 PolyBench C 依赖源码（仓库或该环境包） | **0** |

当前检出的规范 dependencies 路径及 verify/bin 未部署；不能把环境包内存在等同于
本地工作树已部署。环境包的 144 个相关成员与 verify/bin 目录软链接已流式核验，
未解包或改写该包。包 SHA-256：
`03502a2bb1cd02a1307ca93144f9c5866868c30049a81ad61c9f8acaa34c5871`。

环境包不包含部分历史 annotations 与生成 C 验对源码，但仓库中存在；部署时应组合
仓库和环境包。上述初始清单记录原始 PolyBench C 源码缺失；后续补齐情况见下文。
冻结运行时可使用已封存 ref.so；这不意味着本轮已证明原生兼容性，也不等于源码齐全。
LARGE Cholesky/LUDCMP 外部重输入缓存仅登记历史路径，当前没有宣称其完整。

## 验证结果

- 新增离线/Mock 测试：23 项通过。
- 全量 pytest：**885 passed、4 skipped、190 subtests passed**，106.29 秒。
- 默认离线 CLI 实跑：PASS。
- `check_r3_isolation.py`：PASS；内部调用未改动的 R2 checker，在干净 d77c013 检出中 PASS。
- 对 ceba582 的 R3.0B 脚本/报告、P v2、R2/configs 差异：零。
- R2.2 原始 tar SHA-256 未变，1,928/1,928 封存文件核验通过。

本次对已有文件的唯一修改是隔离检查器新增 R3.0C 入口与报告白名单；没有改动原生
后端、Prompt、参数策略或 R3.0B 规格。执行围栏沿用冻结只读恢复器；它不是针对任意
不可信子进程的 OS 沙箱，原生子进程仅调用固定冻结工具链。入口检查干净提交，执行
前后核对快照资源及冻结源码，产物落在仓库和输入之外的新目录。

此处停止，等待 CPU 信息。未来同一次开机先执行 R3.0B，再执行 R3.0C；命令与可选
LARGE 开关见资源报告。当前不进行任何云端动作。

## 参考源码补充（2026-12-04）

原始 PolyBench C 参考源码已按用户授权补入独立包
`r3-0c-polybench-c-reference.tar.gz`，12/12 个 `.c` 与冻结指纹完全一致，
12 份头文件及公共工具/许可证齐全。未展开覆盖规范 dependencies 或原始归档。
详见 `r3-0c-reference-supplement.md/json`；初始检查结果与当时测试记录保留。
