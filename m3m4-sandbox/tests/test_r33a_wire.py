from copy import deepcopy

from test_r33a_compact import _request_and_cse

from r3.cse import augment_request
from r33a import compact
from r33a.menu import build_menu
from r33a.protocol import menu_request
from scripts.validate_r33a_dev_menu import load_root


def test_model_wire_round_trips_history_and_cse_with_mixed_and_escaped_values():
    base, cse = _request_and_cse()
    base["history"]["edge"] = [
        {"status": None, "note": "pipe | line\nafter", "marker": {"@": 0}},
        {"note": "UNKNOWN", "marker": {"#": ["literal"]}},
        {"status": "UNKNOWN", "note": "pipe | line\nafter", "marker": {"#1": "@42"}},
    ]
    cse["history"].update(deepcopy(base["history"]))
    expected = augment_request(base, cse_enabled=True, cse=cse)
    sections = compact.request_sections(expected)
    decoded = compact.decode_sections(sections)
    assert decoded == expected
    assert "pipe | line" not in sections["history"]
    assert "global_ledger" not in sections["cse"]
    assert "grammar" in sections["other"]


def test_menu_model_wire_changes_only_selection_grammar_and_preserves_audit():
    state, cse = load_root("gemm")[:2]
    menu = build_menu(state, cse, run_seed=501, request_ordinal=0)
    before = deepcopy(menu)
    request = augment_request(state.prompt_contract(0), cse_enabled=True, cse=cse)
    ordinary = compact.request_sections(request)
    selected = compact.request_sections(menu_request(request, menu))
    assert ordinary["history"] == selected["history"]
    assert ordinary["cse"] == selected["cse"]
    for section in ["scope", "shared", "layouts"]:
        assert ordinary.get(section) == selected.get(section)
    assert selected["menu"].count("NOT_PROBED") == 1
    assert selected["menu"].count(menu["menu_id"]) == 1
    assert len(selected["menu"].splitlines()) == len(menu["actions"]) + 2
    decoded = compact.decode_sections(selected)
    assert not set(compact.FREE_ACTION_FIELDS) & decoded.keys()
    assert decoded["action_menu"] == menu_request(request, menu)["action_menu"]
    assert decoded["state_id"] == request["state_id"]
    assert menu == before


def test_free_action_text_can_contain_pipe_characters():
    base, cse = _request_and_cse(rounds=0)
    base['grammar'] = 'Use expression a | b as data, then apply a delta.'
    request = augment_request(base, cse_enabled=True, cse=cse)
    assert compact.decode_sections(compact.request_sections(request)) == request


def test_repeated_cse_table_cells_are_stored_once_without_losing_column_order():
    base, cse = _request_and_cse(rounds=0)
    request = augment_request(base, cse_enabled=True, cse=cse)
    request['compiler_semantic_environment']['sample'] = {
        'columns': ['test', 'status', 'confirmed', 'expected'],
        'rows': [[i, 'UNKNOWN', False, None] for i in range(12)],
        'annotations': ['test data'],
    }
    sections = compact.request_sections(request)
    sample = next(line for line in sections['cse'].splitlines() if line.startswith('sample|'))
    assert sample.count('UNKNOWN') == 1
    assert compact.decode_sections(sections) == request
