from copy import deepcopy
import unittest

from phase2_g.state import State
from r3.context import compact_view
from r3.cse import augment_request, build_cse, scan, token_count, wire
from r3.feedback import history_view


def _request_and_cse(rounds=24):
    def axis(node_id, role, members, upper, level, parent=None):
        return dict(node_id=node_id, role=role, name=role, members=members, parent=parent,
                    level=level, lower=0, upper=upper, condition='UNKNOWN')

    outer = axis([0], 'row', ['Alpha', 'Beta'], 32, 0)
    inner = axis([0, 0], 'col', ['Alpha'], 16, 1, [0])
    state = State.issued(
        'synthetic', 0,
        {'comp00': {'Alpha': {'levels': [outer, inner], 'uncertainty': None},
                    'Beta': {'levels': [dict(outer, upper=31)], 'uncertainty': None}}},
        dict(operation='legality', legality=True, isl_ast='synthetic', schedule='synthetic'),
    )
    request = state.prompt_contract(0)
    request.update(controls=['APPLY_DELTA', 'REVERT_INCUMBENT', 'RESET_ROOT', 'STOP'],
                   remaining_budget=dict(http=6, candidates=12))
    history = []
    for index in range(rounds):
        parent = f'S{index // 3}'
        proposal = dict(control='APPLY_DELTA', base_state_id=parent, state_version=index // 3,
                        deltas=[f'comp00.Reverse(@{parent}.comp00.row)'])
        rejected = index % 3 == 0
        duplicate = index % 3 == 2
        duplicate_of = dict(state_id='S2', candidate_ordinal=1, measurement_status='CONFIRMED',
                            speedup=1.04, classification='improved', noise_flagged=False,
                            new_measurement=False) if duplicate else None
        result = dict(candidate_ordinal=index + 1, parent_state_id=parent,
                      state_id='UNKNOWN' if rejected else f'S{index + 25}',
                      proposal=proposal,
                      status='CERTIFICATION_REJECTED' if rejected else
                      'CERTIFIED_DUPLICATE' if duplicate else 'UNCONFIRMED',
                      measurement_status='UNKNOWN' if rejected else 'UNCONFIRMED',
                      validation_status='UNKNOWN' if rejected else 'VALID',
                      speedup='UNKNOWN' if rejected else 0.98, noise_flagged='UNKNOWN' if rejected else True,
                      classification='UNKNOWN', new_measurement=not (rejected or duplicate),
                      duplicate_of=duplicate_of, rejection_class='NATIVE_LEGALITY' if rejected else None,
                      reason='Synthetic dependence rejection' if rejected else None,
                      native_diagnostics=[dict(action=proposal['deltas'][0], status='illegal',
                                               reason='Synthetic dependence rejection')] if rejected else [],
                      state_decision=None,
                      role_context=dict(state_id=parent, availability='HISTORICAL_NOT_CURRENT'))
        history.append(dict(parent_state_id=parent, cohort_outcomes=[result]))
    request['history'] = history_view(history)
    request['history']['parent_state'] = 'NONE'
    request['feedback'] = dict(
        latest_candidate=history[-1]['cohort_outcomes'][-1] if history else {},
        recent_cohort=history[-1]['cohort_outcomes'] if history else [],
        active=dict(state_id='S0', measurement_status='UNKNOWN', noise_flagged='UNKNOWN'),
        remaining_budget=request['remaining_budget'])
    cse = build_cse(state, serial=0, program_id='synthetic', workload_size='TINY',
                    feedback=request['feedback'])
    cse['history'].update(deepcopy(request['history']))
    return request, cse


def _resolve_aliases(root):
    def resolve(value):
        if isinstance(value, dict):
            if set(value) == {'same_as'}:
                target = root
                for segment in value['same_as'].split('/')[1:]:
                    key = segment.replace('~1', '/').replace('~0', '~')
                    target = target[int(key)] if isinstance(target, list) else target[key]
                return resolve(target)
            return {key: resolve(item) for key, item in value.items()}
        if isinstance(value, list):
            return [resolve(item) for item in value]
        return value

    return resolve(root)


def _expand_tables(value):
    if isinstance(value, dict):
        if set(value) == {'columns', 'rows'}:
            return [{key: _expand_tables(item) for key, item in zip(value['columns'], row)}
                    for row in value['rows']]
        return {key: _expand_tables(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_expand_tables(item) for item in value]
    return value


class CompactRequestTest(unittest.TestCase):
    def test_reconstructs_history_and_cse_after_existing_alias_pass(self):
        from r33a.compact import compact_request

        request, cse = _request_and_cse()
        expected = augment_request(request, cse_enabled=True, cse=cse)
        compact = compact_request(request, cse)
        actual = _resolve_aliases(compact_view(compact))
        for key in ('history', 'feedback'):
            actual[key] = _expand_tables(actual[key])
            env = actual['compiler_semantic_environment']
            env[key] = _expand_tables(env[key])
        self.assertEqual(actual, expected)
        scan(compact['compiler_semantic_environment'])

    def test_reduces_the_frozen_deduplicated_wire_for_long_history(self):
        from r33a.compact import compact_request

        request, cse = _request_and_cse()
        frozen = compact_view(augment_request(request, cse_enabled=True, cse=cse))
        compact = compact_view(compact_request(request, cse))
        self.assertLess(token_count(compact), token_count(frozen))
        self.assertLess(len(wire(compact)), len(wire(frozen)))
        self.assertIn('columns', compact['history']['global_ledger'])

    def test_does_not_expand_lexical_count_for_short_history(self):
        from r33a.compact import compact_request

        request, cse = _request_and_cse(rounds=2)
        frozen = compact_view(augment_request(request, cse_enabled=True, cse=cse))
        compact = compact_view(compact_request(request, cse))
        self.assertLessEqual(token_count(compact), token_count(frozen))

    def test_is_deterministic_with_either_base_and_keeps_current_action_contract(self):
        from r33a.compact import compact_request

        request, cse = _request_and_cse(rounds=0)
        request_before, cse_before = deepcopy(request), deepcopy(cse)
        preaugmented = augment_request(request, cse_enabled=True, cse=cse)
        result = compact_request(request, cse)
        self.assertEqual(wire(result), wire(compact_request(preaugmented, cse)))
        self.assertEqual(wire(result), wire(compact_request(result, cse)))
        for key in ('state_id', 'state_version', 'SCOPE_GROUPS', 'controls', 'response',
                    'grammar', 'active_prefix', 'remaining_budget'):
            self.assertEqual(result[key], request[key])
        self.assertEqual(request, request_before)
        self.assertEqual(cse, cse_before)
        result['SCOPE_GROUPS'][0]['roles'].clear()
        result['compiler_semantic_environment']['identity']['unknown_facts'].clear()
        self.assertEqual(request, request_before)
        self.assertEqual(cse, cse_before)


    def test_nested_tables_keep_original_row_shapes_on_reapplication(self):
        from r33a.compact import compact_request

        request, cse = _request_and_cse(rounds=0)
        request['cohort_feedback'] = [
            {'first_observed_status': {'classification': 'UNKNOWN', 'reason': str(i)},
             'second_observed_status': {'classification': None, 'reason': str(i + 1)}}
            for i in range(5)
        ]
        request['idempotence_feedback'] = {
            'members': [{'index': 0, 'status': None}, {'index': 1}, {'index': 2, 'status': 'UNKNOWN'}],
        }
        result = compact_request(request, cse)
        self.assertIn('columns', result['cohort_feedback'])
        self.assertEqual(result, compact_request(result, cse))
        self.assertEqual(_expand_tables(result['cohort_feedback']), request['cohort_feedback'])
        self.assertEqual(result['idempotence_feedback'], request['idempotence_feedback'])


if __name__ == '__main__':
    unittest.main()
