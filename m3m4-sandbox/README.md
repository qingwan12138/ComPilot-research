# M4-StaticOnly v1.0 · 离线验真沙盒

Phase 2 的 CPU 环境恢复、4090 服务/隧道和 Stage 1D 一键编排见 [仓库首页](../README.md#phase-2cpu-与-rtx-4090-一键启动) 与 [多节点启动说明](docs/phase2-launcher.md)。以下内容保留 M4 历史说明。

本目录实现编译期证据提取。冻结参考仓库为 `/root/ComPilot-research/feasibility-v1.1`，基准提交为 `6b23d5f306b4efbbc3afaaf0057af6e59a7ccefb`。沙盒没有挂接到 P1。设计原文保存在 [design-v1.0.md](reports/design-v1.0.md)，SHA-256 为 `790a72a51bf163d64bc004386298283fe4a76426d12b114dd324c910a14bd11e`。

## 已核实的接口

| 项目 | 冻结实现与证据 |
|---|---|
| 原版非法定位 | `reference/src/compilot_utils.py` 中 `LOCALIZE_ILLEGALITY` 默认 0。对非法复合调度，显式开启才会用单独动作重建、调用合法性检查，返回提示文本；孤立动作非法与前缀首次观测非法是两种证据。 |
| 冻结 P1 路径 | `P1-Batch1/driver.py` 经 V-G 的 `bind()`，消费 `P0.6-final/vg/binding.py` 中的 BindingError；当前路径没有开启原版孤立动作诊断。`BindingError` 带 outcome、state、steps、calls 和消息。步骤含 action、before、计算块/迭代器树及失败原因；`planner.json` 保存 bindings 和 prefix_calls。仅在现有原生回执确证时生成 FIRST_OBSERVED_ILLEGAL_PREFIX。新作的额外检查单独计 S 和 H。 |
| B′ 反馈槽位 | `Last compiler feedback` 来自 `state['feedback']`。独立格式化器追加至原文，保留原速度比、测量不确定性和既有协议。单次追加最多三组，至多 120 tokens。未接推理服务。 |
| 产物身份 | `evidence/completed/<run>.json` 的 files 和 audit.objects 锁定内容。保留库在数据盘 `P1-Batch1/evaluator/<store>/objects/<64位SHA256>`，文件名没有 .so 扩展。符号入口为生成器定义的函数，另有 _argv、_metadata 和运行时辅助函数。并行工作体只由实际引用及重定位纳入。 |
| 生成与链接 | 冻结 backend.compile() 先 native legality，再以 execution_no_check 提交规范调度。TiraLibCpp 的 `src/actions.cc` 调 `tiramisu::codegen(buffers,name+".o")`；Tiramisu 的 `src/tiramisu_function.cpp` 生成顺序/域及 Halide 语句，再 gen_halide_obj。 `src/tiramisu_codegen_halide.cpp` 的 Halide Module::compile 走内嵌 LLVM 优化与机器码生成，输出 ELF 可重定位对象；TiraLibCpp 用 `g++ -shared -o <name>.o.so <name>.o` 链接。backend 对对象和共享库分别留 SHA。此处是 AOT，最终内核 Target 为 x86-64-linux-avx-large_buffers-sse41。 |
| 并行证据 | 3mm p017 的目标中有三处 halide_do_par_for 调用，另有三个目标专属 outlined 函数，运行时依赖 pthread_create。该 ELF 未链接 libgomp/libomp。判断依据是目标代码的调用位置，未把整个 .so 中自带运行时符号的存在当作并行证据。 |

适配器接口、精确源码位置和原生回执示例见 [前段接口审查](reports/frontend-audit.md)。

## 目录及使用

- `m4_static/schema.py` 定义可序列化字段。缺失标记 UNAVAILABLE 或 UNKNOWN；真正得到的零保留为零。
- `m4_static/frontend_diag.py` 提供 V-G / 原生合法性适配、前缀记忆及额外调用账本。记忆以 run、程序/源文件、编译器/目标、作用域和失败类别隔离。
- `m4_static/binary_e1.py` 提供 `analyze(path, symbol=None, *, target, config)` 与 `compare(candidate, baseline, prior)`。自动入口依靠唯一的 Halide ABI 导出组合；也可使用冻结清单确认的符号。完整 SHA、原始机器码哈希、规范化反汇编哈希均保留。身份为精确代码身份，不作语义等价判断。
- `m4_static/disasm_e2_e3.py` 解析目标范围的 objdump 指令、控制流、GOT 重定位和可识别跳转表。x86-64 SysV 后端独立登记，未实现架构保留缺失状态。比较契约必须同时包含工作负载及规模、编译器、编译选项、目标。
- `m4_static/llvm_remarks_e4.py` 读 LLVM YAML 和文本诊断，只允许有来源映射的条目进入反馈。
- `m4_static/formatter.py` 区分前后段事件。逐次反馈的真实冻结 Qwen tokenizer 离线计数见 [token 核查](reports/formatter-token-check.json)。
- `scripts/` 含 A1、A2 入口、独立 Capstone 审查与 A1 报告生成。 `tests/` 含单测，`reports/` 含持久化报告、原始诊断日志及冻结核验结果。原始目标反汇编位于 `/tmp/m4-work/a1/<run>/`；每个文件的路径和 SHA-256 都收录在 A1 JSON。

## 在服务器复核

依赖列在 pyproject.toml。此次把 pytest、pyelftools、PyYAML、Capstone 安装在临时目录；试验不依赖修改冻结环境。下面的 A2 命令仅运行代码生成器以生成对象。

```bash
cd /root/ComPilot-research/m3m4-sandbox
export TMPDIR=/tmp/m4-work HOME=/tmp/m4-work/home PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=/tmp/m4-work/dependencies:$PWD
PY=/root/miniconda3/bin/python
"$PY" -B -m pytest --basetemp=/tmp/m4-work/pytest-review
"$PY" -B scripts/run_gate_m4_a1.py
"$PY" -B scripts/audit_instructions.py
"$PY" -B scripts/verify_a1_review.py
"$PY" -B scripts/report_a1.py
"$PY" -B scripts/run_gate_m4_a2.py
```

## 验真结果

- [Gate M4-A1](reports/gate-m4-a1.md) · [逐对象与 Delta](reports/a1.json) · [独立解码](reports/a1-independent-decode.json)。只扫描已封存 run 的现存目标；GC 后无法取得且没有已验证副本的候选不能补测或凭哈希还原。
- [Gate M4-A2](reports/gate-m4-a2.md) · [编译调用与成本](reports/a2.json)。本机可导出向量诊断，但这两份实测模块所给诊断均不能确定归属，因此默认关闭可归因 remarks。A1 不以 E4 为输入。
- [pytest](reports/pytest.txt) · [冻结比对](reports/freeze-check.txt)。全程 E=0，未进行模型采样。
