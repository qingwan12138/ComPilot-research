"""Shared R3.3A request projection for C-Compact and Menu."""
from collections import Counter
import json
import re

from r3.context import compact_view
from r3.cse import augment_request, token_count, wire


_CONTEXT_FIELDS = (
    'history', 'feedback', 'cohort_feedback', 'last_outcome',
    'state_management', 'idempotence_feedback',
)


def _columnar(value):
    if isinstance(value, dict):
        # A table produced by an earlier pass already has positional rows.
        if value.keys() == {'columns', 'rows'}:
            return value
        return {key: _columnar(item) for key, item in value.items()}
    if not isinstance(value, list):
        return value

    items = [_columnar(item) for item in value]
    if len(value) < 2 or not isinstance(value[0], dict):
        return items

    first = value[0]
    # Check the original row shape before children can become table objects.
    # Distinguish absence from explicit null and UNKNOWN.
    if not first or not all(isinstance(row, dict) and row.keys() == first.keys()
                            for row in value):
        return items

    columns = list(first)
    table = dict(columns=columns, rows=[[row[column] for column in columns] for row in items])
    if len(wire(table)) < len(wire(items)) and token_count(table) < token_count(items):
        return table
    return items


def compact_request(base_request, full_cse):
    """Encode repeated history/feedback field names once per homogeneous list.

    Keep the frozen Arm C compiler-fact projection and current action contract.
    Table rows retain their original order and values, including uncertainty
    and rejection/duplicate evidence. The final R3 window gate can still use
    exact JSON-pointer aliases on this request.
    """
    request = augment_request(base_request, cse_enabled=True, cse=full_cse)
    projected = {key: _columnar(value) if key in _CONTEXT_FIELDS else value
                 for key, value in request.items()}
    environment = request['compiler_semantic_environment']
    projected['compiler_semantic_environment'] = dict(
        environment, history=_columnar(environment['history']),
        feedback=_columnar(environment['feedback']),
    )
    if projected == request or projected == base_request:
        return projected

    # Column widths can change which repeated objects the frozen wire pass
    # aliases. Compare the complete representations after that pass.
    before = compact_view(request)
    after = compact_view(projected)
    if len(wire(after)) <= len(wire(before)) and token_count(after) <= token_count(before):
        return projected
    return request


# Only these request fields describe how to construct a free-form model reply.
FREE_ACTION_FIELDS = ('operations', 'grammar', 'response', 'batch', 'controls')
HISTORY_FIELDS = tuple(key for key in _CONTEXT_FIELDS if key != 'state_management')
MENU_COLUMNS = ('action_id', 'target', 'action', 'parameter_source')
TARGET_COLUMNS = ('receiver', 'counterpart', 'native_node_ids')
SHARED_STATUS = {'structural_status': 'PASS', 'native_feasibility': 'NOT_PROBED'}
REF = re.compile(r'@[0-9]+\Z')
LAYOUT = re.compile(r'#[0-9]+\Z')


def _cell(value):
    # JSON cells keep their types, including null versus "UNKNOWN". A literal
    # pipe or line break inside a string cannot split a row.
    return wire(value).replace('|', r'\u007c').replace('\u0085', r'\u0085').replace(
        '\u2028', r'\u2028').replace('\u2029', r'\u2029')


def _join(*values):
    return '|'.join(map(_cell, values))


def _members(value):
    yield value
    if isinstance(value, (dict, list)):
        for child in value.values() if isinstance(value, dict) else value:
            yield from _members(child)


def _constant_table(value):
    """Factor constant columns from an existing CSE table when it saves space."""
    columns, rows = value.get('columns'), value.get('rows')
    if (not isinstance(columns, list) or not isinstance(rows, list) or len(rows) < 3
            or any(not isinstance(row, list) or len(row) != len(columns) for row in rows)):
        return None
    fixed = {str(index): entry for index, entry in enumerate(rows[0])
             if all(_cell(row[index]) == _cell(entry) for row in rows[1:])}
    if not fixed:
        return None
    variable = [index for index in range(len(columns)) if str(index) not in fixed]
    remaining = [[row[index] for index in variable] for row in rows]
    extras = {key: item for key, item in value.items() if key not in ('columns', 'rows')}
    table = [columns, fixed, remaining, extras]
    return table if len(_cell({'#c': table})) + 12 < len(_cell(value)) else None


def _shared_encoder(roots, blocked):
    values = [x for root in roots for x in _members(root) if isinstance(x, (dict, list, str))]
    counts = Counter(map(_cell, values))
    shapes = Counter(tuple(sorted(x)) for x in values if isinstance(x, dict) and len(x) > 1)
    references = {}
    shared = []
    hits = Counter()
    layouts = {}

    def encode(value, *, reference=True):
        if reference and isinstance(value, (dict, list, str)):
            key = _cell(value)
            # Only share exact repeated values large enough to repay the ID.
            if key not in blocked and len(key) >= 20 and counts[key] * (len(key) - 6) > len(key) + 9:
                hits[key] += 1
                if key not in references:
                    references[key] = len(shared)
                    shared.append(None)
                    shared[references[key]] = encode(value, reference=False)
                return f'@{references[key]}'
        if isinstance(value, dict):
            table = _constant_table(value)
            if table is not None:
                return {'#c': [encode(item) for item in table]}
            fields = {key: encode(item) for key, item in value.items()}
            shape = tuple(sorted(fields))
            if shapes[shape] >= 3 and shape not in blocked:
                hits[shape] += 1
                index = layouts.setdefault(shape, len(layouts))
                return {f'#{index}': [fields[key] for key in shape]}
            if len(fields) == 1:
                key = next(iter(fields))
                if key in {'#', '#c', '='} or LAYOUT.fullmatch(key):
                    return {'=': fields}
            return fields
        if isinstance(value, list):
            if len(value) > 1 and isinstance(value[0], dict) and value[0]:
                columns = list(value[0])
                if all(isinstance(row, dict) and row.keys() == value[0].keys() for row in value):
                    table = {'#': [columns, *[[encode(row[key]) for key in columns] for row in value]]}
                    return table
            return [encode(item) for item in value]
        if isinstance(value, str) and REF.fullmatch(value):
            return {'=': value}
        return value

    return encode, shared, layouts, hits


def _section(title, fields, encode):
    lines = [title]
    for key, value in fields.items():
        encoded = encode(value)
        if isinstance(encoded, dict) and set(encoded) == {'#'}:
            columns, *rows = encoded['#']
            lines.append(f'table {key}|' + _cell(columns))
            lines.extend('>' + _join(*row) for row in rows)
        else:
            lines.append(f'{key}|' + _cell(encoded))
    return '\n'.join(lines)


def request_sections(request):
    """Render model-only sections from model-safe facts, with reversible tables."""
    env_key = 'compiler_semantic_environment'
    menu = request.get('action_menu')
    other = {key: value for key, value in request.items()
             if key not in (*HISTORY_FIELDS, env_key, 'SCOPE_GROUPS', 'action_menu')
             and (menu is None or key not in FREE_ACTION_FIELDS)}
    history = {key: request[key] for key in HISTORY_FIELDS if key in request}
    cse = {key: value for key, value in request[env_key].items() if key not in ('history', 'feedback')}
    scope = {'SCOPE_GROUPS': request['SCOPE_GROUPS']} if 'SCOPE_GROUPS' in request else {}
    mirrored = {}
    for key in ('history', 'feedback'):
        if key not in request[env_key]:
            continue
        inner = request[env_key][key]
        outer = history.get(key, {})
        if isinstance(inner, dict) and isinstance(outer, dict):
            common = [field for field, value in inner.items()
                      if field in outer and _cell(value) == _cell(outer[field])]
            mirrored[key] = common
            history[f'CSE {key}'] = {field: value for field, value in inner.items() if field not in common}
        else:
            history[f'CSE {key}'] = inner

    roots = (*history.values(), *cse.values(), *scope.values())
    blocked = set()
    while True:
        encode, shared, layouts, hits = _shared_encoder(roots, blocked)
        facts = _section('History and feedback', history, encode)
        environment = _section('Current CSE', cse, encode)
        role_scope = _section('Current role scope', scope, encode)
        single_use = {key for key, uses in hits.items() if uses == 1}
        if not single_use:
            break
        blocked.update(single_use)
    if mirrored:
        facts += '\nCSE copies|' + _cell(mirrored)
    sections = {'other': 'Current state and budget\n' + wire(other),
                'history': facts, 'cse': environment}
    if scope:
        sections['scope'] = role_scope
    if layouts:
        sections['layouts'] = 'Column layouts (#index)\n' + '\n'.join(
            _join(index, shape) for shape, index in layouts.items())
    if shared:
        sections['shared'] = 'Shared values (@index)\n' + '\n'.join(
            _join(index, value) for index, value in enumerate(shared))
    if menu is not None:
        header = dict(menu_id=menu['menu_id'], **SHARED_STATUS, target=list(TARGET_COLUMNS))
        lines = [menu['name'] + '\n' + _cell(header)]
        for row in menu['actions']:
            target = row['target']
            if target['native_node_id'] != target['native_node_ids'][0]:
                raise ValueError('inconsistent primary native node')
            if {key: row[key] for key in SHARED_STATUS} != SHARED_STATUS:
                raise ValueError('unexpected menu candidate status')
            lines.append(_join(row['action_id'], [target[key] for key in TARGET_COLUMNS],
                               row['action'], row['parameter_source']))
        sections['menu'] = '\n'.join(lines)
    return sections


WIRE_GUIDE = (
    'Tables use JSON cells split by |. > starts a row. {"#":[columns,...rows]} is a nested table. '
    '{"#n":[values]} uses Column layouts row n. '
    '#c lists columns, constant cells by zero-based index, remaining rows and extra fields. '
    '"@n" points to Shared values row n. {"=":value} escapes a literal. '
    'CSE copies inherits named fields from the matching history or feedback.'
)
MENU_GUIDE = (
    'Menu rows are action_id|target|action|parameter_source. The header applies to all rows. '
    'native_node_id is the first of native_node_ids.'
)


def render_messages(system, program, sections):
    """Render the complete compact request; the frozen Arm C uses its own path."""
    guide = WIRE_GUIDE + (' ' + MENU_GUIDE if 'menu' in sections else '')
    return [{'role': 'system', 'content': system + '\n\n' + guide},
            {'role': 'user', 'content': program.rstrip() + '\n\n' + '\n\n'.join(sections.values())}]


def decode_sections(sections):
    """Decode the model-only wire for offline fact-by-fact verification."""
    from functools import lru_cache

    def cells(line):
        return [json.loads(cell) for cell in line.split('|')]

    @lru_cache(maxsize=None)
    def shared_value(index):
        return decode(shared[index])

    def decode(value):
        if isinstance(value, list):
            return [decode(item) for item in value]
        if isinstance(value, str) and REF.fullmatch(value):
            return shared_value(int(value[1:]))
        if not isinstance(value, dict):
            return value
        if set(value) == {'#'}:
            columns, *rows = value['#']
            return [dict(zip(columns, map(decode, row), strict=True)) for row in rows]
        if set(value) == {'#c'}:
            columns, fixed, remaining, extras = map(decode, value['#c'])
            rows = []
            for row in remaining:
                cells_in_order = iter(row)
                rows.append([fixed[str(i)] if str(i) in fixed else next(cells_in_order)
                             for i in range(len(columns))])
            return dict(extras, columns=columns, rows=rows)
        if set(value) == {'='}:
            value = value['=']
            if isinstance(value, str):
                return value
            return {key: decode(item) for key, item in value.items()}
        if len(value) == 1:
            key = next(iter(value))
            if LAYOUT.fullmatch(key):
                return dict(zip(layouts[int(key[1:])], map(decode, value[key]), strict=True))
        return {key: decode(item) for key, item in value.items()}

    def read_section(text):
        values = {}
        for line in text.split('\n')[1:]:
            if line.startswith('table '):
                key, raw_columns = line.removeprefix('table ').split('|', 1)
                columns = json.loads(raw_columns)
                values[key] = []
            elif line.startswith('>'):
                values[key].append(dict(zip(columns, map(decode, cells(line[1:])), strict=True)))
            elif line.startswith('CSE copies|'):
                values['CSE copies'] = json.loads(line.removeprefix('CSE copies|'))
            else:
                field, raw_value = line.split('|', 1)
                values[field] = decode(json.loads(raw_value))
        return values

    shared = dict(cells(line) for line in sections.get('shared', '').split('\n')[1:])
    layouts = dict(cells(line) for line in sections.get('layouts', '').split('\n')[1:])
    other = json.loads(sections['other'].split('\n', 1)[1])
    history = read_section(sections['history'])
    cse = read_section(sections['cse'])
    mirrors = history.pop('CSE copies', {})
    for key in ('history', 'feedback'):
        label = f'CSE {key}'
        if label in history:
            cse[key] = history.pop(label)
            if mirrors.get(key):
                cse[key].update({field: history[key][field] for field in mirrors[key]})
    if 'scope' in sections:
        other.update(read_section(sections['scope']))
    out = dict(other, **history, compiler_semantic_environment=cse)
    if 'menu' in sections:
        name, header, *rows = sections['menu'].split('\n')
        menu_header = cells(header)[0]
        actions = []
        for line in rows:
            row = dict(zip(MENU_COLUMNS, cells(line), strict=True))
            row['target'] = dict(zip(menu_header['target'], row['target'], strict=True))
            row['target']['native_node_id'] = row['target']['native_node_ids'][0]
            actions.append(dict(row, **{key: menu_header[key] for key in SHARED_STATUS}))
        out['action_menu'] = dict(name=name, menu_id=menu_header['menu_id'], actions=actions)
    return out
