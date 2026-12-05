#!/usr/bin/env python3
"""Compare three full inputs with the real offline tokenizer on development data."""
import argparse
from functools import partial
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from phase2_g.messages import make_messages, read_bdouble
from phase2_g.native_runner import shared_program
from r3.context import enforce_window
from r3.cse import augment_request, wire
from r3.feedback import outcome
from r3.pilot import NEUTRAL_TEXT
from r3.pipeline import Foundations
from r3.tokenizer import count, load
from r33a.compact import FREE_ACTION_FIELDS, HISTORY_FIELDS, decode_sections, render_messages, request_sections
from r33a.menu import History, build_menu, delta_request
from r33a.protocol import menu_request, menu_system_prompt
from scripts import replay_r33a_tokens as archived
from scripts.validate_r33a_dev_menu import ROOT_FIXTURES, load_root


PARTS = ('system', 'program', 'history', 'cse', 'menu', 'other')


def enforce(messages, tokenizer):
    return enforce_window(dict(payload={'messages': messages}, max_model_len=8192,
                               reserved_output_tokens=512), tokenizer)


def json_fields(text, position):
    """Yield spans of fields in one JSON object without turning aliases into facts."""
    decoder = json.JSONDecoder()
    while text[position + 1].isspace():
        position += 1
    position += 1
    while text[position] != '}':
        start = position
        key, position = decoder.raw_decode(text, position)
        position = text.index(':', position) + 1
        while text[position].isspace():
            position += 1
        value_start = position
        _, position = decoder.raw_decode(text, position)
        yield key, start, value_start, position
        while text[position].isspace():
            position += 1
        if text[position] == ',':
            position += 1
            while text[position].isspace():
                position += 1


def breakdown(tokenizer, messages, program, sections=None):
    options = dict(add_generation_prompt=True, enable_thinking=False)
    text = tokenizer.apply_chat_template(messages, tokenize=False, **options)
    encoded = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)
    ids = tokenizer.apply_chat_template(messages, tokenize=True, return_dict=False, **options)
    if encoded['input_ids'] != ids:
        raise ValueError('offset mapping does not match the complete input')
    labels = ['other'] * len(text)

    def label(start, end, kind):
        labels[start:end] = [kind] * (end - start)

    system, user = (message['content'] for message in messages)
    system_start = text.index(system)
    system_end = system_start + len(system)
    user_start = text.index(user, system_end)
    label(system_start, system_end, 'system')
    prefix = program if sections is None else program.rstrip()
    if not user.startswith(prefix):
        raise ValueError('program prefix changed')
    label(user_start, user_start + len(prefix), 'program')
    if sections is None:
        for key, start, value_start, end in json_fields(text, user_start + len(prefix)):
            if key in HISTORY_FIELDS:
                label(start, end, 'history')
            elif key == 'compiler_semantic_environment':
                label(start, end, 'cse')
                for field, a, _, b in json_fields(text, value_start):
                    if field in ('history', 'feedback'):
                        label(a, b, 'history')
    else:
        position = user_start + len(prefix) + 2
        for key, section in sections.items():
            if text[position:position + len(section)] != section:
                raise ValueError('window gate changed compact input')
            label(position, position + len(section), key if key in PARTS else 'other')
            position += len(section) + 2

    counts = dict.fromkeys(PARTS, 0)
    for a, b in encoded['offset_mapping']:
        start = next((i for i in range(a, b) if not text[i].isspace()), a)
        counts[labels[start] if b > a else 'other'] += 1
    if sum(counts.values()) != len(ids):
        raise ValueError('segmented counts do not sum to the full request')
    return counts


def renderer(c_messages, program, complete, menu, tokenizer, *, detail=True):
    formats = {'C-Compact': complete, 'Menu': menu_request(complete, menu)}
    system = c_messages[0]['content']
    results = {'C': count(tokenizer, c_messages)}
    parts = {'C': breakdown(tokenizer, c_messages, program)} if detail else {}
    for arm, data in formats.items():
        sections = request_sections(data)
        expected = {key: value for key, value in data.items()
                    if arm != 'Menu' or key not in FREE_ACTION_FIELDS}
        if wire(decode_sections(sections)) != wire(expected):
            raise ValueError(f'{arm} full semantic fact round-trip failed')
        prompt = menu_system_prompt(system) if arm == 'Menu' else system
        messages = render_messages(prompt, program, sections)
        checked = enforce(messages, tokenizer)
        sent = checked['prepared']['payload']['messages']
        results[arm] = checked['after_tokens']
        if sent != messages:
            raise ValueError('compact wire was rewritten by the frozen window gate')
        if detail:
            parts[arm] = breakdown(tokenizer, sent, program, sections)
        if (results[arm] <= archived.HARD) != (checked['status'] == 'READY'):
            raise ValueError('context admission is inconsistent')
    return dict(tokens=results, breakdown=parts, lossless=True)


def real_gemm(archive, tokenizer):
    rounds = archived.ordered_rounds(archived.load_trace(archive))
    history = History()
    scores = {rounds[0]['CSE_REBUILT']['state']['state_id']: 1.0}
    rows = []
    for record in rounds:
        ordinal = record['POST_STARTED']['http_ordinal']
        compare = partial(renderer, detail=ordinal in (1, 10))
        row = archived.compare_round(record, tokenizer, history, renderer=compare)
        rows.append(dict(round=ordinal, candidates_after=row['cumulative_archived_candidates'],
                         old={arm: row[arm] for arm in archived.ARMS}, **row['tokens'],
                         breakdown=row['breakdown'], lossless=row['lossless'],
                         frozen_c_messages_sha256=row['messages_sha256']['C']))
        archived.observe_round(history, record['ROUND_FINISHED'], scores)
    return dict(source='authenticated archived GEMM model inputs and outcomes',
                journal_sha256=archived.TRACE_SHA256, rows=rows)


def offline_workload(operator, tokenizer, bdouble):
    state, root_cse, source = load_root(operator)
    legal = next(call for call in reversed(state.receipt['calls']) if call['operation'] == 'legality')
    tree = state.tree
    program = shared_program(legal['isl_ast'], {receiver: list(comps) for receiver, comps in tree.items()},
                             {name: [axis['name'] for axis in comp['levels']]
                              for comps in tree.values() for name, comp in comps.items()})
    foundations = Foundations(state, http_limit=15, candidate_limit=30)
    rows = []
    for ordinal in range(15):
        request = foundations.request()
        cse = dict(root_cse, feedback={**root_cse['feedback'], **request['feedback']},
                   history={**root_cse['history'], **request['history']})
        complete = augment_request(request, cse_enabled=True, cse=cse)
        original = make_messages('A+G', program, complete, bdouble)
        original[0]['content'] += '\n\n' + NEUTRAL_TEXT
        window = enforce(original, tokenizer)
        c_messages = window['prepared']['payload']['messages']
        separator, _ = archived.request_from_messages(c_messages)
        menu = build_menu(state, cse, run_seed=501, request_ordinal=ordinal)
        if not menu['actions']:
            raise ValueError(f'development workload has an empty menu: {operator}')
        rendered = renderer(c_messages, separator, complete, menu, tokenizer, detail=False)
        foundations.budget.request()
        cohort = []
        for offset in range(2):
            foundations.reserve_candidate()
            candidate = foundations.budget.candidates
            action = menu['actions'][(ordinal * 2 + offset) % len(menu['actions'])]
            response = delta_request(0, action['action'])
            rejected = candidate % 4 == 0
            row = dict(candidate_ordinal=candidate, proposal=response,
                       status='CERTIFICATION_REJECTED' if rejected else 'UNCONFIRMED',
                       validation_status='UNKNOWN' if rejected else 'VALID',
                       measurement_status='UNKNOWN' if rejected else 'UNCONFIRMED',
                       speedup='UNKNOWN' if rejected else 1.0 + (candidate % 7 - 3) / 100,
                       E=int(not rejected), measurement={'noise_flagged': True},
                       reason='Offline replay fixture: unconfirmed measurement' if not rejected
                       else 'Offline replay fixture: rejected candidate')
            cohort.append(outcome(row, state.state_id))
        foundations.history.append(dict(parent_state_id=state.state_id, response=response,
                                        status=row['status'], cohort_outcomes=cohort))
        rows.append(dict(round=ordinal + 1, candidates_after=foundations.budget.candidates,
                         **rendered['tokens'], lossless=rendered['lossless']))
    if (foundations.budget.http, foundations.budget.candidates) != (15, 30):
        raise ValueError('offline budget did not reconcile')
    return dict(source='authenticated development root and native IR; simulated candidate feedback for load',
                fixture=source, rows=rows)


def run(archive, tokenizer_dir):
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
    tokenizer, fingerprint = load(tokenizer_dir)
    if tokenizer is None:
        raise ValueError('hash-pinned local tokenizer missing')
    fingerprint['versions'] = {name: version(name) for name in ('transformers', 'tokenizers', 'jinja2')}
    bdouble = read_bdouble()
    workloads = {}
    for operator in ROOT_FIXTURES:
        workload = real_gemm(archive, tokenizer) if operator == 'gemm' else offline_workload(operator, tokenizer, bdouble)
        workload['summary'] = archived.summarize(workload['rows'])
        workloads[operator] = workload
    flat = [row for workload in workloads.values() for row in workload['rows']]
    return dict(tokenizer=fingerprint, window=8192, output_reserve=512, soft_limit=archived.SOFT,
                hard_limit=archived.HARD, target=archived.TARGET, total_rounds=len(flat),
                candidate_budget_per_operator=30, total_candidate_slots=sum(
                    workload['rows'][-1]['candidates_after'] for workload in workloads.values()),
                verified_arms=['C-Compact', 'Menu'],
                positions='Token assigned by first non-whitespace character; shared values, scope and framing count as other.',
                calls=dict(http=0, model=0, native=0, compiler=0, timing=0),
                round_trips=sum(row['lossless'] for row in flat) * 2, workloads=workloads,
                pooled=archived.summarize(flat))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--tokenizer', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(json.dumps(run(args.archive, args.tokenizer), indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
