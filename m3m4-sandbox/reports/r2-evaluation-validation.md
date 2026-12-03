# R2 统一评价补充：本地验证记录

基于 `7f594c468b59617a68732f4c0558592a6a74e49c`，2026-12-03 完成。新增纯离线统计，不连接云主机、不运行搜索/LLM/GPU/原生编译或测速。

## 交付

- `r2/evaluation.py`：通用精确 Best-of-K、三 seed 中位数/Best-of-3、跨算子几何均值、C/B/C/A/C/D、历史最大值辅助项、独立预算曲线、成本与辅助诊断。
- `scripts/summarize_r2.py`：规范化证据导入、原始证据 SHA-256 校验、Markdown/JSON 导出及只读 `--check` 逐字节重算。
- `reports/r2-evaluation-spec.md`：与原文评价定义的关系、公式、输入字段、失败和未知数据处理、双预算与去重轴区别；主冻结规格追加引用。
- `tests/test_r2_evaluation.py`：26 项新增测试。无真实 R2 结果，测试输入均为 synthetic；没有把样例统计写成实验收益报告。

## 实跑测试

工作目录 `m3m4-sandbox`，禁用外部 pytest 插件，使用独立临时目录：

```text
python -B -m pytest tests -q -rs --tb=short -p no:cacheprovider
670 passed, 4 skipped, 190 subtests passed in 121.45s
```

原 644 项仍通过，新增 26 项通过。4 项仍需 Linux 原生环境、历史二进制或真实 flock，没有将跳过视作原生验收通过。

覆盖：K=1/2/3、K>样本数拒绝、加权偶数中位数、三 seed 只报 Best-of-3；不同统计量的几何均值和比值；P 多候选共享一个 HTTP 坐标；重复不免费退预算；D 无 HTTP 曲线且必须零 Token；搜索曲线不泄露未来终验；正常 STOP 延伸与异常中断 UNKNOWN；丢失调度身份不猜测去重；失败终验不删 seed、不补 1×；历史最大值不混入当前样本；缺成本不补零；非法预算顺序拒绝；CLI 只读输入、搬迁后 byte-check、一致性和篡改检测。

## 冻结检查

`python -B m3m4-sandbox/scripts/check_r2_freeze.py` PASS。新 manifest 内容 SHA-256：`c5365d6c05e262c7560f27fcb4e6ac6864c5a1220712654ebfebce8db19987ec`。

相对上一 manifest `bad879e3ce721c28b53a459486d354acdb223ea71c1f5e9f0c4ab25e1987c869`，仅增加评价文件/说明、更新已授权补充的规格文档指纹和整体指纹。逐字段核对原实验配置一致：四臂、种子、24-run 顺序、候选域、双上限、smoke、硬件和模型参数均未改变。所有已有实现文件指纹保持不变；未修改 R1 或历史封存归档。

## 使用边界

当前交付是统计规范和离线计算器，不是云端启动器。真实模式要求完整 24-run 名册（失败 run 也保留）和每 run 原始证据指纹。输入是**规范化证据导出**，不是自动猜字段的任意 raw JSONL；源文件哈希验证不代替未来原始日志到导出字段的语义审计。没有完整终止墙钟或具体调度身份时输出 UNKNOWN，不能为了曲线完整伪造数据。

仅三 seed 的 Best-of-3 是观察到的三次取优；不冒充 Best-of-5 或充分大样本下的总体估计，不宣称统计显著。跨硬件历史最大值默认不可比，只作带来源的辅助展示。正式 R2 与 smoke 仍等待另行放行。
