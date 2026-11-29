"""Read only the existing V-G/native receipts. No schedule or compiler imports."""
from dataclasses import asdict, dataclass, replace
import json
import re
from typing import Any, Literal, Mapping, Protocol, Sequence


class BindingFailure(Protocol):
    outcome: str
    state: Mapping[str, Any]
    steps: Sequence[Mapping[str, Any]]
    calls: Sequence[Mapping[str, Any]]


def error_receipt(error: BindingFailure) -> dict[str, Any]:
    return dict(record=dict(outcome=error.outcome), bindings=error.steps,
                prefix_calls=error.calls, feedback=str(error))


def consistent_rebind_state(state, steps, native_results):
    """A rebind failure leaves the last accepted tree intact."""
    if (not isinstance(state, dict) or not isinstance(steps, list)
            or not isinstance(native_results, list) or any(value is not True for value in native_results)):
        return False
    if not steps:
        return True

    # JSON snapshots distinguish a Boolean bound from the integers 0 and 1.
    def same_snapshot(left, right):
        return isinstance(right, dict) and json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)

    if not isinstance(steps[-1], dict) or not same_snapshot(state, steps[-1].get("before")):
        return False
    for step, following in zip(steps, steps[1:]):
        if not isinstance(step, dict) or not isinstance(following, dict):
            return False
        after = step.get("after")
        if not isinstance(after, dict) or not after or not same_snapshot(after, following.get("before")):
            return False
    return True


def binding_result_receipt(result, proposal, rendered):
    """Normalize a frozen VG BindingError captured at the bind boundary."""
    outcome = result.get("outcome")
    if outcome not in ("illegal", "rebind_required") or result.get("status") != outcome:
        return None
    if (result.get("proposal") != "+".join(proposal)
            or not isinstance(result.get("state"), dict) or not result.get("reason")):
        return None
    steps, calls = result.get("steps"), result.get("calls")
    if (not isinstance(steps, list) or (not steps and outcome == "illegal") or len(steps) > len(proposal)
            or not isinstance(calls, list) or not all(isinstance(c, dict) for c in calls)):
        return None
    for n, step in enumerate(steps, 1):
        if (not isinstance(step, dict) or type(step.get("step")) is not int
                or step["step"] != n or step.get("action") != rendered[n - 1]):
            return None
    if (type(result.get("failed_action")) is not int or result["failed_action"] != len(steps)
            or result.get("completed_prefix") != rendered[:max(0, len(steps) - 1)]
            or not isinstance(result.get("native_results"), list)
            or len(result["native_results"]) != len(calls)
            or any(a is not c.get("legality") for a, c in zip(result["native_results"], calls))
            or (steps and (not steps[-1].get("error") or "after" in steps[-1]))):
        return None
    if outcome == "rebind_required" and ((steps and not calls)
            or not consistent_rebind_state(result["state"], steps, result["native_results"])):
        return None
    if outcome == "illegal":
        # VG issues one empty baseline, followed by disjoint per-action calls.
        if (not calls or calls[0].get("operation") != "legality"
                or calls[0].get("schedule") != "" or calls[0].get("legality") is not True):
            return None
        offset = 1
        for step in steps[:-1]:
            indices = step.get("native_call_indices")
            if (not isinstance(indices, list) or not indices
                    or any(type(i) is not int for i in indices)
                    or indices != list(range(offset, offset + len(indices)))
                    or indices[-1] >= len(calls) or not step.get("canonical_prefix")
                    or "after" not in step or "error" in step):
                return None
            prior = calls[offset:indices[-1] + 1]
            if (any(c.get("legality") is False for c in prior)
                    or not any(c.get("schedule") == step["canonical_prefix"]
                               and c.get("legality") is True for c in prior)):
                return None
            offset += len(indices)
        tail = calls[offset:]
        if not tail:
            return None
        negative = tail[-1]
        prefix = negative.get("schedule")
        if (negative.get("legality") is not False or not isinstance(prefix, str)
                or not prefix.strip() or negative.get("operation") not in
                ("legality", "materialized_parallel_legality")
                or any(c.get("legality") is False for c in tail[:-1])
                or any(c.get("schedule") == prefix for c in calls[:offset])):
            return None
    return dict(record=dict(outcome=outcome, proposal=result["proposal"]),
                bindings=steps, prefix_calls=calls, feedback=result["reason"])


@dataclass(frozen=True)
class ScopeConflict:
    step: int | None = None
    comp_id: str | None = None
    computation: str | None = None
    requested: str | None = None
    valid_levels: tuple[int, ...] | None = None
    nonshared: bool = False


ScopeDiagnosis = ScopeConflict | Literal["UNKNOWN_BINDING_FAILURE", "RECEIPT_REJECTED"] | None


class VGScopeConflictAdapter:
    @staticmethod
    def from_error(error: BindingFailure) -> ScopeDiagnosis:
        return VGScopeConflictAdapter.from_receipt(error_receipt(error))

    @staticmethod
    def from_receipt(row: Mapping[str, Any]) -> ScopeDiagnosis:
        if row.get("record", row).get("outcome") != "rebind_required":
            return None
        calls = row.get("prefix_calls")
        if not isinstance(calls, list) or any(not isinstance(c, Mapping) or c.get("legality") is not True for c in calls):
            return "RECEIPT_REJECTED"
        steps = row.get("bindings") or []
        if not steps:
            return "UNKNOWN_BINDING_FAILURE"
        if not calls:
            return "RECEIPT_REJECTED"
        last = steps[-1]
        step = last.get("step")
        error = last.get("error", "")
        match = re.fullmatch(r"ValueError: (\w+)/(\w+) cannot bind (L-?\d+|@[\w.]+) unambiguously", error)
        if match:
            cid, name, ref = match.groups()
            spec = last.get("before", {}).get(cid, {}).get(name, {})
            levels = spec.get("levels")
            known = isinstance(levels, list) and not spec.get("uncertainty")
            return ScopeConflict(step, cid, name, ref,
                                 tuple(n["level"] for n in levels) if known else None)
        match = re.fullmatch(r"ValueError: computations in (\w+) no longer share the requested iterator", error)
        if match:
            return ScopeConflict(step, match[1], nonshared=True)
        match = re.fullmatch(
            r"ValueError: (\w+)/(\w+): (L-?\d+|@[\w.]+) resolves to materialized L(\d+) "
            r"\((\w+), native schedule L(\d+)\); the current TiraLib action would address a different coordinate",
            error,
        )
        if match:
            cid, name, requested, physical, axis, native = match.groups()
            levels = last.get("before", {}).get(cid, {}).get(name, {}).get("levels", [])
            index = int(physical)
            if index < len(levels):
                node = levels[index]
                refs = {f"L{index}", "@" + node.get("role", "")}
                if index == len(levels) - 1:
                    refs.add("L-1")
                if (requested in refs and index != int(native) and node.get("level") == index
                        and node.get("schedule_level") == int(native) and node.get("ast_name") == axis):
                    return ScopeConflict(step, cid, name, requested)
        return "UNKNOWN_BINDING_FAILURE"


@dataclass(frozen=True)
class LegalityFailure:
    step: int | None = None
    canonical_prefix: str | None = None
    repeat: bool = False
    first_occurrence: str | None = None
    extra_s: int = 0
    extra_h: float = 0.0
    illegal_in_isolation: tuple[str, ...] = ()
    all_legal_in_isolation: bool = False


@dataclass(frozen=True)
class DiagnosticCheck:
    """An independently accounted extra native invocation, including failed calls."""
    seconds: float

    def __post_init__(self) -> None:
        from math import isfinite
        if not isfinite(self.seconds) or self.seconds < 0:
            raise ValueError("expected finite nonnegative wall seconds")


class LegalityAdapter:
    @staticmethod
    def from_localizer(hint: str) -> LegalityFailure | None:
        """Decode the frozen helper's complete return string for an illegal schedule."""
        if hint == " Each transformation is legal alone; the combination is the problem.":
            return LegalityFailure(all_legal_in_isolation=True)
        match = re.fullmatch(r' Illegal on their own: ("[^"\r\n]+"(?:, "[^"\r\n]+")*)\.', hint)
        if match:
            return LegalityFailure(illegal_in_isolation=tuple(re.findall(r'"([^"]+)"', match[1])))
        return None

    @staticmethod
    def with_extra_receipts(failure: LegalityFailure, checks: Sequence[DiagnosticCheck]) -> LegalityFailure:
        """Consume existing receipts from an optional offline diagnostic, never run checks."""
        return replace(failure, extra_s=len(checks), extra_h=sum(check.seconds for check in checks))

    @staticmethod
    def from_error(error: BindingFailure) -> LegalityFailure | None:
        return LegalityAdapter.from_receipt(error_receipt(error))

    @staticmethod
    def from_receipt(row: Mapping[str, Any]) -> LegalityFailure | None:
        if row.get("record", row).get("outcome") != "illegal":
            return None
        steps = row.get("bindings", [])
        calls = row.get("prefix_calls", [])
        if not steps or not calls or not steps[-1].get("error"):
            return LegalityFailure()
        if [t.get("step") for t in steps] != list(range(1, len(steps) + 1)):
            return LegalityFailure()
        if not all(t.get("canonical_prefix") and t.get("native_call_indices") for t in steps[:-1]):
            return LegalityFailure()
        end = max((i for t in steps[:-1] for i in t["native_call_indices"]), default=-1)
        for call in calls[end + 1:]:
            if call.get("legality") is False and call.get("schedule") and call.get("operation") in (
                    "legality", "materialized_parallel_legality"):
                return LegalityFailure(steps[-1]["step"], call["schedule"])
        return LegalityFailure()


@dataclass(frozen=True)
class PrefixContext:
    run: str
    workload: str
    source: str
    compiler: str
    target: str
    scope: str


class IllegalPrefixMemory:
    def __init__(self) -> None:
        self._first: dict[tuple[PrefixContext, str, str], str] = {}

    def to_rows(self):
        return [dict(context=asdict(context), prefix=prefix, category=category, first=first)
                for (context, prefix, category), first in self._first.items()]

    @classmethod
    def from_rows(cls, rows):
        obj = cls()
        for row in rows:
            key = (PrefixContext(**row["context"]), row["prefix"], row["category"])
            obj._first[key] = row["first"]
        return obj

    def observe(self, context: PrefixContext, failure: LegalityFailure,
                occurrence: str, category: str = "native_illegal") -> LegalityFailure:
        complete = all(isinstance(v, str) and v.strip() and v.upper() not in {"UNKNOWN", "UNAVAILABLE", "NONE"}
                       for v in vars(context).values())
        if not failure.canonical_prefix or not complete or not occurrence or not category:
            return failure
        key = (context, failure.canonical_prefix, category)
        first = self._first.setdefault(key, occurrence)
        return replace(failure, first_occurrence=first, repeat=first != occurrence)
