"""Write a compact Chinese evidence report after the audited second attempt."""
from collections import Counter
from pathlib import Path
import json
from inventory import HERE,ROOT,read


def main():
    first=read(HERE/"attempt-01/summary.json")
    second=read(HERE/"attempt-02/summary.json")
    audit=read(HERE/"attempt-02/audit.json")
    controls=read(HERE/"attempt-01/historical_interface_controls/summary.json")
    assert second["total"]==audit["records_checked"]==41
    rows=[read(p) for p in sorted((HERE/"attempt-02").glob("P0-*/result.json"))]
    duplicates=41-len({(r["kernel"],r["original_canonical"]) for r in rows})
    finish=Counter(r["original_finish_reason"] for r in rows)
    libs=sum(r["library_hash_equal"] is True for r in rows)
    objs=sum(r["object_hash_equal"] is True for r in rows)
    header = [
        "# 原 P0 成功候选的完整回放",
        "",
        f"八个 MEDIUM 历史运行共有 41 条优化候选同时满足原 E=V=B=1、outcome=ran 和 measure.json 的 VALID。保留跨种子重复的 {duplicates} 条记录。来源清单记录原始 HTTP、候选、数值验证、程序描述和生成器的路径与 SHA-256。[原始清单](inventory.json)",
        "",
        "| 冻结版 | 输入 | DSL 一致 | 动态绑定 | 原生合法 | canonical 一致 | 成功重新编译 | 独立 VALID |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name,d in (("初版",first),("修订版",second)):
        header.append("| "+" | ".join(map(str,[name,d["total"],d["dsl_equal"],d["bound"],d["native_legal"],d["canonical_equal"],d["compiled"],d["valid"]]))+" |")
    header.extend(["","| 内核 | 分母 | 修订版原生合法 | 新编 | 独立 VALID |","|---|---:|---:|---:|---:|"])
    for k in sorted({r["kernel"] for r in rows}):
        part=[r for r in rows if r["kernel"]==k]
        header.append("| "+" | ".join(map(str,[k,len(part),*(sum(r[x] for r in part) for x in ["native_legal","compiled","valid"])]))+" |")
    header.extend(["",
        f"每行从原 assistant 消息开始，跳过历史格式中不存在的 Decision 项。{finish['stop']} 份原响应正常结束。2mm s23 p037 的 finish_reason=length，截断发生在完整调度之后的解释，原始提案和模型原文中的唯一 schedule 块完全一致。",
        "",
        f"冻结原生服务用每条新绑定生成的调度执行 execution_no_check，在该候选独享的空目录创建 .o 和 .o.so。服务的测时 wrapper 指向 /bin/true。随后冻结 P0.5 独立验对器以原种子重置缓冲区、运行两次并比较所有要求的输出。重新编译后，{objs}/41 个 .o 与 {libs}/41 个 .so 与原文件摘要相同。[逐条账本](attempt-02/ledger.csv) · [原始记录](attempt-02/) · [独立审计](attempt-02/audit.json)",
        "",
        "初版在 2mm 的 s11 p033、s23 p039、p044、p045 首次遇到 ISL 裁去恒定 tile 坐标时，无法把 AST 公布的迭代器名与调度坐标对应起来。其他 37 条均按原 canonical 全流程通过。四个拒绝被原样保留。[初版逐条账本](attempt-01/ledger.csv)",
        "",
        f"针对上述四条，独立对照从原回复调用冻结旧翻译器，得到 {controls['canonical_equal']}/4 条原 canonical，重新编译并独立通过 {controls['verified']}/4。该对照单独计数。[旧接口对照](attempt-01/historical_interface_controls/summary.json)",
        "",
        "p044 的最终并行指令作用于实际可见的第二棵循环树根 c5。原始代码生成记录和旧接口对照重编产生的 Halide IR 均显示并行 c5 包含 D 的初始化及乘加。独立原生查询分别确认可见标签 L0 和 c5 对应的调度坐标 L2 的并行合法性。[真实重编 IR](attempt-01/historical_interface_controls/P0-2mm-MEDIUM-s23-p044/compile.stdout) · [两次合法性结果](attempt-01/p044_parallel_axis_diagnostic/summary.json)",
        "",
        "新旧两次回放均保留模块源码快照、每条原始请求/回复、候选原身份、前缀 AST 和 ISL 证明、采用的 canonical、原生调用及编译回执、独立验对回执和首个分歧。四内核空调度重编均为 VALID，另编译的同 ABI 空实现被判为 INVALID。[验对器正负对照](fixtures/independent-6llr2fp8/fixtures.json)",
        ""])
    (HERE/"回放核验.md").write_text("\n".join(header))


if __name__=="__main__":
    main()
