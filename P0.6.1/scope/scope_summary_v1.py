"""Describe ownership in a fresh TiraLib tree using the IDs displayed in the loop nest."""


def scope_prompt(tree, ids):
    owner = {}
    for cid, computations in ids.items():
        for name in computations:
            if name in owner:
                raise ValueError(f"Duplicate computation {name}")
            owner[name] = cid
    if set(owner) != set(tree.computations):
        raise ValueError("Tree computations differ from displayed computation IDs")

    members = {}
    rows = []
    forks = []

    def label(key):
        return f"{tree.iterators[key].name}[{key[0]},L{key[1]}]"

    def walk(key):
        node = tree.iterators[key]
        rows.append(key)
        shared = {owner[name] for name in node.computations_list}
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
    lines = ["Initial loop tree and action scope"]
    for key in sorted(rows, key=lambda key: tree.iterators[key].level):
        node = tree.iterators[key]
        parent = label(node.parent_iterator) if node.parent_iterator is not None else "forest"
        lines.append(f"L{node.level} {label(key)} parent={parent} shared={','.join(sorted(members[key]))}")
    for parent, children in forks:
        groups = [f"{label(child)}={','.join(sorted(members[child]))}" for child in children]
        lines.append(f"Mutually exclusive sibling branches under {parent}: " + " | ".join(groups))
    lines.append("For Tile2D and Interchange, selecting a comp ID also selects every computation sharing the outermost targeted iterator. All affected computations must share the requested inner iterator. Equal depths in sibling branches denote distinct iterators. Tile2D permits a missing trailing level only when the native binding certifies padding. Re-evaluate scope after each transformation.")
    return "\n".join(lines)

