# Gate M4-A1 · 封存产物静态验真

已核对 1477 项封存 SHA-256。10 份不同 ELF 的独立双提取一致。Capstone 和 ELF 节内偏移核验覆盖 19 个函数实例。S=B=V=E=0。

| run / 对象 | 入口符号 | 身份 | X/Y/Z | Δ向量 | 向量读/写/算术 | 帧 B / Δ | 栈引用 / Δ | 并行调用点 |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 3mm-MEDIUM-s11/base | function_3mm_MEDIUM | SO_IDENTICAL_TO_BASELINE | 3/0/0 | 0 | 0/0/0 | 56 / +0 | 2 / +0 | 0 |
| 3mm-MEDIUM-s11/p017 | function_3mm_MEDIUM | KERNEL_CODE_CHANGED | 10/45/0 | 52 | 26/2/16 | 136 / +80 | 41 / +39 | 3 |
| 3mm-MEDIUM-s11/p033 | function_3mm_MEDIUM | KERNEL_CODE_CHANGED | 0/0/0 | -3 | 0/0/0 | 136 / +80 | 32 / +30 | 3 |
| 3mm-MEDIUM-s11/p040 | function_3mm_MEDIUM | KERNEL_CODE_CHANGED | 0/0/0 | -3 | 0/0/0 | 136 / +80 | 11 / +9 | 3 |
| cholesky-LARGE-s11/base | function_cholesky_LARGE | SO_IDENTICAL_TO_BASELINE | 0/0/0 | 0 | 0/0/0 | 24 / +0 | 0 / +0 | 0 |
| durbin-LARGE-s23/base | function_durbin_LARGE | SO_IDENTICAL_TO_BASELINE | 88/49/0 | 0 | 57/32/20 | 120 / +0 | 21 / +0 | 0 |
| fdtd-2d-MEDIUM-s23/base | function_fdtd_2d_MEDIUM | SO_IDENTICAL_TO_BASELINE | 165/80/0 | 0 | 71/140/34 | 48 / +0 | 2 / +0 | 0 |
| fdtd-2d-MEDIUM-s23/p038 | function_fdtd_2d_MEDIUM | KERNEL_CODE_CHANGED | 163/78/0 | -4 | 70/138/33 | 48 / +0 | 39 / +37 | 0 |
| ludcmp-LARGE-s11/base | function_ludcmp_LARGE | SO_IDENTICAL_TO_BASELINE | 26/40/0 | 0 | 32/0/24 | 72 / +0 | 4 / +0 | 0 |
| ludcmp-MEDIUM-s23/base | function_ludcmp_MEDIUM | SO_IDENTICAL_TO_BASELINE | 26/40/0 | 0 | 32/0/24 | 72 / +0 | 4 / +0 | 0 |

## 人工核查

- 3mm 未调度入口开头有七次 push，最大显式深度 56 B。三个 vxorpd 为 packed 指令；其中使用 XMM 清零的指令也按编码计数，不能据此断言循环自动向量化。vmovsd、vmulsd、vaddsd 单列为标量。
- p017 入口有三处 halide_do_par_for 调用。入口之外，三个目标专属 outlined worker 通过 GOT 重定位定位。入口六次 push 加 sub rsp,0x58 得 136 B。独立解码数出入口 11 处和首个 worker 30 处显式 RSP 内存引用，合计 41。
- fdtd-2d 的两份机器代码帧深均为 48 B，p038 显式栈内存指令由 2 增至 39。cholesky 的三个 push 构成 24 B 固定帧，其显式栈内存指令为 0。durbin 的六次 push 加 0x48 得 120 B，两个 ludcmp 入口的六次 push 加 0x18 得 72 B。
- 两套解码器独立核对目标字节、寄存器宽度、读、写、算术分类和显式栈引用。Capstone 侧只对本面板实际出现的助记符作逐项审查，未识别的助记符会中止审查。面板专用预期值仅在审查脚本中，提取器无算子分支。

## 范围与原始记录

栈帧为目标范围内单个函数最大显式栈深，含保存寄存器；不累加各线程栈、调用者返回地址或 ABI red zone。栈引用仅计显式寻址，排除 lea、nop 和隐式 push/pop。SPILL_STATUS 全部 UNKNOWN。向量宽度按指令最宽寄存器计一次。动作类向量加载/存储与算术分栏，带内存操作数的算术只计算术。
每个 run 的基线来自其 confirmation/times.jsonl。3mm 的基线已从 Top-3 淘汰，以冻结验证目录中与该 run 原始 SHA-256 完全一致的 ELF 字节补足；其余基线均来自封存对象库。未保留的历史候选仅登记 SHA，不推断代码内容。
a1.json 为完整机器结果，含每项 SHA、KernelCodeKey、逐函数证据、相对基线的差值及比率、编译契约与原始反汇编路径。零分母倍率为 UNAVAILABLE。a1-independent-decode.json 和 a1-review.json 为独立解码证据。
本轮重复提取和封存核验 H=1.065 s。该数不含另外的人工审查和独立解码。
