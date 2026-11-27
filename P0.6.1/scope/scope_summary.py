"""Describe ownership in a fresh TiraLib tree using the IDs displayed in the loop nest."""


def scope_prompt(tree, ids):
    owner = {}
    for cid, computations in ids.items():
        for name in computations:
            if name in owner:
                raise ValueError(f"Duplicate computation {name}")
            owner[name] = cid
    if set(owner) - set(tree.computations):
        raise ValueError("Tree computations differ from displayed computation IDs")

    hidden = set(tree.computations) - set(owner)
    members = {}
    rows = []
    forks = []

    def label(key):
        return f"{tree.iterators[key].name}[{key[0]},L{key[1]}]"

    def walk(key):
        node = tree.iterators[key]
        rows.append(key)
        shared = set(node.computations_list)
        for child in node.child_iterators:
            shared.update(walk(child))
        members[key] = shared
        if len(node.child_iterators) > 1:
            forks.append((label(key), node.child_iterators))
        return shared

    if len(tree.roots) > 1:
        forks.append(("forest", tree.roots))
    for root in tree.roots:
        walk(root)
    def show(names):
        ids_here = sorted({owner[name] for name in names if name in owner})
        native = sorted(names & hidden)
        text = ",".join(ids_here)
        if native:
            text = (text or "(none)") + " unmapped/not selectable=" + ",".join(native)
        return text

    lines = ["Initial loop tree and action scope"]
    if hidden:
        lines.append("Native computations marked unmapped/not selectable have no displayed comp ID and cannot be named as a DSL action target.")
    for key in sorted(rows, key=lambda key: tree.iterators[key].level):
        node = tree.iterators[key]
        parent = label(node.parent_iterator) if node.parent_iterator is not None else "forest"
        lines.append(f"L{node.level} {label(key)} parent={parent} shared={show(members[key])}")
    for parent, children in forks:
        groups = [f"{label(child)}={show(members[child])}" for child in children]
        lines.append(f"Mutually exclusive sibling branches under {parent}: " + " | ".join(groups))
    lines.append("For Tile2D and Interchange, selecting a comp ID also selects every computation sharing the outermost targeted iterator. All affected computations must share the requested inner iterator. Equal depths in sibling branches denote distinct iterators. Tile2D permits a missing trailing level only when the native binding certifies padding. Re-evaluate scope after each transformation.")
    return "\n".join(lines)

