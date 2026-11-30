"""Persistent, JSON-native M3 state. One journal row commits one completed round."""
import copy
import hashlib
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


@dataclass
class SearchNode:
    node_id: str
    parent_id: str | None
    depth: int
    workload_key: str
    raw_schedule: list
    active_schedule: list
    iterator_lineage: dict
    computation_scope: dict
    parameter_instance: dict
    skeleton_key: str
    canonical_skeleton: list = field(default_factory=list)
    m4_evidence: dict | None = None
    action_history: list = field(default_factory=list)
    tried_actions: list = field(default_factory=list)
    artifact_key: str | None = None
    measurement_key: str | None = None
    legality_status: str = "ROOT"
    validation_status: str = "UNTESTED"
    measurement_ref: str | None = None
    validation_ref: str | None = None
    measurement_status: str | None = None
    paired_blocks: list = field(default_factory=list)
    noise_flagged: bool | None = None
    reward: float | None = None
    children: list = field(default_factory=list)
    N_expand: int = 0
    Q_stats: dict = field(default_factory=dict)
    status: str = "EXPANDABLE"
    preconditions: dict = field(default_factory=dict)
    m4_feedback: str = ""
    m4_delivered: bool = False
    bound_actions: list = field(default_factory=list)
    duplicate_hits: int = 0
    consecutive_no_gain: int = 0
    duplicate_artifact: bool = False
    execution_contract_fingerprint: str | None = None

    @property
    def temporarily_saturated(self):
        return self.duplicate_hits >= 2 or self.consecutive_no_gain >= 3


@dataclass
class SearchEdge:
    parent_id: str
    child_id: str
    edit_kind: str
    transform: str
    target_computations: list
    stable_iterators: list
    parameter_change: dict
    before_fingerprint: str
    after_fingerprint: str
    legality_status: str
    request_ref: str
    response_ref: str
    edit_ops: list = field(default_factory=list)
    edge_kind: str = "SINGLE_STEP"
    edit_count: int | None = None
    edit_witnesses: list = field(default_factory=list)


@dataclass
class ExpansionAttempt:
    attempt_id: str
    parent_id: str
    request_ref: str | None = None
    response_ref: str | None = None
    raw_request: object = None
    raw_response: object = None
    proposal: list | None = None
    status: str = "STARTED"
    stages: dict = field(default_factory=dict)
    blacklist: dict | None = None
    ledger_delta: dict = field(default_factory=dict)
    ledger_after: dict = field(default_factory=dict)
    cache_source: str | None = None
    child_id: str | None = None
    m4_evidence_delivered: bool = False


@dataclass
class SkeletonStats:
    """Count outgoing attempts and unique fresh evaluations. Include incoming incumbents in best_reward."""
    expansions: int = 0
    valid_evals: int = 0
    best_reward: float | None = None
    consecutive_no_improve: int = 0
    measurements: list = field(default_factory=list)


@dataclass
class Tree:
    nodes: dict
    edges: list = field(default_factory=list)
    attempts: list = field(default_factory=list)
    global_best: dict | None = None
    prefix_environment: dict = field(default_factory=dict)
    skeleton_stats: dict = field(default_factory=dict)

    artifact_hits: dict[str, int] = field(default_factory=dict)

    @classmethod
    def rooted(cls, root):
        if root.parent_id is not None or root.depth != 0:
            raise ValueError("invalid root")
        return cls({root.node_id: copy.deepcopy(root)}, artifact_hits={root.artifact_key: 1} if root.artifact_key else {})

    @classmethod
    def from_dict(cls, data):
        return cls({k: SearchNode(**v) for k, v in data["nodes"].items()},
                   [SearchEdge(**v) for v in data["edges"]],
                   [ExpansionAttempt(**v) for v in data["attempts"]], data["global_best"],
                   data.get("prefix_environment", {}))

    def ancestors(self, node):
        while node is not None:
            yield node
            node = self.nodes[node.parent_id] if node.parent_id is not None else None


def checkpoint(directory, snapshot):
    """Atomic single-writer journal and derived latest checkpoint; ignore torn last rows."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    payload = canonical(snapshot)
    row = canonical({"sha256": fingerprint(snapshot), "snapshot": snapshot}).encode() + b"\n"
    journal = directory / "history.jsonl"
    with journal.open("a+b") as out:
        out.seek(0)
        lines = out.readlines()
        if lines and not lines[-1].endswith(b"\n"):
            out.truncate(sum(map(len, lines[:-1])))
        out.seek(0, 2)
        start = out.tell()
        try:
            out.write(row)
            out.flush()
            os.fsync(out.fileno())
        except OSError:
            out.seek(start)
            out.truncate()
            out.flush()
            raise
    tmp = directory / "state.json.tmp"
    with tmp.open("w", encoding="utf-8") as out:
        out.write(payload + "\n")
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp, directory / "state.json")
    if hasattr(os, "O_DIRECTORY"):
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def recover(directory):
    directory = Path(directory)
    journal = directory / "history.jsonl"
    if journal.exists():
        with journal.open("rb") as source:
            latest = None
            for line in source:
                if not line.endswith(b"\n"):
                    break
                record = json.loads(line)
                latest = record["snapshot"]
                if fingerprint(latest) != record["sha256"]:
                    raise ValueError("corrupt M3 journal")
            if latest is not None:
                return latest
    return json.loads((directory / "state.json").read_text(encoding="utf-8"))

