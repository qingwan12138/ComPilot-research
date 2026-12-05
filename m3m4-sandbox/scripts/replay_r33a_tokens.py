#!/usr/bin/env python3
"""Replay full-input token counts over the pinned R3.3 GEMM development journal."""

import argparse
from copy import deepcopy
import hashlib
from importlib.metadata import version
import json
from math import ceil
import os
from pathlib import Path
from statistics import median
import sys
import tarfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from phase2_g.state import State
from r3.context import HARD, SOFT, compact_view, enforce_window
from r3.cse import augment_request
from r3.prompt import sanitize
from r3.tokenizer import count, load


TRACE_BUNDLE = 'r33-stopgate-retest-cpu.tar.gz'
TRACE_RUN = '03-gemm-MEDIUM-s501-R33G'
TRACE_MEMBER = f'r33-stop-gate-pilot-s501-retest/results/{TRACE_RUN}/events.jsonl'
TRACE_SHA256 = '4c07e419498cfc102210ba183c2302a01de8c263efcba38f5ede9660229878e6'
TRACE_POSTS = 15
TRACE_CANDIDATES = 30
TRACE_SEED = 501
ARMS = ('C', 'C-Compact', 'Menu')
TARGET = (1500, 2500)


def wire(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def load_trace(path):
    """Read the one authorized regular member and authenticate it before JSON parsing."""
    with zipfile.ZipFile(path) as container, container.open(TRACE_BUNDLE) as stream:
        with tarfile.open(fileobj=stream, mode='r|gz') as archive:
            for member in archive:
                if member.name != TRACE_MEMBER:
                    continue
                if not member.isfile():
                    raise ValueError('pinned journal is not a regular file')
                with archive.extractfile(member) as journal:
                    payload = journal.read()
                if hashlib.sha256(payload).hexdigest() != TRACE_SHA256:
                    raise ValueError('pinned journal fingerprint mismatch')
                return [json.loads(line) for line in payload.splitlines()]
    raise ValueError('pinned GEMM journal missing')


def request_from_messages(messages):
    if [message['role'] for message in messages] != ['system', 'user']:
        raise ValueError('expected captured system and user turns')
    user = messages[1]['content']
    boundary = user.index('\n\n{') + 2
    return user[:boundary], json.loads(user[boundary:])


def expand_aliases(request):
    """Read the frozen RFC 6901 JSON pointers before changing any field paths."""
    def expansion(value, followed):
        if isinstance(value, list):
            return [expansion(item, followed) for item in value]
        if not isinstance(value, dict):
            return value
        if set(value) != {'same_as'}:
            return {key: expansion(item, followed) for key, item in value.items()}
        pointer = value['same_as']
        if type(pointer) is not str or not pointer.startswith('/'):
            raise ValueError('invalid frozen alias')
        if pointer in followed:
            raise ValueError('cyclic alias in frozen request')
        node = request
        for encoded in pointer[1:].split('/'):
            field = encoded.replace('~1', '/').replace('~0', '~')
            node = node[int(field) if isinstance(node, list) else field]
        return expansion(node, followed | {pointer})

    return expansion(request, set())


def frozen_messages(messages):
    """Remove the top-level StopGate intervention from the archived C wire copy."""
    prefix, request = request_from_messages(messages)
    comparator = deepcopy(messages)
    if 'stop_gate_feedback' in request:
        del request['stop_gate_feedback']
        comparator[1]['content'] = prefix + wire(request)
    base = expand_aliases(request)
    del base['compiler_semantic_environment']
    return comparator, base


def ordered_rounds(events):
    stages = ('CSE_REBUILT', 'CONTEXT_WINDOW', 'POST_STARTED', 'POST_FINISHED', 'ROUND_FINISHED')
    records = []
    pending = {}
    reservations = 0
    final = None
    for event in events:
        status = event['status']
        if status == 'CANDIDATE_RESERVED':
            reservations += 1
        elif status in stages:
            if status != stages[len(pending)]:
                raise ValueError('unexpected journal event order')
            pending[status] = event
            if status == 'ROUND_FINISHED':
                ordinal = len(records) + 1
                if (pending['POST_STARTED']['http_ordinal'], pending['POST_FINISHED']['http_ordinal'], event['http']) != (ordinal,) * 3:
                    raise ValueError('unpaired request ordinal')
                if event['candidates'] != reservations:
                    raise ValueError('candidate ledger does not reconcile')
                records.append(pending)
                pending = {}
        elif status == 'RUN_FINISHED':
            if final is not None:
                raise ValueError('multiple final journal records')
            final = event['result']
    if (pending or final is None or len(records) != TRACE_POSTS or reservations != TRACE_CANDIDATES
            or (final['http'], final['candidates']) != (TRACE_POSTS, TRACE_CANDIDATES)):
        raise ValueError('pinned journal does not contain exactly 15 paired rounds and 30 candidate reservations')
    return records


def compare_round(record, tokenizer, history, *, renderer=None):
    from r33a.compact import compact_request
    from r33a.menu import build_menu
    from r33a.protocol import menu_request, menu_system_prompt

    prior = record['CSE_REBUILT']
    post = record['POST_STARTED']
    receipt = record['POST_FINISHED']['receipt']
    captured = post['prepared']
    original = captured['payload']['messages']
    ordinal = post['http_ordinal']
    actual = count(tokenizer, original)
    if ((captured['max_model_len'], captured['reserved_output_tokens']) != (8192, 512)
            or captured['payload'] != receipt['raw_request']
            or captured['payload']['seed'] != TRACE_SEED + ordinal - 1
            or actual != captured['input_tokens']
            or actual != record['CONTEXT_WINDOW']['after_tokens']
            or actual != receipt['preflight_input_tokens']):
        raise ValueError(f'captured complete input differs at request {ordinal}')

    c_messages, base = frozen_messages(original)
    state = State.from_dict(prior['state'])
    serial = prior['registry'][state.state_id]
    if base['state_id'] != f'S{serial}' or base['state_version'] != serial:
        raise ValueError(f'captured state and request differ at request {ordinal}')
    full_cse = prior['cse']
    program, captured_request = request_from_messages(original)
    _, baseline_request = request_from_messages(c_messages)
    reconstructed = augment_request(base, cse_enabled=True, cse=full_cse)
    if compact_view(reconstructed) != baseline_request:
        raise ValueError(f'frozen Arm C facts could not be reconstructed at request {ordinal}')
    compact = compact_request(base, full_cse)
    menu = build_menu(state, full_cse, run_seed=TRACE_SEED, request_ordinal=ordinal - 1, history=history)
    menu_wire = menu_request(compact, menu)
    # Reproduce the original GEMM comparator, before the revision carrying the
    # menu ID in the model view. The optional renderer measures the new format.
    del menu_wire['action_menu']['menu_id']
    results = {'C': c_messages}
    for arm, request in (('C-Compact', compact), ('Menu', menu_wire)):
        messages = deepcopy(c_messages)
        messages[1]['content'] = program + wire(request)
        if arm == 'Menu':
            messages[0]['content'] = menu_system_prompt(messages[0]['content'])
        payload = sanitize(dict(captured['payload'], messages=messages), prior['registry'])
        prepared = dict(captured, payload=payload)
        results[arm] = enforce_window(prepared, tokenizer)['prepared']['payload']['messages']

    additional = {} if renderer is None else renderer(c_messages, program, reconstructed, menu, tokenizer)
    return dict(
        round=ordinal, state_id=base['state_id'], cumulative_archived_candidates=record['ROUND_FINISHED']['candidates'],
        captured_input_tokens=actual, removed_stop_gate_feedback='stop_gate_feedback' in captured_request,
        menu_action_count=len(menu['actions']), menu_history_filtered=menu['audit']['history_filtered'],
        **{arm: count(tokenizer, messages) for arm, messages in results.items()},
        messages_sha256={arm: hashlib.sha256(wire(messages).encode()).hexdigest() for arm, messages in results.items()},
        **additional,
    )


def observe_round(history, round_end, parent_scores):
    """Feed only prior archived observations bound to a standalone canonical action."""
    confirmed = {}
    for row in round_end['results']:
        parent = row.get('parent_state_id')
        deltas = row.get('proposal', {}).get('deltas', [])
        steps = row.get('transition', {}).get('steps', [])
        if parent and len(deltas) == 1 and len(steps) == 1 and steps[0].get('input_state_id') == parent:
            history.observe(parent, steps[0]['action'], row, parent_speedup=parent_scores.get(parent))
        if row.get('validation_status') == 'VALID' and row.get('measurement_status') == 'CONFIRMED':
            confirmed[row['state']['state_id']] = row['speedup']
    parent_scores.update(confirmed)


def summarize(rows):
    summary = {}
    for arm in ARMS:
        counts = sorted(row[arm] for row in rows)
        summary[arm] = dict(
            total_input_tokens=sum(counts), min_input_tokens=counts[0], max_input_tokens=counts[-1],
            median_input_tokens=median(counts), p95_input_tokens=counts[ceil(.95 * len(counts)) - 1],
            below_target_rounds=sum(value < TARGET[0] for value in counts),
            target_range_rounds=sum(TARGET[0] <= value <= TARGET[1] for value in counts),
            above_target_rounds=sum(value > TARGET[1] for value in counts),
            over_soft_limit_rounds=sum(value > SOFT for value in counts),
            over_hard_limit_rounds=sum(value > HARD for value in counts),
        )
    for arm, baseline in (('C-Compact', 'C'), ('Menu', 'C'), ('Menu', 'C-Compact')):
        deltas = [row[arm] - row[baseline] for row in rows]
        summary[f'{arm}_vs_{baseline}'] = dict(
            per_round_delta=deltas, total_delta=sum(deltas),
            total_delta_fraction=sum(deltas) / summary[baseline]['total_input_tokens'],
        )
    return summary


def analyze(archive, tokenizer_dir=None):
    from r33a.menu import History

    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
    rounds = ordered_rounds(load_trace(archive))
    tokenizer, fingerprint = load(tokenizer_dir)
    if tokenizer is None:
        raise ValueError('hash-pinned local tokenizer missing')
    history = History()
    parent_scores = {rounds[0]['CSE_REBUILT']['state']['state_id']: 1.0}
    rows = []
    for record in rounds:
        rows.append(compare_round(record, tokenizer, history))
        observe_round(history, record['ROUND_FINISHED'], parent_scores)
    fingerprint['versions'] = {name: version(name) for name in ('transformers', 'tokenizers', 'jinja2')}
    return dict(
        scope='Paired full-input counts from historical GEMM development states, histories and candidate reservations',
        source=dict(run_id=TRACE_RUN, operator='gemm', bundle=TRACE_BUNDLE, journal=TRACE_MEMBER, sha256=TRACE_SHA256,
                    removed_stop_gate_feedback_rounds=[row['round'] for row in rows if row['removed_stop_gate_feedback']]),
        tokenizer=fingerprint, budgets=dict(rounds=TRACE_POSTS, archived_candidate_reservations=TRACE_CANDIDATES,
                                           context_window=8192, reserved_output_tokens=512, soft_input_limit=SOFT,
                                           hard_input_limit=HARD, target_input_interval=list(TARGET)),
        p95_method='nearest rank',
        calls=dict(http=0, model=0, native=0, compiler=0, timing=0), rows=rows, summary=summarize(rows),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--tokenizer', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    result = analyze(args.archive, args.tokenizer)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


if __name__ == '__main__':
    main()
