"""Validate R3.3A menus against exact development-only archived evidence."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import zip_longest
import json
from pathlib import Path
from random import Random
import sys

SANDBOX = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SANDBOX))

from phase2_g.state import State
from r3.cse import bind_record, build_cse, wire

# R3.0C's frozen development order. Digests cover the canonical State and
# access-only record subset of each R3.1B fixture at d3aa777.
ROOT_FIXTURES = {
    "gemm": "ac8309cff72260828870fc3b1b4a923a632dfb768e69160a672cd65cfa14eda5",
    "3mm": "4dc01e90cff53d4b9b17476bacec298b2db4ed3c2e2bf95f58a67288e2f23176",
    "atax": "dee958fadbdeaa0197453466f9d13c9ff63e26921a754d1cac06221f8d81b8e9",
    "covariance": "9b21107609ca8f9c9d8cae59a4f74f58fc46bbd334c9202ae86ce1421a8f170d",
    "jacobi-2d": "7b39976240dfb4ed3285ae9fdd72420be774116e592be0e6b325ba9b8e5e1908",
    "fdtd-2d": "6fedf17e4b0877f32da867186134715e9f346acc62998fd6a411beeac7eed234",
    "seidel-2d": "5b03470d5cdacbb4e4656662057464b8621c5cb1d07a60cd47f208174862815d",
    "cholesky": "c42535b7ffe9d17f95d770d762edc104538055f725aff3e43ea73112b529d095",
}

# Exact per-run files pinned by r32a-recheck-cpu.files.sha256.
RUN_FILES = {
    "02-gemm-MEDIUM-s301-C": (
        "gemm",
        "7013701e33a4c471d4d5993feeeaca3d0b7b99487cb2498fe52f1bed33558905",
        "55008837dab12a67642c8cdfe51efdd050ac31faf13433da989fc909ba4d5621",
    ),
    "06-jacobi-2d-MEDIUM-s301-C": (
        "jacobi-2d",
        "90e2c666cc70f6fb2922e3b70fd78cdddd1413b50e848126e21074b36b356734",
        "d6b7ac7c7717d88cc2028cdf1cd227c53983f2d550aa24153fcfdd8f4536c4c2",
    ),
    "11-covariance-MEDIUM-s401-C": (
        "covariance",
        "3cea84bf8cf96b0f1ba7004f73dbe44887549a9d2b6ccb43094bd50e1639d119",
        "ba2ceae4f3ae890a677dac7b619cf83643d277d726687f853b2936dc4967212c",
    ),
    "14-jacobi-2d-MEDIUM-s401-C": (
        "jacobi-2d",
        "8bd8dc1e83a8afaa100facf7dfbb69a67f57b77517ede71cfa15a5ab20d18a72",
        "3334712b20afa7b129df921c314029b53651c96d484f3c9523069406a18c156d",
    ),
}
TRANSITIONS = (
    ("14-jacobi-2d-MEDIUM-s401-C", 128, "comp00.Tile2D(L1,L2,2,124)"),
    ("06-jacobi-2d-MEDIUM-s301-C", 41, "comp00.Interchange(L2,L1)"),
    ("02-gemm-MEDIUM-s301-C", 72, "comp00.Unroll(L1,4)"),
    ("11-covariance-MEDIUM-s401-C", 29, "comp01.Parallelize(L0)"),
)
STRESS_SIZES = (20, 50, 100)
MAX_MENU = 12


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read_exact(root, *parts, expected_digest=None):
    path = root.joinpath(*parts)
    require(path.resolve(strict=True) == path, f"Redirected evidence path: {path}")
    raw = path.read_bytes()
    if expected_digest is not None:
        require(sha256(raw).hexdigest() == expected_digest, f"Evidence hash mismatch: {path}")
    return raw


def load_root(operator):
    expected = ROOT_FIXTURES[operator]
    parts = ("tests", "test_r3_1b_data", f"{operator}.json")
    fixture = json.loads(read_exact(SANDBOX, *parts))
    meta = fixture["record"]["semantics"]
    record = {"semantics": {field: meta[field] for field in ("tree", "dependence_information")}}
    canonical = wire({"state": fixture["state"], "record": record}).encode()
    require(sha256(canonical).hexdigest() == expected, f"Fixture hash mismatch: {operator}")
    state = State.from_dict(fixture["state"])
    require(state.version == 0 and not state.prefix and state.receipt["status"] == "CERTIFIED",
            f"Expected certified ROOT: {operator}")
    cse = build_cse(state, serial=0, program_id=operator, workload_size="MEDIUM",
                    record=bind_record(state, record))
    return state, cse, {"path": "/".join(parts), "canonical_subset_sha256": expected}


def load_transition(runs, run, line_number, dsl):
    operator, journal_digest, root_digest = RUN_FILES[run]
    require(operator in ROOT_FIXTURES, f"Run outside the development allowlist: {run}")
    journal = read_exact(runs, run, "events.jsonl", expected_digest=journal_digest)
    raw_root = read_exact(runs, run, "native", "run", "root-state.json", expected_digest=root_digest)
    parent = State.from_dict(json.loads(raw_root))
    row = json.loads(journal.splitlines()[line_number - 1])
    if row["status"] == "CSE_REBUILT":
        raw_state = row["state"]
    else:
        require(row["status"] == "ROUND_FINISHED", f"Unexpected archived event: {run}:{line_number}")
        matches = [candidate["state"] for candidate in row["results"]
                   if candidate.get("state", {}).get("prefix") == [dsl]
                   and candidate["transition"]["transition_status"] == "CERTIFIED"
                   and candidate["transition"]["new_state_id"] == candidate["state"]["state_id"]]
        require(len(matches) == 1, f"Expected one certified archived transition: {run}:{line_number}")
        raw_state = matches[0]
    child = State.from_dict(raw_state)
    serial = row["registry"][child.state_id]
    require(child.program == parent.program and child.base_state_id == parent.state_id
            and child.tree != parent.tree and child.version == parent.version + 1
            and child.receipt["status"] == "CERTIFIED" and child.prefix == (dsl,),
            f"Archived child lineage or transform mismatch: {run}:{line_number}")
    return operator, parent, child, serial, {
        "path": f"{run}/events.jsonl", "line": line_number, "sha256": journal_digest,
        "parent_path": f"{run}/native/run/root-state.json", "parent_sha256": root_digest,
        "archived_event": row["status"],
    }


def check_menu(menu, state, cse):
    actions = menu["actions"]
    ids = [action["action_id"] for action in actions]
    audit = menu["audit"]
    require(menu["binding"]["state_id"] == state.state_id
            and menu["binding"]["state_serial"] == cse["identity"]["state_version"],
            "Menu binding does not identify the authenticated state")
    require(len(ids) == min(MAX_MENU, audit["candidate_pool_size"]) == audit["menu_size"]
            and len(ids) == len(set(ids)), "Menu cap, unique action ID, or no-filler check failed")
    require(sum(audit["omitted_by_family"].values()) == audit["candidate_pool_size"] - len(ids),
            "Menu omission count does not reconcile")
    aliases = {wire(axis["native_node_id"]): {(a["receiver"], a["level"]) for a in axis["aliases"]}
               for axis in cse["axes"]}
    for action in actions:
        target = action["target"]
        nodes = target["native_node_ids"]
        operands = action["canonical_action"].partition("(")[2].rstrip(")").split(",")
        locations = [(target["receiver"], int(token[1:])) for token in operands
                     if token.startswith("L") and token[1:].isdigit()]
        if target["counterpart"]:
            locations.append((target["counterpart"], locations[0][1]))
        require(bool(nodes) and target["native_node_id"] == nodes[0] and len(nodes) == len(locations)
                and all(location in aliases.get(wire(node), ()) for node, location in zip(nodes, locations)),
                f"Menu target is not a current CSE native node for its operand: {action['action']}")


def candidate_key(row):
    return wire([row["family"], row["canonical_action"], row["target"]["native_node_ids"]])


def pressure(pool, size, select_actions):
    # Give each size coverage across the families present in the authentic pool.
    groups = defaultdict(list)
    for row in sorted(pool, key=lambda candidate: sha256(candidate_key(candidate).encode()).digest()):
        groups[row["family"]].append(row)
    sample = [row for block in zip_longest(*(groups[family] for family in sorted(groups)))
              for row in block if row is not None][:size]
    if len(sample) < size:
        return {"requested": size, "available": len(sample), "status": "INSUFFICIENT_POOL"}
    selected_orders = set()
    observed_candidates = set()
    sample_keys = {candidate_key(row) for row in sample}
    display_positions = [Counter() for i in range(MAX_MENU)]
    for seed in range(32):
        seed_key = int(sha256(f"R33A-dev-stress:{seed}".encode()).hexdigest(), 16)
        selection = select_actions(sample, seed_key)
        expected = tuple(candidate_key(row) for row in selection)
        for position, row in enumerate(selection):
            display_positions[position][row["family"]] += 1
        scrambled = list(sample)
        Random(seed).shuffle(scrambled)
        for ordering in (sample, list(reversed(sample)), scrambled):
            observed = tuple(candidate_key(row) for row in select_actions(ordering, seed_key))
            require(observed == expected, f"Selection depends on input position at size {size}")
        require(len(expected) <= MAX_MENU and len(set(expected)) == len(expected)
                and set(expected) <= sample_keys, f"Invalid selection at pressure size {size}")
        selected_orders.add(expected)
        observed_candidates.update(expected)
    require(len(selected_orders) > 1, f"Pressure selection did not respond to seeds at size {size}")
    return {"requested": size, "available": size, "status": "PASS",
            "orders_checked_per_seed": 3, "seed_count": 32,
            "output_size_range": [min(map(len, selected_orders)), max(map(len, selected_orders))],
            "distinct_output_orders": len(selected_orders),
            "distinct_candidates_selected": len(observed_candidates),
            "input_family_counts": dict(sorted(Counter(row["family"] for row in sample).items())),
            "display_slot_family_counts": [dict(sorted(counts.items())) for counts in display_positions]}


def validate(runs):
    from r33a.menu import build_menu, candidate_pool, select_actions

    root_results = []
    transition_results = []
    pools = {}
    for operator in ROOT_FIXTURES:
        state, cse, source = load_root(operator)
        menu = build_menu(state, cse, run_seed=501, request_ordinal=0)
        check_menu(menu, state, cse)
        pools[f"{operator}/ROOT"] = candidate_pool(state, cse)[0]
        root_results.append({"operator": operator, "source": source, "menu": menu})

    for run, line_number, dsl in TRANSITIONS:
        operator, parent, child, serial, source = load_transition(runs, run, line_number, dsl)
        parent_cse = build_cse(parent, serial=0, program_id=operator, workload_size="MEDIUM")
        child_cse = build_cse(child, serial=serial, program_id=operator, workload_size="MEDIUM")
        parent_menu = build_menu(parent, parent_cse, run_seed=501, request_ordinal=1)
        child_menu = build_menu(child, child_cse, run_seed=501, request_ordinal=1)
        check_menu(parent_menu, parent, parent_cse)
        check_menu(child_menu, child, child_cse)
        require(parent_menu["menu_id"] != child_menu["menu_id"],
                f"Prior state menu ID survived regeneration: {dsl}")
        require(child_cse["history"]["prefix"] == [dsl], f"CSE history not rebuilt: {dsl}")
        pools[f"{operator}/{dsl}"] = candidate_pool(child, child_cse)[0]
        transition_results.append({"operator": operator, "transform": dsl, "source": source,
                                   "parent_menu": parent_menu, "child_menu": child_menu})

    distinct_pools = {key: list({candidate_key(row): row for row in pool}.values())
                      for key, pool in pools.items()}
    largest_source = max(distinct_pools, key=lambda key: len(distinct_pools[key]))
    pooled = {candidate_key(row): row for pool in distinct_pools.values() for row in pool}
    largest = distinct_pools[largest_source]
    stress = []
    for size in STRESS_SIZES:
        single_state = len(largest) >= size
        pool = largest if single_state else [pooled[key] for key in sorted(pooled)]
        result = pressure(pool, size, select_actions)
        result["source"] = largest_source if single_state else "union of authenticated state pools"
        result["single_state"] = single_state
        stress.append(result)
    return {
        "status": "PASS" if all(row["status"] == "PASS" for row in stress) else "PARTIAL",
        "scope": "R3.0C frozen development split; no runtime or historical probe evidence used by menus",
        "root_menus": root_results,
        "certified_transitions": transition_results,
        "stress": stress,
        "generated_pool_sizes": {name: len(pool) for name, pool in distinct_pools.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--r32a-runs", type=Path, required=True,
                        help="Extracted R3.2A recheck/formal-runs directory")
    parser.add_argument("--output", type=Path, required=True, help="Write the JSON acceptance report")
    args = parser.parse_args()
    report = validate(args.r32a_runs.resolve(strict=True))
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                           encoding="utf-8")
    print(f"{report['status']} development menu acceptance: {args.output}")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
