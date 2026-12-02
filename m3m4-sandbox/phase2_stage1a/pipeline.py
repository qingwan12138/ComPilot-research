"""Opt-in A+ proposal evaluation. Legacy A/D/E keep their original entry points."""
from collections.abc import Callable, Collection
from typing import Any

from .cache import Outcome, RunCache
from .lexical import LexicalResult, parse_reply


def evaluate_proposal(cache: RunCache, raw_response: str, *, source: str, parent: Any,
                      computation_ids: Collection[str], finish_reason: str, bind_build: Callable,
                      verify: Callable, measure: Callable) -> tuple[LexicalResult, Outcome | None]:
    """Evaluate a frozen-protocol reply; retain raw evidence even when parsing fails.

    The binding callback receives the selected parent and the full proposed Schedule.
    It must reject illegal or unbound schedules before any build. A Build may carry
    the binder receipt for independent classification with lexical.receipt_stages().
    A cache hit carries its original evidence and the caller's current parent.
    """
    parsed = parse_reply(raw_response, enabled=True, finish_reason=finish_reason,
                         computation_ids=computation_ids)
    if parsed.proposal.decision == 'STOP':
        return parsed, None
    actions = [action.render() for action in parsed.proposal.actions]
    outcome = cache.attempt(source, parent, actions, lambda: bind_build(parent, parsed.proposal),
                            verify, measure)
    return parsed, outcome
