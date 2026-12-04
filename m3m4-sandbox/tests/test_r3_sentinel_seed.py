import json

from scripts.run_r3_1c import main


def test_seed_cli_only_overrides_run_seed(capsys):
    main(['--stage', 'sentinel'])
    baseline = json.loads(capsys.readouterr().out)
    assert [r['seed'] for r in baseline['runs']] == [101, 101]
    main(['--stage', 'sentinel', '--seed', '102'])
    overridden = json.loads(capsys.readouterr().out)
    assert [r['seed'] for r in overridden['runs']] == [102, 102]
    for run in overridden['runs']:
        run['seed'] = 101
    assert overridden == baseline
