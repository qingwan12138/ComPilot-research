"""Single atomic edit over complete, already-parsed B′ action sequences."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

ACTION = re.compile(r"([A-Za-z_]\w*)\.([A-Za-z_]\w*)\(([^()]*)\)")
PARAMS = {"Tile2D": 2, "Tile3D": 3, "Unroll": 1}


@dataclass(frozen=True)
class Edit:
    kind: str
    index: int | None = None
    before: str | None = None
    after: str | None = None

    @property
    def single(self) -> bool:
        return self.kind in {"ADD", "DELETE", "REPLACE", "PARAMETERS"}


def action_parts(action: str) -> tuple[str, str, tuple[str, ...]]:
    match = ACTION.fullmatch(action.strip())
    if not match:
        raise ValueError(f"Expected one complete parsed DSL action: {action!r}")
    comp, op, raw = match.groups()
    args = tuple(x.strip() for x in raw.split(",")) if raw.strip() else ()
    if any(not arg or not re.fullmatch(r"[-+@.\w]+", arg) for arg in args):
        raise ValueError(f"Invalid argument in {action!r}")
    return comp, op, args


def diff_step(parent: Sequence[str], proposal: Sequence[str]) -> Edit:
    """Compare syntactic edits only. No rewriting, decomposition or native legality inference."""
    if isinstance(parent, str) or isinstance(proposal, str):
        raise TypeError("Pass sequences of whole, parsed actions, not joined schedule text")
    left = tuple(map(action_parts, parent))
    right = tuple(map(action_parts, proposal))
    n = next((i for i, pair in enumerate(zip(left, right)) if pair[0] != pair[1]),
             min(len(left), len(right)))
    if left == right:
        return Edit("NO_CHANGE")
    if len(left) + 1 == len(right) and left[n:] == right[n + 1:]:
        return Edit("ADD", n, after=proposal[n])
    if len(right) + 1 == len(left) and left[n + 1:] == right[n:]:
        return Edit("DELETE", n, before=parent[n])
    if len(left) == len(right) and left[n + 1:] == right[n + 1:]:
        a, b = left[n], right[n]
        k = PARAMS.get(a[1], 0)
        only_params = (k > 0 and a[:2] == b[:2] and len(a[2]) == len(b[2]) >= k
                       and a[2][:-k] == b[2][:-k]
                       and all(x.isdecimal() for x in (*a[2][-k:], *b[2][-k:])))
        return Edit("PARAMETERS" if only_params else "REPLACE", n, parent[n], proposal[n])
    return Edit("NON_SINGLE_STEP_PROPOSAL")
