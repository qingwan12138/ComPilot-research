# R2.0 本地交付与验收

日期：2026-12-03。结果：**R2_0_LOCAL_PASS，等待 Review**。本轮未连接云主机，LLM=0、GPU=0、原生编译/测速=0；未执行 smoke 或正式 24 runs。不能把本报告解释为 R2 已有真实性能收益。

## 实现与隔离

基于 `4b9995b4f760338f9620665ac841bdb898480104`，只新增 R2 文件；原有 A+、G v1.0、G2/G3、Controller、M3/M4、Prompt、R1 脚本/报告无变更。没有修改历史档案。

- `r2/core.py`：独立 G1.1 开关、P 开关、静态边界完整性检查、原参数优先的四候选覆盖、同父隔离、双预算、D 根状态骨架生成、冻结 A+ 包装。B/C 请求格式复用冻结函数，原消息 Prompt 不改。
- `r2/native.py`：显式注入的冻结 G3/B/V/E/Finalizer 适配器和逐条 fsync JSONL；本次仅 Mock 验证，未调用原生运行。
- `scripts/validate_r2_offline.py`：恢复 119 条真实轮前状态，核对原回复与 checkpoint，复用冻结 G2，核验归档前后完整性。
- `scripts/check_r2_freeze.py`：不固定移动 HEAD，校验基线已有文件未改、R2 LF 规范化源码指纹与 manifest 自身内容指纹。
- `configs/r2-pilot.frozen.json`、`reports/r2-pilot-spec.frozen.md`：冻结参数域、次序、四臂、24-run 区组与独立 smoke 方案。

## 历史回归漏斗（实跑）

| 检查 | 结果 |
|---|---:|
| 精确恢复原始父状态/当轮短 ID | 119/119 |
| G1.1 关闭，原 INVALID_SUBMISSION 重现 | 119/119 |
| G1.1 开启，各成员单动作 G2 均通过 | 98/119 |
| 再加批次/结构前置条件，完整通过 | 90/119 |
| STRUCTURE_CONFLICT | 20 |
| BATCH_NOT_INDEPENDENT | 8 |
| SCOPE_CONFLICT | 1 |
| 新 G3 / 新原生合法性 / 新性能结论 | 未执行 / UNKNOWN |

90/119 是完整通过口径，不是单动作通过率。29 条拒收保留，没有修参数、改原语或删除批次成员。明细见 `r2-119-regression.json`：逐条源文件相对路径、原始请求/回复哈希、轮前快照哈希、完整基状态 ID、原始与映射响应、各层回执。输入前序报告 SHA-256：`62ba4d71819aa25ed71ef5ca605112180e560bd75044fb50f0c933058673c416`。

## 本地测试

最终完整命令（工作目录 `m3m4-sandbox`）：

```text
python -B -m pytest tests -q -rs --tb=short -p no:cacheprovider
644 passed, 4 skipped, 190 subtests passed in 88.56s
```

其中 R2 新增 56 项测试，包含裸坐标/精确角色唯一匹配、旧角色/跨 receiver/歧义/未知动作/非法参数拒收、全部 scope 条目完整且一致、缺字段与重复条目不能掩盖未知边界、回退原提案、P 确定性覆盖、剩余 0/1/2/3/4 截断、四候选同父且只提交赢家、重复/拒绝/编译异常收费、真实成本回调、A STOP 与 prepare/send 种子语义、D 非根输入拒收/零 POST/超过三区域、Finalizer 失败不完成。

4 项跳过明确需要 Linux 原生编译环境、历史 `/tmp` 原生二进制或 Linux `flock`。不将这些跳过计作原生 PASS。最终测试日志指纹保存于同名 JSON。

## 冻结规格

Manifest 内容 SHA-256：`bad879e3ce721c28b53a459486d354acdb223ea71c1f5e9f0c4ab25e1987c869`。

| 项目 | 冻结值 |
|---|---|
| 正式规模 | GEMM/3mm MEDIUM × 17,41,89 × A/B/C/D = 24 |
| 在线 / 无 LLM | 18 / 6 |
| 单 run 上限 | 30 HTTP、30 具体候选；D=0 HTTP |
| 全部上限 | 540 HTTP / 720 具体候选 |
| P 次序 | 原模型参数优先；边界域 max-min log 覆盖；≤4 |
| D 来源 | 未调度根状态、编译器原生 action menu；无历史冠军输入 |
| Smoke | 另设 seed5，8 runs，各≤3 HTTP/4候选（D=0 HTTP）；未执行 |
| 自动启动 | 禁止；smoke 与正式实验分别人工放行 |

本次不是可绕过评审的一键正式实验入口。未来需先核验实际硬件、冻结库/Target、模型回执、1T/4T 噪声和独立 flock，再按独立 smoke 方案确认新适配器接线、成本记录和 Finalizer。未自然触发 P 的 smoke 不能宣称完成其原生覆盖。D seed 重复仅解释为测量重复，不包装成多种随机搜索策略。

## 冻结与归档完整性

Stage 2A 解包 2,786 文件、1,080,870,460 字节，全量逐文件核验前后相同；原 tar.gz SHA-256：`cd850fa1f363dc0d8a182f53bac85a01059526a8dcd9f06444fe9a5950a03ef3`。

R1 原证据包重新计算 SHA-256：`f9d04464d293e772fde12cb39708878acdc6091526b00a813570f1e405860f08`，与历史验收一致。原始档案均未写入。测试用 root fixture 是未调度树副本，运行时 D 不读取历史文件。

复现时使用规格文件中的离线验证命令，`--root/--archive` 可指向搬迁后的本地档案；输出需全新目录。完整核验器显式禁止网络和原生子进程。提交后继续以 `check_r2_freeze.py` 核对冻结文件与清单，不要求 HEAD 停在旧审计提交。
