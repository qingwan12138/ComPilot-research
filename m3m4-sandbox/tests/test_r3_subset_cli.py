import json
import pytest
from scripts.run_r3_1c import main


def test_subset_preserves_order_seed_and_budgets(capsys):
    main(['--stage','remaining','--seed','102'])
    full=json.loads(capsys.readouterr().out)
    main(['--stage','remaining','--seed','102','--kernels','cholesky','seidel-2d'])
    subset=json.loads(capsys.readouterr().out)
    full['runs']=[r for r in full['runs'] if r['kernel'] in ('seidel-2d','cholesky')]
    assert subset==full


@pytest.mark.parametrize('names',[['2mm'],['gemm'],['atax','atax']])
def test_subset_rejects_out_of_stage_or_duplicates(names):
    with pytest.raises(ValueError):
        main(['--stage','remaining','--kernels',*names])
