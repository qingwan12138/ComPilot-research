"""Render human-readable Gate M4-A1 results from finalized measured records."""
from __future__ import annotations

import json
from pathlib import Path


def main() -> None:
    folder = Path(__file__).resolve().parents[1] / "reports"
    data = json.loads((folder / "a1.json").read_text())
    checks = json.loads((folder / "a1-review.json").read_text())
    lines = [
        "# Gate M4-A1 · 封存产物静态验真", "",
        f"已核对 {sum(data['verified_receipt_entries'].values())} 项封存 SHA-256。"
        f"{len(checks)} 份不同 ELF 的独立双提取一致。Capstone 和 ELF 节内偏移核验覆盖 "
        f"{sum(r['scoped_functions'] for r in checks)} 个函数实例。S=B=V=E=0。", "",
        "| run / 对象 | 入口符号 | 身份 | X/Y/Z | Δ向量 | 向量读/写/算术 | 帧 B / Δ | 栈引用 / Δ | 并行调用点 |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in data["rows"]:
        lines.append("| " + " | ".join([
            r["run_id"] + "/" + r["label"], r["symbol"], r["IDENTITY_STATUS"],
            "/".join(str(r[k]) for k in ("XMM","YMM","ZMM")), str(r["STATIC_VECTOR_INSN_COUNT_DELTA"]),
            "/".join(str(r["STATIC_VECTOR_"+k+"_COUNT"]) for k in ("LOAD","STORE","ARITH")),
            f"{r['STACK_FRAME_BYTES']} / {r['STACK_FRAME_BYTES_DELTA']:+d}",
            f"{r['STACK_MEMORY_OP_COUNT']} / {r['STACK_MEMORY_OP_COUNT_DELTA']:+d}",
            str(len(r["PARALLEL_SITES"])),
        ]) + " |")
    lines += [
        "", "## 人工核查", "",
        "- 3mm 未调度入口开头有七次 push，最大显式深度 56 B。三个 vxorpd 为 packed 指令；其中使用 XMM 清零的指令也按编码计数，不能据此断言循环自动向量化。vmovsd、vmulsd、vaddsd 单列为标量。",
        "- p017 入口有三处 halide_do_par_for 调用。入口之外，三个目标专属 outlined worker 通过 GOT 重定位定位。入口六次 push 加 sub rsp,0x58 得 136 B。独立解码数出入口 11 处和首个 worker 30 处显式 RSP 内存引用，合计 41。",
        "- fdtd-2d 的两份机器代码帧深均为 48 B，p038 显式栈内存指令由 2 增至 39。cholesky 的三个 push 构成 24 B 固定帧，其显式栈内存指令为 0。durbin 的六次 push 加 0x48 得 120 B，两个 ludcmp 入口的六次 push 加 0x18 得 72 B。",
        "- 两套解码器独立核对目标字节、寄存器宽度、读、写、算术分类和显式栈引用。Capstone 侧只对本面板实际出现的助记符作逐项审查，未识别的助记符会中止审查。面板专用预期值仅在审查脚本中，提取器无算子分支。",
        "", "## 范围与原始记录", "",
        "栈帧为目标范围内单个函数最大显式栈深，含保存寄存器；不累加各线程栈、调用者返回地址或 ABI red zone。栈引用仅计显式寻址，排除 lea、nop 和隐式 push/pop。SPILL_STATUS 全部 UNKNOWN。向量宽度按指令最宽寄存器计一次。动作类向量加载/存储与算术分栏，带内存操作数的算术只计算术。",
        "每个 run 的基线来自其 confirmation/times.jsonl。3mm 的基线已从 Top-3 淘汰，以冻结验证目录中与该 run 原始 SHA-256 完全一致的 ELF 字节补足；其余基线均来自封存对象库。未保留的历史候选仅登记 SHA，不推断代码内容。",
        "a1.json 为完整机器结果，含每项 SHA、KernelCodeKey、逐函数证据、相对基线的差值及比率、编译契约与原始反汇编路径。零分母倍率为 UNAVAILABLE。a1-independent-decode.json 和 a1-review.json 为独立解码证据。",
        f"本轮重复提取和封存核验 H={data['H_seconds']:.3f} s。该数不含另外的人工审查和独立解码。",
    ]
    (folder / "gate-m4-a1.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
