from copy import deepcopy
import hashlib
import io
import json
import tarfile
import zipfile

import pytest

from scripts import replay_r33a_tokens as replay


def test_trace_loader_authenticates_only_the_pinned_member(monkeypatch):
    recorded = b'{"status":"RUN_FINISHED"}\n'
    other = b'{not JSON and outside the authorized member}'
    compressed = io.BytesIO()
    with tarfile.open(fileobj=compressed, mode='w:gz') as archive:
        for name, data in [(replay.TRACE_MEMBER + '.other', other), (replay.TRACE_MEMBER, recorded)]:
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
    source = io.BytesIO()
    with zipfile.ZipFile(source, 'w') as archive:
        archive.writestr(replay.TRACE_BUNDLE, compressed.getvalue())

    monkeypatch.setattr(replay, 'TRACE_SHA256', hashlib.sha256(recorded).hexdigest())
    assert replay.load_trace(source) == [{'status': 'RUN_FINISHED'}]

    monkeypatch.setattr(replay, 'TRACE_SHA256', '0' * 64)
    with pytest.raises(ValueError, match='fingerprint mismatch'):
        replay.load_trace(source)


def test_frozen_comparator_preserves_complete_messages_and_removes_stop_gate_feedback():
    program = 'Full source text and workload description'
    request = {
        'state_id': 'S3', 'history': {'active_prefix': ['comp00.Parallelize(L0)']},
        'compiler_semantic_environment': {'axis': 'X0'}, 'stop_gate_feedback': 'gate only',
    }
    messages = [
        {'role': 'system', 'content': 'Full compiler prompt'},
        {'role': 'user', 'content': program + '\n\n' + replay.wire(request)},
    ]
    saved = deepcopy(messages)
    frozen, base = replay.frozen_messages(messages)

    assert frozen[0] == messages[0]
    description, user_json = frozen[1]['content'].split('\n\n', 1)
    assert description == program
    assert json.loads(user_json) == {k: v for k, v in request.items() if k != 'stop_gate_feedback'}
    assert base == {k: v for k, v in request.items() if k not in ('stop_gate_feedback', 'compiler_semantic_environment')}
    assert messages == saved


def test_aliases_expand_before_a_projection_can_change_paths():
    request = {
        'history': {'key/with~punctuation': [{'v': 'UNKNOWN'}]},
        'feedback': {'same_as': '/history/key~1with~0punctuation/0'},
        'last_outcome': {'same_as': '/feedback'},
    }

    expanded = replay.expand_aliases(request)

    assert expanded['feedback'] == expanded['last_outcome'] == {'v': 'UNKNOWN'}
    expanded['feedback']['v'] = 'changed'
    assert expanded['last_outcome'] == {'v': 'UNKNOWN'}
    with pytest.raises(ValueError, match='cyclic alias'):
        replay.expand_aliases({'history': {'same_as': '/history'}})


def test_summary_keeps_each_paired_round_and_global_caps_separate():
    rows = [
        {'C': 300, 'C-Compact': 200, 'Menu': 240},
        {'C': 200, 'C-Compact': 100, 'Menu': 120},
        {'C': 9000, 'C-Compact': 7000, 'Menu': 7700},
    ]

    summary = replay.summarize(rows)

    assert summary['C']['total_input_tokens'] == 9500
    assert summary['C-Compact']['over_hard_limit_rounds'] == 0
    assert summary['Menu']['over_hard_limit_rounds'] == 1
    assert summary['Menu']['p95_input_tokens'] == 7700
    assert summary['Menu']['target_range_rounds'] == 0
    assert summary['Menu_vs_C-Compact']['per_round_delta'] == [40, 20, 700]
