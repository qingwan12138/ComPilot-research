"""Append at most three whole fact groups to the existing B-prime slot."""
from dataclasses import dataclass
from typing import Any, Callable, Iterator, Mapping
from .frontend_diag import ScopeConflict, LegalityFailure


@dataclass(frozen=True)
class CodegenEvent:
    identity: str
    simd: tuple[tuple[str, int], ...]
    stack: tuple[tuple[str, int], ...]
    parallel: str | None
    remark: Mapping[str, Any] | None

    @classmethod
    def from_record(cls, record: Mapping[str, Any], remark: Mapping[str, Any] | None = None) -> "CodegenEvent":
        def metrics(names: tuple[str, ...]) -> tuple[tuple[str, int], ...]:
            if record.get("COMPARABILITY") != "COMPARABLE":
                return ()
            return tuple((key, record[key + "_DELTA"]) for key in names
                         if type(record.get(key + "_DELTA")) is int)
        return cls(record.get("IDENTITY_STATUS", ""), metrics(("XMM", "YMM", "ZMM")),
                   metrics(("STACK_FRAME_BYTES", "STACK_MEMORY_OP_COUNT")),
                   record.get("PARALLEL_CODEGEN"), remark)


def _remark_fact(event: CodegenEvent) -> Iterator[str]:
    if event.remark and event.remark.get("scope") in {"KERNEL", "COMPUTATION", "LOOP"}:
        r = event.remark
        if r.get("kind") in {"PASSED", "MISSED", "ANALYSIS"}:
            subject = r.get("loop") or r.get("computation") or ""
            reason = " ".join(str(r.get("reason") or "").split())
            base = f"LLVM vectorization {r['kind'].lower()} ({r['scope'].lower()} {subject}".rstrip() + ")"
            yield base + (": " + reason if reason else ".")


def _facts(event: ScopeConflict | LegalityFailure | CodegenEvent | None) -> Iterator[str]:
    if isinstance(event, ScopeConflict):
        if event.nonshared:
            yield f"{event.comp_id} computations do not share the requested iterator."
        elif event.requested:
            yield f"{event.comp_id}/{event.computation} could not bind {event.requested}."
            if event.valid_levels is not None:
                yield "Visible levels: " + (", ".join(f"L{i}" for i in event.valid_levels) or "none") + "."
        elif event.step:
            yield f"Binding failed at step {event.step}."
    elif isinstance(event, LegalityFailure):
        for action in event.illegal_in_isolation:
            yield f"Illegal in isolation: {action}."
        if event.all_legal_in_isolation:
            yield "Each action was legal in isolation."
        if event.repeat:
            yield "REPEAT_ILLEGAL_PREFIX."
        if event.step is not None:
            yield f"FIRST_OBSERVED_ILLEGAL_PREFIX: step {event.step}."
        else:
            yield "Native legality rejected the schedule."
    elif isinstance(event, CodegenEvent):
        labels = {"SO_IDENTICAL_TO_BASELINE": "Shared object identical to baseline.",
                  "KERNEL_IDENTICAL_TO_BASELINE": "Kernel code identical to baseline.",
                  "IDENTICAL_TO_PRIOR_CANDIDATE": "Code identical to a prior candidate.",
                  "KERNEL_CODE_CHANGED": "Kernel code differs from baseline."}
        if event.identity in {"SO_IDENTICAL_TO_BASELINE", "KERNEL_IDENTICAL_TO_BASELINE"}:
            yield labels[event.identity]
            return
        prior = event.identity == "IDENTICAL_TO_PRIOR_CANDIDATE"
        if prior:
            # Keep the baseline-relative metrics and codegen fact within the same feedback slot.
            label = "Same as prior; Δ vs base."
            if event.parallel == "PARALLEL_REGION_GENERATED":
                label += " Parallel."
            elif event.parallel == "PARALLEL_REGION_NOT_FOUND":
                label += " Parallel not found."
            yield label
        if not prior:
            yield from _remark_fact(event)
        if event.simd:
            yield ("" if prior else "Static SIMD delta: ") + ", ".join(f"{k} {v:+d}" for k,v in event.simd) + "."
        if event.stack:
            labels_stack = dict(STACK_FRAME_BYTES="frame bytes", STACK_MEMORY_OP_COUNT="memory ops")
            if prior:
                labels_stack = dict(STACK_FRAME_BYTES="frame B", STACK_MEMORY_OP_COUNT="stack ops")
            yield ("" if prior else "Static stack delta: ") + ", ".join(f"{labels_stack[k]} {v:+d}" for k,v in event.stack) + "."
        if not prior and event.parallel == "PARALLEL_REGION_GENERATED":
            yield "Parallel region generated."
        if prior:
            yield from _remark_fact(event)
        if event.identity == "KERNEL_CODE_CHANGED":
            yield labels[event.identity]


def append_feedback(original: str, event: ScopeConflict | LegalityFailure | CodegenEvent | None,
                    *, token_count: Callable[[str], int] | None = None) -> str:
    """Count the entire suffix, including separator. UTF-8 byte bound for Qwen byte BPE."""
    count = token_count or (lambda value: len(value.encode("utf-8")))
    suffix = ""
    groups = 0
    for fact in _facts(event):
        proposed = (suffix or "\nCompiler observation:") + "\n" + fact
        if count(proposed) <= 120:
            suffix = proposed
            groups += 1
        if groups == 3:
            break
    return original + suffix
