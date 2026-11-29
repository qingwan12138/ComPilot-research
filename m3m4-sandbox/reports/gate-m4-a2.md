# Gate M4-A2 · Real backend diagnostics

**Disposition: raw export verified, attributable E4 unavailable.** The two archived AOT generator executables called Tiramisu codegen and produced their normal MEDIUM objects in fresh scratch directories. Both hashes agree with the frozen unobserved objects. E1–E3 remain available independently; online E4 defaults to UNAVAILABLE.

| Generator | Fresh vector remarks | LOOP | COMPUTATION | KERNEL | UNKNOWN | Compiler wall seconds |
|---|---:|---:|---:|---:|---:|---:|
| gemm | 643 | 0 | 0 | 0 | 643 | 1.5084 |
| jacobi2d | 644 | 0 | 0 | 0 | 644 | 1.3551 |

## Chain and evidence

The generator sources in analyses/P0/native-current/{gemm,jacobi2d} initialize their named Tiramisu function, schedule computations and call tiramisu::codegen with a relative object filename. The frozen environment resolves Tiramisu ef8659c and Halide 14.0.0. Halide's embedded LLVM pipeline processes the module for x86-64-linux-avx-large_buffers-sse41. The script sets HL_LLVM_ARGS to the exact pass-remarks flags in a2.json and runs the code generator in scratch, capturing backend stderr. No wrapper or generated kernel is executed. The two fresh stderr files match their archived vector-remarks.log files byte for byte.

Both archived optimized IR files contain 217 function definitions, including the target, its argv/metadata functions and Halide runtime helpers such as halide_default_malloc. Neither contains a DILocation entry. Every fresh vector remark has location <unknown>:0:0 and lacks a function name or pass-kind flag. The wording may convey a reason but does not establish which target function emitted it. No original computation or loop attribution can be established by counting successful vectorizations, inspecting disassembly, or using the program filename. The verified scope covers these two P0 diagnostic builds using the project backend. Frozen P1 .so files alone do not supply original pass diagnostics.

An additional gemm probe supplied -pass-remarks-output=/tmp/m4-work/a2probe/opt.yaml alongside the three working flags. The embedded llc option parser rejected that argument before emitting an object. See a2-yaml-option.stderr. This tests that option on this build. LLVM YAML ingestion is fixture-tested for externally available optimization records. The script does not run opt or clang on the final IR as a substitute.

## Offline cost and reproduction

B = 3 diagnostic generator invocations, comprising 2 completed object builds and 1 rejected option probe. H = 2.9118 seconds of compiler/probe wall time (2.8634 s for the two complete builds plus 0.0484 s for the failed probe). E = 0. V = 0 and S = 0. Hashing, parsing and pytest are outside this compiler wall-time measurement. No M4 online round needs a diagnostic rebuild.

From the sandbox, with TMPDIR=/tmp/m4-work, PYTHONDONTWRITEBYTECODE=1 and PYTHONPATH=/tmp/m4-work/dependencies:$PWD, use /root/miniconda3/bin/python -B scripts/run_gate_m4_a2.py. The script reproduces the option probe and both supported stderr builds. a2.json records this invocation’s totals and the E1–E3 fallback. An earlier development run used a further three invocations (two completed objects and one rejected probe, H = 3.0480 s, E = 0). Reports a2.json and the two raw logs give per-build identifiers and immutable references. The parser uses tagged YAML or text with -Rpass flags; for untagged backend diagnostics it preserves the literal reason and sets kind UNKNOWN. Only exact function identity or an independently verified build-specific source map enables scoped feedback.
