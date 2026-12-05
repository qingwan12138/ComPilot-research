import json

import pytest

from phase2_g.messages import WindowedPost, read_bdouble
from r33a.online import OnlineSession
from r33a.pilot import ARMS, frozen_plan
from scripts.validate_r33a_dev_menu import load_root


class TinyTokenizer:
    def __init__(self, tokens=100):
        self.tokens = tokens

    def apply_chat_template(self, messages, **opts):
        assert opts['tokenize'] and opts['add_generation_prompt']
        return [0] * self.tokens


class MockBackend:
    def __init__(self):
        self.certified = []
        self.finished = []

    def certify(self, parent, response, *, record_receipt):
        self.certified.append(response)
        receipt = dict(status='CERTIFICATION_REJECTED', physical_cost={},
                       transition=dict(steps=[dict(compiler_receipt=dict(calls=[
                           dict(operation='legality', legality=False)]))]))
        record_receipt(receipt)
        return receipt

    def build(self, *args, **kw):
        pytest.fail('a rejected candidate cannot build')

    evaluate = contract = build

    def finalize(self, incumbent, speedup):
        self.finished.append((incumbent.state_id, speedup))
        return {'status': 'PASS', 'final_confirmed_speedup': 1.0}


def session(arm, replies, *, tokens=100, root_access=None):
    state, _, _ = load_root('gemm')
    events, posts = [], []
    backend = MockBackend()

    def send(payload):
        posts.append(payload)
        content = next(replies)
        if callable(content):
            content = content(events[-1], events)
        return {'id': str(len(posts)), 'usage': {'prompt_tokens': tokens, 'completion_tokens': 1},
                'choices': [{'message': {'content': content}, 'finish_reason': 'stop'}]}

    post = WindowedPost(arm='A+G', program='Annotated loop nest: GEMM', bdouble=read_bdouble(),
                        tokenizer=TinyTokenizer(tokens), base_url='http://127.0.0.1:17604/v1',
                        model='p0-qwen', seed=601, send=send)
    obj = OnlineSession(state, backend, post, arm=arm, program_id='gemm',
                        root_access=root_access, sink=events.append)
    return obj, backend, posts, events


def test_frozen_matrix_balances_arm_positions_and_budgets():
    data = frozen_plan()
    runs = data['runs']
    assert [(runs[i]['operator'], runs[i]['seed']) for i in range(0, 12, 3)] == [
        ('gemm', 601), ('jacobi-2d', 601), ('gemm', 701), ('jacobi-2d', 701)]
    assert len({r['run_id'] for r in runs}) == 12
    assert data['totals'] == {'http': 180, 'candidates': 360}
    for i in range(0, 12, 3):
        assert {r['arm'] for r in runs[i:i + 3]} == set(ARMS)
    for position in range(3):
        assert set(r['arm'] for r in runs[position::3]) == set(ARMS)
    assert all(row['size'] == 'MEDIUM' and row['http'] == 15 and row['candidates'] == 30 for row in runs)


@pytest.mark.parametrize('arm', ARMS)
def test_model_stop_uses_finalizer_and_preserves_frozen_accounting(arm):
    obj, backend, posts, events = session(arm, iter(['{"control":"STOP"}']))
    outcome = obj.run()
    assert (outcome['http'], outcome['candidates'], outcome['stop_reason']) == (1, 0, 'MODEL_STOP')
    assert len(backend.finished) == len(posts) == 1
    assert not backend.certified
    assert events[-1]['status'] == 'MECHANISM_RUN'
    assert events[-1]['final_confirmed_speedup'] == 1.0


def test_invalid_reply_is_charged_and_reissued_with_new_ticket_then_lineage():
    def select(_, events):
        menu = [event['menu'] for event in events if event['status'] == 'ACTION_MENU'][-1]
        return json.dumps({'action_id': next(row['action_id'] for row in menu['actions']
                                             if row['family'] == 'Tile')})

    obj, backend, posts, events = session('Menu', iter(['{"action_id":"A404"}', select, '{"control":"STOP"}']))
    result = obj.run()
    assert result['http'] == 3 and result['candidates'] == len(backend.certified) > 1
    assert not any(result['costs'][x] for x in 'BVE')
    menus = [x['menu'] for x in events if x['status'] == 'ACTION_MENU']
    assert len({m['menu_id'] for m in menus}) == 3
    assert menus[0]['audit']['menu_digest'] == menus[1]['audit']['menu_digest']
    assert [p['seed'] for p in posts] == [601, 602, 603]
    assert all(m['menu_id'] in post['messages'][1]['content'] for m, post in zip(menus, posts, strict=True))
    processed = [x for x in events if x['status'] == 'CANDIDATE_FINISHED']
    assert len(processed) == result['candidates']
    assert all(x['lineage']['menu_id'] == menus[1]['menu_id'] and
               x['result']['lineage'] == x['lineage'] for x in processed)
    metrics = events[-1]
    assert metrics['events']['INVALID_ACTION_ID'] == 1
    assert metrics['events']['NATIVE_REJECTED'] == len(processed)
    assert sum(metrics['action_id_selections'].values()) == 1
    assert metrics['repeated_menu_digests'] >= 1
    assert metrics['history_filtered'] >= 1


@pytest.mark.parametrize('arm', ARMS)
def test_final_window_blocks_7681_before_post(arm):
    obj, backend, posts, events = session(arm, iter([]), tokens=7681)
    result = obj.run()
    assert result['stop_reason'] == 'CONTEXT_BUDGET_EXHAUSTED'
    assert result['http'] == result['candidates'] == 0
    assert not posts and not backend.certified and len(backend.finished) == 1
    assert [x['after_tokens'] for x in events if x['status'] == 'CONTEXT_WINDOW'] == [7681]


def test_empty_menu_finalizes_without_spending_http(monkeypatch):
    import r33a.protocol
    build = r33a.protocol.build_menu

    def empty(*args, **kw):
        menu = build(*args, **kw)
        menu['actions'] = []
        return menu

    monkeypatch.setattr(r33a.protocol, 'build_menu', empty)
    online, backend, posts, events = session('Menu', iter([]))
    assert online.run()['stop_reason'] == 'MENU_EMPTY'
    assert len(backend.finished) == 1 and not posts and not backend.certified
    assert events[-1]['events']['MENU_EMPTY'] == 1


@pytest.mark.parametrize('invalid', [
    '{"action_id":"A1","control":"STOP"}',
    '{"action_id":"A1","action_id":"A1"}',
    '{"control":"APPLY_DELTA","deltas":["comp00.Parallelize(L0)"]}',
    "\x60\x60\x60json\n{\"action_id\":\"A1\"}\n\x60\x60\x60",
])
def test_menu_does_not_repair_free_dsl_fences_or_duplicate_keys(invalid):
    online, backend, posts, events = session('Menu', iter([invalid, '{"control":"STOP"}']))
    result = online.run()
    assert (result['http'], result['candidates'], len(backend.certified)) == (2, 0, 0)
    assert events[-1]['events']['INVALID_ACTION_ID'] == 1


def test_menu_rejects_stale_and_consumed_ticket_through_shared_adapter():
    online, backend, _, events = session('Menu', iter([]))
    online.request()
    old = online.menu.offer(online.f.manager.states[online.f.manager.active_state], online.metrics.cse)
    online.menu.reserve_http(old['menu_id'])
    callbacks = {name: getattr(backend, name) for name in ('certify', 'build', 'evaluate', 'contract')}
    assert online.menu.apply('{"action_id":"invalid"}', request_menu_id=old['menu_id'],
                             **callbacks)['status'] == 'INVALID_ACTION_ID'
    new = online.menu.offer(online.f.manager.states[online.f.manager.active_state], online.metrics.cse)
    online.menu.reserve_http(new['menu_id'])
    assert online.menu.apply('{"action_id":"A1"}', request_menu_id=old['menu_id'],
                             **callbacks)['status'] == 'INVALID_ACTION_ID'
    assert online.menu.apply('{"control":"STOP"}', request_menu_id=new['menu_id'],
                             **callbacks)['status'] == 'MODEL_STOP'
    assert online.menu.apply('{"action_id":"A1"}', request_menu_id=new['menu_id'],
                             **callbacks)['status'] == 'INVALID_ACTION_ID'
    assert online.f.budget.http == 2 and online.f.budget.candidates == 0
    assert not backend.certified


def test_at_hard_limit_dispatches_once_then_finalizes():
    online, _, posts, _ = session('Menu', iter(['{"control":"STOP"}']), tokens=7680)
    result = online.run()
    assert result['http'] == len(posts) == 1
    assert posts[0]['max_tokens'] == 512


def test_all_arms_use_same_bound_facts_and_free_protocol_is_unchanged():
    from r3.root_access import RootAccess
    from test_r3_root_access import inputs

    state, _, _ = load_root('gemm')
    access = RootAccess.bind(state, *inputs(state), state.to_dict())
    events_by_arm, sent = {}, {}
    for arm in ARMS:
        online, _, posts, events = session(arm, iter(['{"control":"STOP"}']), root_access=access)
        online.run()
        events_by_arm[arm] = next(e['cse'] for e in events if e['status'] == 'CSE_REBUILT')
        sent[arm] = posts[0]['messages']
    assert all(events_by_arm[arm] == events_by_arm['C'] for arm in ARMS)
    assert events_by_arm['C']['access']['dependence_status'] == 'ACCESS_METADATA_ONLY'
    system, user = (m['content'] for m in sent['C'])
    source, _, wire = user.rpartition('\n\n{')
    assert 'deltas' in json.loads('{' + wire)['response']
    assert 'Return exactly one JSON object. Allowed controls' in sent['C-Compact'][0]['content']
    assert 'action_id' in sent['Menu'][0]['content']
    assert '"grammar"' not in sent['Menu'][1]['content']
    assert all(m[1]['content'].startswith(source) for m in sent.values())


def test_native_chain_build_verify_measure_advances_state_then_rebuilds_menu(tmp_path):
    from phase2_g.state import State
    from test_r3_1_evidence import evidence

    contract, artifact, measurement, _ = evidence(tmp_path)
    def choose(_, events):
        menu = [e['menu'] for e in events if e['status'] == 'ACTION_MENU'][-1]
        return json.dumps({'action_id': next(x['action_id'] for x in menu['actions'] if x['family'] == 'Tile')})
    online, backend, posts, events = session('Menu', iter([choose, '{"control":"STOP"}']))

    def certify(parent, response, *, record_receipt):
        backend.certified.append(response)
        code = 'mock:' + ','.join(response['deltas'])
        child = State.issued(parent.program, parent.version + 1, parent.tree,
                             dict(operation='legality', legality=True, isl_ast='fixture', schedule=code),
                             prefix=response['deltas'], base_state_id=parent.state_id)
        result = dict(state=child, status='CERTIFIED')
        record_receipt(result)
        return result

    def build(_, *, record_receipt):
        record_receipt(artifact)
        return artifact

    def measure(_, __, *, record_receipt):
        record_receipt(measurement)
        return measurement

    backend.certify = certify
    backend.build = build
    backend.evaluate = measure
    backend.contract = lambda _: contract
    result = online.run()
    menus = [event['menu'] for event in events if event['status'] == 'ACTION_MENU']
    assert len(posts) == 2 and result['candidates'] > 1
    assert result['costs']['B'] == result['candidates'] and result['costs']['V'] == result['costs']['E'] == 1
    assert menus[0]['binding']['state_id'] != menus[1]['binding']['state_id']
    assert menus[0]['menu_id'] != menus[1]['menu_id']
    assert backend.finished[0][0] == menus[1]['binding']['state_id']
    assert backend.finished[0][1] == 2.0


def test_failed_finalizer_and_invalid_measurement_fail_closed(tmp_path):
    from phase2_g.state import State
    from test_r3_1_evidence import evidence

    def choose(_, events):
        menu = [e['menu'] for e in events if e['status'] == 'ACTION_MENU'][-1]
        return json.dumps({'action_id': menu['actions'][0]['action_id']})

    online, backend, _, events = session('Menu', iter(['{"control":"STOP"}']))
    backend.finalize = lambda *_: {'status': 'FAIL'}
    with pytest.raises(RuntimeError, match='Finalizer failed'):
        online.run()
    assert [e for e in events if e['status'] == 'RUN_FINISHED'][0]['result']['status'] == 'FAIL'

    contract, artifact, _, _ = evidence(tmp_path)
    online, backend, posts, events = session('Menu', iter([choose]))
    def certify(parent, response, *, record_receipt):
        canonical = 'mock:invalid'
        child = State.issued(parent.program, 1, parent.tree,
                             dict(operation='legality', legality=True, isl_ast='fixture', schedule=canonical),
                             prefix=response['deltas'], base_state_id=parent.state_id)
        return dict(state=child, status='CERTIFIED')

    backend.certify = certify
    backend.build = lambda _, **kw: artifact
    backend.evaluate = lambda *_args, **kw: dict(V=1, E=0, validation_status='INVALID')
    backend.contract = lambda _: contract
    with pytest.raises(RuntimeError, match='VALIDATION_INVALID'):
        online.run()
    assert len(posts) == 1 and not backend.finished
    assert [e for e in events if e['status'] == 'CANDIDATE_FINISHED'][-1]['result']['lineage']


def test_truncated_menu_reply_cannot_execute_even_with_valid_prefix():
    online, backend, posts, events = session('Menu', iter(['{"control":"STOP"}']))
    send = online.post.transport.send
    def length_then_stop(payload):
        online.post.transport.send = send
        posts.append(payload)
        return {'usage': {'prompt_tokens': 100, 'completion_tokens': 512}, 'choices': [
            {'finish_reason': 'length', 'message': {'content': '{"action_id":"A1"}'}}]}
    online.post.transport.send = length_then_stop
    result = online.run()
    assert result['http'] == 2 and result['candidates'] == 0 and not backend.certified
    assert events[-1]['events']['INVALID_ACTION_ID'] == 1
    assert [x['receipt']['finish_reason'] for x in events if x['status'] == 'POST_FINISHED'] == ['length', 'stop']


def test_http_and_candidate_hard_caps_finalize():
    invalid, backend, posts, _ = session('Menu', iter(['{"action_id":"A404"}'] * 15))
    result = invalid.run()
    assert (result['http'], result['candidates'], result['stop_reason']) == (15, 0, 'HTTP_BUDGET_EXHAUSTED')
    assert len(posts) == 15 and len(backend.finished) == 1
    def select(_, events):
        menu = [e['menu'] for e in events if e['status'] == 'ACTION_MENU'][-1]
        return json.dumps({'action_id': next(x['action_id'] for x in menu['actions'] if x['family'] == 'Tile')})
    limited, backend, posts, _ = session('Menu', iter([select]))
    limited.f.budget.candidates = 29
    result = limited.run()
    assert (result['http'], result['candidates'], result['stop_reason']) == (1, 30, 'CANDIDATE_BUDGET_EXHAUSTED')
    assert len(posts) == len(backend.certified) == len(backend.finished) == 1


@pytest.fixture(scope='module')
def actual_tokenizer():
    from r3.tokenizer import load
    tokenizer, receipt = load()
    if tokenizer is None:
        pytest.skip('hash-pinned local Qwen2.5-Coder-7B tokenizer is not provisioned')
    assert receipt['revision'] == 'c03e6d358207e414f1eca0bb1891e29f1db0e242'
    return tokenizer


@pytest.mark.parametrize('arm', ARMS)
def test_exact_final_payload_with_real_pinned_tokenizer_and_mock_post(arm, actual_tokenizer):
    from r3.tokenizer import count
    obj, backend, posts, events = session(arm, iter(['{"control":"STOP"}']))
    obj.post.tokenizer = obj.post.post.tokenizer = actual_tokenizer
    result = obj.run()
    assert result['http'] == len(posts) == 1
    measured = count(actual_tokenizer, posts[0]['messages'])
    assert 0 < measured <= 7680 and posts[0]['max_tokens'] == 512
    assert measured == next(e['after_tokens'] for e in events if e['status'] == 'CONTEXT_WINDOW')
    assert measured == next(e['prepared']['input_tokens'] for e in events if e['status'] == 'POST_STARTED')
    assert events[-1]['full_input_tokens'] == [measured]


def test_same_state_repeated_canonical_candidate_is_counted():
    reply = json.dumps(dict(control='APPLY_DELTA', base_state_id='S0', state_version=0,
                            deltas=['comp00.Reverse(@S0.comp00.i)']))
    obj, _, _, events = session('C', iter([reply, reply, '{"control":"STOP"}']))
    obj.run()
    metrics = events[-1]
    assert (metrics['comparable_candidate_actions'], metrics['same_state_repeated_actions'],
            metrics['same_state_repeat_rate']) == (2, 1, 0.5)
