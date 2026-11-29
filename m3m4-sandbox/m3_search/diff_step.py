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


@dataclass(frozen=True)
class MacroDiff:
    kind: str
    edits: tuple[Edit, ...]
    reason: str | None = None


def macro_diff(parent, proposal):
    """Minimum unit-cost edits at evolving indices; ties prefer replace, delete, add."""
    if parent is None:
        return MacroDiff("NON_COMPOSABLE", (), "UNKNOWN_PARENT")
    if (not isinstance(parent, (list, tuple)) or not isinstance(proposal, (list, tuple))
            or not all(isinstance(x, str) for seq in (parent, proposal) for x in seq)):
        return MacroDiff("NON_COMPOSABLE", (), "INVALID_SEQUENCE")
    try:
        left, right = tuple(map(action_parts, parent)), tuple(map(action_parts, proposal))
    except ValueError:
        return MacroDiff("NON_COMPOSABLE", (), "INVALID_ACTION")
    n, m = len(left), len(right)
    costs = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n or j == m:
                costs[i][j] = n - i + m - j
            elif left[i] == right[j]:
                costs[i][j] = costs[i + 1][j + 1]
            else:
                costs[i][j] = 1 + min(costs[i + 1][j + 1], costs[i + 1][j], costs[i][j + 1])
    edits = []
    i = j = 0
    while i < n or j < m:
        if i < n and j < m and left[i] == right[j]:
            i += 1
            j += 1
        elif i < n and j < m and costs[i][j] == 1 + costs[i + 1][j + 1]:
            kind = diff_step([parent[i]], [proposal[j]]).kind
            edits.append(Edit(kind, j, parent[i], proposal[j]))
            i += 1
            j += 1
        elif i < n and costs[i][j] == 1 + costs[i + 1][j]:
            edits.append(Edit("DELETE", j, before=parent[i]))
            i += 1
        else:
            edits.append(Edit("ADD", j, after=proposal[j]))
            j += 1
    if not edits:
        return MacroDiff("NO_OP", (), "UNCHANGED_PARSED_SCHEDULE")
    return MacroDiff("SINGLE_STEP" if len(edits) == 1 else "MACRO_STEP", tuple(edits))


def replay(parent, edits):
    """Apply each edit after checking its original action against the current schedule."""
    actions = list(parent)
    for item in edits:
        edit = Edit(**item) if isinstance(item, dict) else item
        i = edit.index
        if not edit.single or type(i) is not int or not 0 <= i <= len(actions):
            raise ValueError("invalid edit or index")
        if edit.kind != "ADD":
            if i == len(actions) or action_parts(actions[i]) != action_parts(edit.before):
                raise ValueError("edit precondition mismatch")
        if edit.kind != "DELETE":
            action_parts(edit.after)
        if edit.kind == "ADD":
            actions.insert(i, edit.after)
        elif edit.kind == "DELETE":
            actions.pop(i)
        else:
            actions[i] = edit.after
    return actions
