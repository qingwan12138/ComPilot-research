from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from phase2_g.messages import WindowedPost, read_bdouble
from r3.root_access import RootAccess
from r33a.pilot import RunResources, file_hash, frozen_plan, run_batch, runtime_identity
from scripts.validate_r33a_dev_menu import load_root
from test_r3_root_access import inputs
from test_r33b_online import MockBackend, TinyTokenizer


def mock_batch(tmp_path, *, changed_elf=None, changed_root=None, final_mismatch=None, change_boot=None):
    roots = {op: load_root(op)[0] for op in ('gemm', 'jacobi-2d')}
    plan = frozen_plan()
    journal, posts, access_calls = [], [], []
    boot = ['mock-boot']

    def fake_resources(spec, name):
        folder = tmp_path / name
        folder.mkdir()
        elf = folder / 'unoptimized.so'
        suffix = '-changed' if spec['index'] == changed_elf and name.startswith('run') else ''
        elf.write_bytes(f'\x7fELF:{spec["operator"]}/{spec["seed"]}{suffix}'.encode())
        digest = file_hash(elf)
        elf_record = SimpleNamespace(path=elf, intact=lambda: file_hash(elf) == digest,
            key=SimpleNamespace(artifact=SimpleNamespace(so_sha256=digest)), evidence={'parallel': False})
        state = roots[spec['operator']]
        p,k,v = inputs(state)
        if spec['index'] == changed_root and name.startswith('run'):
            p['annotations']['computations'][next(iter(p['annotations']['computations']))]['accesses'][0]['access_str'] = 'A[j,i]'
        access = RootAccess.bind(state, p, k, v, state.to_dict())
        assert access.audit['status'] == 'BOUND'
        backend = MockBackend()
        backend.root_access = access
        runtime = SimpleNamespace(root_state=state, contract={'paired_baseline': digest},
            baseline=(elf_record, {'validation_status': 'VALID'}, {}),
            b=SimpleNamespace(kernel=spec['operator'], size=spec['size'], seed=spec['seed']))

        def send(payload):
            posts.append(spec['run_id'])
            if spec['index'] == change_boot:
                boot[0] = 'reboot'
            return {'usage': {'prompt_tokens': 100, 'completion_tokens': 1}, 'choices': [
                {'finish_reason': 'stop', 'message': {'content': '{"control":"STOP"}'}}]}

        def final(incumbent, speedup):
            assert (incumbent.state_id, speedup) == (state.state_id, 1.0)
            return dict(status='PASS', baseline_sha256='0' * 64 if spec['index'] == final_mismatch else digest,
                        final_confirmed_speedup=1.0)

        backend.finalize = final
        post = WindowedPost(arm='A+G', program='Same source within group', bdouble=read_bdouble(),
                            tokenizer=TinyTokenizer(), base_url='http://127.0.0.1:17604/v1',
                            model='p0-qwen', seed=spec['seed'], send=send)
        return RunResources(runtime, backend, post, folder, journal.append)

    accepted = {}
    for spec in plan['runs'][::3]:
        r = fake_resources(spec, f'approved-{spec["group"]}')
        accepted[str(spec['group'])] = runtime_identity(r.runtime, r.backend, r.folder, boot[0])

    @contextmanager
    def open_run(spec):
        r = fake_resources(spec, f'run-{spec["index"]}')
        obj = r.backend.root_access
        real = obj.record_for
        def record(state):
            access_calls.append((spec['index'], state.state_id))
            return real(state)
        obj.record_for = record
        yield r

    def go():
        return run_batch(plan, 'mock-boot', accepted, open_run, journal.append, get_boot=lambda: boot[0])

    return plan, go, journal, posts, accepted, access_calls


def test_12_run_batch_uses_same_boot_elf_and_rootaccess_and_stops(tmp_path):
    plan, go, events, posts, _, access_calls = mock_batch(tmp_path)
    completed = go()
    assert [r['run']['run_id'] for r in completed] == posts == [r['run_id'] for r in plan['runs']]
    assert events[-1]['status'] == 'BATCH_COMPLETE' and (events[-1]['http'], events[-1]['candidates']) == (12, 0)
    assert len([e for e in events if e['status'] == 'GROUP_COMPLETE']) == 4
    for offset in range(0, 12, 3):
        peer = completed[offset:offset+3]
        assert len({r['baseline']['elf_sha256'] for r in peer}) == 1
        assert len({r['baseline']['root_access_sha256'] for r in peer}) == 1
        assert {r['baseline']['boot_id'] for r in peer} == {'mock-boot'}
    # The first accepted RootAccess of each group supplies the shared snapshot.
    assert access_calls.count((1, completed[0]['baseline']['root_state_id'])) > access_calls.count(
        (2, completed[1]['baseline']['root_state_id']))


@pytest.mark.parametrize('fault,pattern,posted', [
    ('changed_elf', 'elf_sha256', 1),
    ('changed_root', 'root_access_sha256', 1),
    ('final_mismatch', 'Finalizer', 2),
    ('change_boot', 'boot_id', 2),
])
def test_batch_stops_on_shared_baseline_root_boot_or_finalizer_violation(tmp_path, fault, pattern, posted):
    _, go, events, posts, _, _ = mock_batch(tmp_path, **{fault: 2})
    with pytest.raises((ValueError, RuntimeError), match=pattern):
        go()
    assert len(posts) == posted
    assert events[-1]['status'] == 'BATCH_ABORTED'
    assert events[-1]['completed'] == 1


def test_tampered_pinned_elf_is_rejected_before_any_post(tmp_path):
    _, go, events, posts, approved, _ = mock_batch(tmp_path)
    Path(approved['1']['path']).write_bytes(b'\x7fELF:different')
    with pytest.raises(ValueError, match='pinned baseline ELF changed'):
        go()
    assert not posts
    assert events[-1]['status'] == 'BATCH_ABORTED'


def test_cli_check_only_reports_frozen_plan(monkeypatch, capsys):
    import json
    from scripts import run_r3_3b
    def never(*args, **kw):
        pytest.fail('offline CLI must not initialize native, HTTP or model resources')
    monkeypatch.setattr(run_r3_3b, 'live', never)
    monkeypatch.setattr(run_r3_3b, 'configure', never)
    run_r3_3b.main(['--check'])
    checked = json.loads(capsys.readouterr().out)
    assert checked['status'] == 'PASS' and checked['execute'] is False
    assert checked['plan'] == frozen_plan()


def test_live_cli_preflight_and_execution_admission_are_separate(tmp_path, monkeypatch):
    from contextlib import nullcontext
    import json

    from phase2_g import runner, stage1d_environment as env
    from r3 import tokenizer
    from r33a import pilot
    from scripts import run_r3_3b as cli

    snapshot = tmp_path / 'snapshot'
    snapshot.mkdir()
    (snapshot / 'target_profile.yaml').write_text('target_profile: {}', encoding='utf8')
    pilot_dir = tmp_path / 'pilot'
    (pilot_dir / 'native-work').mkdir(parents=True)
    (pilot_dir / 'native-work/execution_profile.yaml').write_text(
        'execution_profile:\n  primary_cpu: 4\n  cpu_affinity: [4, 2, 6, 0]\n', encoding='utf8')
    weights = json.loads((cli.SANDBOX / 'r3/r32a.frozen.json').read_bytes())['effective_config']['model']['fingerprints']
    monkeypatch.setattr(env, 'hardware', lambda: {'boot_id': 'test-boot'})
    monkeypatch.setattr(env, 'check_hardware', lambda hw, _: {'actual': hw})
    monkeypatch.setattr(env, 'model_identity', lambda _: {'weight_sha256': weights})
    monkeypatch.setattr(env, 'library_identity', lambda _: {'test': 'libraries'})
    monkeypatch.setattr(env, 'toolchain_identity', lambda _: {'test': 'toolchain'})
    monkeypatch.setattr(env, 'frozen_input_identity', lambda _: {'test': 'inputs'})
    monkeypatch.setattr(env, 'flock_check', lambda *_a, **_kw: {'status': 'PASS'})
    monkeypatch.setattr(runner, '_exclusive_native_run', lambda _: nullcontext())
    monkeypatch.setattr(pilot, 'boot_id', lambda: 'test-boot')
    monkeypatch.setattr(tokenizer, 'load', lambda _: (TinyTokenizer(), {
        'model': pilot.MODEL['repo'], 'revision': pilot.MODEL['revision']}))
    opened, searches = [], []

    @contextmanager
    def mock_native(args, spec, tok, *, preflight=False):
        assert preflight, 'execution must use run_batch'
        opened.append(spec['group'])
        yield SimpleNamespace(runtime=spec, backend=None, folder=args.out)

    def mock_identity(spec, _backend, _folder, boot):
        return {'boot_id': boot, 'elf_sha256': str(spec['group'])}

    def mock_search(plan, boot, baselines, factory, sink):
        searches.append((plan, boot, baselines))
        return []

    monkeypatch.setattr(cli, 'resources', mock_native)
    monkeypatch.setattr(pilot, 'runtime_identity', mock_identity)
    monkeypatch.setattr(pilot, 'run_batch', mock_search)
    args = SimpleNamespace(snapshot=snapshot, pilot=pilot_dir, out=tmp_path / 'preflight',
                           tokenizer=None, minimum_free_gib=0, preflight=True)
    cli.live(args, frozen_plan(), 'reviewed')
    assert opened == [1, 2, 3, 4] and not searches
    receipt = args.out / 'r33b-preflight.json'
    accepted = json.loads(receipt.read_bytes())
    assert accepted['status'] == 'PASS' and accepted['model_posts'] == 0
    args.preflight = False
    args.out = tmp_path / 'execute'
    args.preflight_receipt = receipt
    cli.live(args, frozen_plan(), 'reviewed')
    assert len(searches) == 1 and searches[0][2] == accepted['baselines']
    args.out = tmp_path / 'stale-execute'
    with pytest.raises(ValueError, match='preflight receipt'):
        cli.live(args, frozen_plan(), 'different')
    assert len(searches) == 1
