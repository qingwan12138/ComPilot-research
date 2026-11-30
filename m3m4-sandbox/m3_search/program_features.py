"""Conservative search features from the archived VG annotation and public ID schemas."""
import math
import re

from .diff_step import action_parts


def _unknown():
    return dict(graph_kind="unknown", stage_count=None, statement_count=None, stage_edges=[],
                m4_enabled=False, time_axis=None, paths={}, targets={}, inner_tiles=[])


def _projection(row):
    """Recover a simple write projection in original domain order, including ISL aliases."""
    match = re.fullmatch(r"\s*\{\s*(\w+)\[([^\]]*)\]\s*->\s*(\w+)\[([^\]]*)\]\s*\}\s*",
                         row["write_access_relation"])
    if not match:
        return None
    _, domain, _, output = match.groups()
    axes = [x.strip() for x in domain.split(",")]
    if len(axes) != len(row["iterators"]) or len(set(axes)) != len(axes):
        return None
    result = []
    for term in output.split(","):
        term = term.split("=")[-1].strip()
        if term not in axes:
            return None
        result.append(axes.index(term))
    return result


def _carried(row, writers):
    # A unique writer repeatedly updates the exact same element across root iterations.
    # All interior coordinates occur in its write, ruling out an inner reduction axis.
    axes = _projection(row)
    width = len(row["iterators"])
    if (len(writers[row["write_buffer_id"]]) != 1 or axes is None
            or sorted(axes) != list(range(1, width))):
        return False
    matrix = [[int(axis == j) for j in range(width)] + [0] for axis in axes]
    def access(node):
        if node.get("expr_type") != "access":
            return None
        identity = int(node["buffer_id"]), node["access_matrix"]
        if not any((a["buffer_id"], a.get("access_matrix")) == identity for a in row["accesses"]):
            return None
        return identity

    expr = row.get("simplified_expression_representation", {})
    if expr.get("expr_type") not in {"add", "sub"} or len(expr.get("children", [])) != 2:
        return False
    prior, delta = expr["children"]
    if access(prior) != (row["write_buffer_id"], matrix):
        return False
    # Recognize a nonzero scaled finite difference in a second, updated field.
    # Bare self-reads, constants, cancellations of identical loads and overwrites
    # alone do not establish a recurrent stencil.
    if delta.get("expr_type") == "mul":
        operands = delta.get("children", [])
        if len(operands) != 2:
            return False
        values = [n for n in operands if n.get("expr_type") == "val"]
        if len(values) != 1:
            return False
        scale = float(values[0]["str"])
        if not math.isfinite(scale) or scale == 0:
            return False
        delta = next(n for n in operands if n is not values[0])
    if delta.get("expr_type") != "sub" or len(delta.get("children", [])) != 2:
        return False
    a, b = (access(n) for n in delta["children"])
    if not a or not b or a[0] != b[0] or a[0] not in writers or a[0] == row["write_buffer_id"]:
        return False
    left, right = a[1], b[1]
    return (len(left) == len(right) > 0 and left != right and
            all(len(x) == len(y) == width + 1 and x[0] == 0 and x[:-1] == y[:-1]
                for x, y in zip(left, right)))


def _reachable(start, edges):
    reached = {start}
    while True:
        updated = reached | {b for a, b in edges if a in reached}
        if reached == updated:
            return reached
        reached = updated


def _features(program):
    annotations, targets = program["annotations"], program["ids"]
    rows, loops = annotations["computations"], annotations["iterators"]
    buffers = {v["buffer_id"]: v["argtype"] for v in annotations["buffers"]["buffers_info"].values()}
    if not isinstance(targets, dict) or not all(isinstance(g, list) and g for g in targets.values()):
        return _unknown()
    members = [name for group in targets.values() for name in group]
    if sorted(members) != sorted(rows) or not rows:
        return _unknown()
    paths, writers, reads = {}, {}, {}
    order = {name: row['absolute_order'] for name, row in rows.items()}
    if not all(type(i) is int for i in order.values()) or len(set(order.values())) != len(rows):
        return _unknown()
    for name, row in rows.items():
        path = row["iterators"]
        if (not isinstance(path, list) or not path or len(set(path)) != len(path)
                or not isinstance(row["accesses"], list)):
            return _unknown()
        for parent, axis in zip([None] + path, path):
            if loops[axis]["parent_iterator"] != parent:
                return _unknown()
        write = row["write_buffer_id"]
        reads[name] = {a["buffer_id"] for a in row["accesses"]}
        if buffers[write] not in {"temporary", "output"} or not reads[name] <= buffers.keys():
            return _unknown()
        writers.setdefault(write, []).append(name)
        paths[name] = list(path)
    f = _unknown()
    f.update(paths=paths, targets=targets, statement_count=len(rows))
    # Collapse same-buffer initialization/update into one storage stage. Cross-buffer
    # edges record possible RAW flow; element-wise dependence remains native's job.
    edges = {(src, row["write_buffer_id"]) for name, row in rows.items()
             for src in reads[name] if src in writers and src != row["write_buffer_id"]}
    f["stage_edges"] = [list(pair) for pair in sorted(edges)]
    roots = {p[0] for p in paths.values()}
    if len(roots) == 1 and len(edges) >= 2 and all(len(p) >= 2 for p in paths.values()):
        root, = roots
        if (all(_reachable(src, edges) == set(writers) for src in writers)
                and int(loops[root]["upper_bound"]) - int(loops[root]["lower_bound"]) > 1
                and any(_carried(row, writers) for row in rows.values())):
            tiles = []
            for target, group in targets.items():
                if len(group) != 1:
                    continue
                path = paths[group[0]]
                if len(path) >= 3 and all(p[1] != path[1] for n,p in paths.items() if n != group[0]):
                    tiles.append(dict(target=target, axes=path[1:3]))
            f.update(graph_kind="temporal", stage_count=len(writers), time_axis=root, inner_tiles=tiles)
            return f
    if len(writers) == 1 and len(roots) == 1:
        f.update(graph_kind="single_stage", stage_count=1)
        return f
    if not edges:
        return f
    # Recognize only a connected, ordered pipeline. Its intermediate buffers must
    # be private temporaries with completed writes in a distinct root loop nest.
    for name, row in rows.items():
        if any(buffers[b] == "temporary" and b not in writers for b in reads[name]):
            return f
        for src in (reads[name] & writers.keys()) - {row["write_buffer_id"]}:
            if (buffers[src] != "temporary" or any(order[p] >= min(order[n] for n in writers[row["write_buffer_id"]])
                    or paths[p][0] == paths[name][0] for p in writers[src])):
                return f
    stage_roots = [{paths[n][0] for n in group} for group in writers.values()]
    if any(len(r) != 1 for r in stage_roots) or len(roots) != len(writers):
        return f
    reached = {next(iter(writers))}
    for _ in writers:
        reached |= {b for a,b in edges if a in reached} | {a for a,b in edges if b in reached}
    if reached == set(writers):
        f.update(graph_kind="producer_dag", stage_count=len(writers), m4_enabled=True)
    return f


def extract_program_features(program):
    """Pass json.load(program_json) or {'annotations': native.annotations, 'ids': public_ids}."""
    try:
        return _features(program)
    except (KeyError, ValueError, TypeError, AttributeError):
        return _unknown()


def temporal_macro_hint(features):
    """Examples use original stable roles and distinct sibling branches, subject to binding."""
    axis = features.get("time_axis")
    if not axis:
        return ""
    examples = [f"{item['target']}.Tile2D(@{item['axes'][0]},@{item['axes'][1]},16,16)"
                for item in features["inner_tiles"][:3]]
    advice = (f"Keep the shared recurrent @{axis} loop sequential. Use current bound roles "
              "for edits and return the complete schedule. Native checks decide legality.")
    if len(examples) < 2:
        return advice
    return advice + " Example complete schedule from the unscheduled root only:\n" + "+".join(examples)


def temporal_proposal_violation(features, proposal):
    """Track original L0 through proven inner-only operations; never edit the proposal."""
    axis = features.get("time_axis")
    if not axis or not isinstance(proposal, (tuple, list)):
        return None
    for action in proposal:
        try:
            target, op, args = action_parts(action)
        except (TypeError, ValueError, AttributeError):
            return None
        if target not in features["targets"]:
            return None
        if op == "Parallelize":
            if args in {("L0",), ("@" + axis,)}:
                return "TEMPORAL_OUTER_PARALLEL"
            continue
        arities = {"Interchange": 2, "Tile2D": 2, "Tile3D": 3, "Unroll": 1}
        count = arities.get(op)
        if count is None or len(args) < count:
            return None
        for ref in args[:count]:
            if re.fullmatch(r"L[1-9][0-9]*", ref):
                continue
            if ref.startswith("@") and ref[1:] in features["paths"][features["targets"][target][0]][1:]:
                continue
            return None
    return None


def temporal_parallel_violation(features, bound):
    """Inspect validated complete witness rows. Unknown or mixed transformed axes remain native."""
    axis = features.get("time_axis")
    if not axis:
        return None
    for row in bound["skeleton_witness"]["actions"]:
        if row["op"] == "Parallelize":
            for iterator in row["iterators"]:
                comp, _, role = iterator.partition("/")
                if comp in features["paths"] and re.fullmatch(re.escape(axis) + r"(?:\.(?:outer|inner))*", role):
                    return "TEMPORAL_OUTER_PARALLEL"
    return None
