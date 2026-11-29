"""Offline LLVM diagnostic parsing. Source maps must be verified for the same build."""
import re
from typing import Any
from collections.abc import Iterable, Mapping

import yaml


class RecordLoader(yaml.SafeLoader):
    pass


def _document(loader: RecordLoader, tag: str, node: yaml.Node) -> dict[str, Any]:
    if not isinstance(node, yaml.MappingNode):
        return {}
    return {**loader.construct_mapping(node, deep=True), "_kind": tag}


RecordLoader.add_multi_constructor("!", _document)
VECTOR = re.compile(r"vector|interleav|\bSLP\b", re.I)
TEXT = re.compile(r"^(?:(?P<file>.+?):(?P<line>\d+):(?P<column>\d+):\s*)?remark:\s*(?P<body>.*)$")
INNER_LOC = re.compile(r"^(.+?):(\d+):(\d+):\s*(.*)$")
FLAG = re.compile(r"\s*\[-Rpass(?P<kind>-missed|-analysis)?=(?P<pass>[^]]+)\]\s*$")


Record = dict[str, Any]
SourceMap = Mapping[tuple[str, int, int], Mapping[str, str]]


def parse_yaml(text: str) -> list[Record]:
    records = []
    # LLVM records are independent documents. A truncated document should not mask its neighbors.
    for document in re.split(r"(?m)(?=^---(?:[ \\t]|$))", text):
        try:
            doc = yaml.load(document, Loader=RecordLoader)
        except (yaml.YAMLError, ValueError, TypeError):
            continue
        if not isinstance(doc, dict) or not isinstance(doc.get("Pass"), str) or not VECTOR.search(doc["Pass"]):
            continue
        kind = doc.get("_kind")
        if kind not in ("Passed", "Missed", "Analysis", "AnalysisFPCommute", "AnalysisAliasing"):
            continue
        args = doc.get("Args")
        reason = "".join(str(value) for arg in args if isinstance(arg, dict)
                         for key, value in arg.items() if key != "DebugLoc"
                         and isinstance(value, (str, int, float))) if isinstance(args, list) else ""
        location = doc.get("DebugLoc")
        if not isinstance(location, dict) or not isinstance(location.get("File"), str):
            location = {}
        elif not all(isinstance(location.get(k), int) for k in ("Line", "Column")):
            location = {}
        function = doc.get("Function")
        records.append(dict(kind=kind.upper() if kind in ("Passed", "Missed") else "ANALYSIS",
                            function=function if isinstance(function, str) else None, location=location,
                            reason=reason, name=doc.get("Name"), llvm_pass=doc["Pass"]))
    return records


def parse_text(text: str) -> list[Record]:
    records = []
    for line in text.splitlines():
        match = TEXT.match(line.strip())
        if not match:
            continue
        filename, lineno, column, reason = match.groups()
        inner = INNER_LOC.match(reason)
        if inner and not filename:
            filename, lineno, column, reason = inner.groups()
        flag = FLAG.search(reason)
        if not VECTOR.search(flag["pass"] if flag else reason):
            continue
        kind = "UNKNOWN"
        if flag:
            kind = {None: "PASSED", "-missed": "MISSED", "-analysis": "ANALYSIS"}[flag["kind"]]
            reason = reason[:flag.start()]
        loc = dict(File=filename, Line=int(lineno), Column=int(column)) if filename else {}
        records.append(dict(kind=kind, function=None, location=loc, reason=reason, name=None,
                            llvm_pass=flag["pass"] if flag else None))
    return records


def map_remarks(records: Iterable[Record], target: str, source_map: SourceMap | None = None) -> list[Record]:
    """Exact (file,line,column) -> {function, computation?, loop?}; omit ambiguous keys."""
    mapped = []
    for rec in records:
        loc = rec["location"]
        key = (loc.get("File"), loc.get("Line"), loc.get("Column"))
        entry = (source_map or {}).get(key, {}) if key[0] and key[1] and key[0] != "<unknown>" else {}
        function = rec["function"]
        level = "UNKNOWN"
        computation = loop = None
        if target and (function == target or (not function and entry.get("function") == target)):
            level = "KERNEL"
            if entry.get("function") == target:
                computation, loop = entry.get("computation"), entry.get("loop")
                level = "LOOP" if loop else "COMPUTATION" if computation else "KERNEL"
        mapped.append(dict(**rec, scope=level, computation=computation, loop=loop))
    return mapped


def feedback(records: list[Record]) -> Record:
    scoped = [record for record in records if record["scope"] != "UNKNOWN"]
    return dict(LLVM_REMARKS=scoped or "UNAVAILABLE", unassigned_count=len(records)-len(scoped))
