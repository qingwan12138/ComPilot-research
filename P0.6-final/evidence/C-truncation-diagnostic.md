# C 臂截断发生在 Decision 分隔行之前

C 臂有 45/48 个逻辑请求用尽首次的 512 tokens，同种子重试后，这 45 个又全部用尽 768 tokens。**90 份截断回执全部以 `Reasoning:` 开始，均未出现换行后紧接 `Decision:` 的分隔符。** 因此，按冻结外壳解析，它们全部停在 Reasoning 字段，尚未进入正式 schedule 字段。其余 3 个请求在首次就完整结束。[冻结外壳](../interface/freeze.py) · [原始 HTTP 回执](../interface/http/)

复核覆盖六臂全部 288 个逻辑请求和 335 份实际 HTTP 回执。下表给出四个对照臂，同一臂均为 24 个语境 × 2 个种子。列中的分界按最后一次回执从左至右检查，完整外壳使用预注册正则对原始文本全文匹配。

| 臂 | 首次截断 | 重试后仍截断 | 以 Reasoning 开头 | 出现换行 Decision 分隔符 | 接有效决策行及 schedule 开标签 | 完整闭合外壳 |
|---|---:|---:|---:|---:|---:|---:|
| A | 0/48 | 0/48 | 31 | 1 | 0 | 0 |
| B | 0/48 | 0/48 | 47 | 46 | 38 | 37 |
| C | 45/48 | 45/48 | 48 | 3 | 3 | 3 |
| D | 1/48 | 1/48 | 48 | 47 | 47 | 47 |

C 臂最终截断的 45 份文本中，34 份已经有一对字面的 `<schedule>…</schedule>`，31 份出现了形如 `comp编号.操作(` 的文本。冻结外壳允许多行 Reasoning，并用单独的 Decision 行结束该字段。缺少 Decision 时，正文里的闭标签仍属于推理文本，解码还可以继续生成解释。C 首次截断的 45 份中，28 份甚至以配对 A 臂的**整段回答**原样开头。与这 45 份配对的 D 臂均完整结束。A/C 共用基础提示，B/D 共用带格式示例的提示，C/D 共用相同外壳和特殊结束词限制。观察到的差异符合“基础提示常跳过显式分界，而示例引导模型写出分界”的解释；把预算从 512 增至 768，未挽回这 45 份。[预注册](../interface/preregistration.json) · [A–B 提示差异](../interface/prompts/A-B.diff)

在 2mm 的 p004 语境、种子 23，`chatcmpl-interface-P0-2mm-MEDIUM-s11-p004-s23-C-2` 先写出四个变换及闭标签，再写出 “This schedule combines tilting with unrolling”，直到第 768 个 token 仍无 Decision 行。配对的 `chatcmpl-interface-P0-2mm-MEDIUM-s11-p004-s23-D-1` 在第 80 个 token 完整结束，先写 `Decision: TUNE_PARAMETERS`，随后给出三项操作。该语境 A 的 99-token 回答恰为 C 重试文本的前缀；B 和 D 的 80-token 原文完全相同。[C 重试](../interface/http/P0-2mm-MEDIUM-s11-p004-s23-C.attempt2.json) · [D 首次](../interface/http/P0-2mm-MEDIUM-s11-p004-s23-D.attempt1.json) · [A 首次](../interface/http/P0-2mm-MEDIUM-s11-p004-s23-A.attempt1.json) · [B 首次](../interface/http/P0-2mm-MEDIUM-s11-p004-s23-B.attempt1.json)

