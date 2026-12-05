"""Offline finite-domain regression of the sealed efc1b32 coordinate witness.

No native process: evaluate only the generated arithmetic expression with a
restricted Python AST (mod has term precedence), against the recorded integer
constraints. This is not a substitute for a fresh native acceptance run.
"""
import ast
import json
from pathlib import Path
import pytest
from test_r3_unroll_origin import coordinates


def evaluate(expr, value):
    node = ast.parse(expr.replace('mod', '%'), mode='eval').body
    def visit(n):
        if isinstance(n, ast.Constant) and type(n.value) is int: return n.value
        if isinstance(n, ast.Name) and n.id == 'x1': return value
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub): return -visit(n.operand)
        if isinstance(n, ast.BinOp):
            a, b = visit(n.left), visit(n.right)
            if isinstance(n.op, ast.Sub): return a - b
            if isinstance(n.op, ast.Mod): return a % b
        raise AssertionError('unexpected generated grammar: ' + ast.dump(n))
    return visit(node)


def test_real_native_receipt_modulo_operand():
    data = json.loads(Path(__file__).with_name('test_r3_unroll_native_efc1b32.json').read_bytes())
    assert data['factory']['version'] == 'r3.2-unroll-origin-v2'
    assert data['factory']['manifest']['files']['coordinates.py'] == 'f3506d89cd70d4445a4a94d5b1693310b16203b9471792f3a5b5928ff7cfb1aa'
    assert data['factory']['root_construction_calls'] == [{'actions': 0, 'canonical': ''}]
    receipt = data['compiler_receipt']
    assert receipt['status'] == 'rebind_required'
    assert receipt['calls'][1]['legality'] is True
    step = receipt['steps'][0]
    origin = step['unroll_coordinate_origins']['comp_A_out']
    assert origin['lower'] == 1 and origin['source'] == 'certified_previous_schedule_map'
    prior = origin['previous']
    assert prior == receipt['calls'][0]['native_maps']['comp_A_out']
    assert prior == '{ comp_A_out[t4, t5, t6] -> [t = t4, i = t5, j = t6] : 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 }'
    actual = step['native_maps']['comp_A_out']
    assert actual == '{ comp_A_out[t4, t5, t6] -> [t = t4, t22, t24, j = t6] : (1 + t5 + t24) mod 2 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 and -2 + t5 <= 2t22 < t5 and 0 <= t24 <= 1 }'
    old = step['coordinate_proofs']['comp_A_out']['expected_change']
    assert old == '{ [x0,x1,x2] -> [x0,floor((x1-(1))/2),(x1-(1) mod 2),x2] }'
    assert evaluate('(x1-(1) mod 2)', 3) == 2  # first mismatch: native residue is zero
    generated = coordinates().coordinate_change(3, 'Unroll', [1], [2], unroll_lower=1)
    inner = generated.split('-> [', 1)[1].split(',')[2]
    # Every point on the transformed axis; t4 and t6 are unchanged on both sides.
    for i in range(1, 399):
        q = (i - 1) // 2
        native_r = next(r for r in range(2) if (1 + i + r) % 2 == 0)
        assert -2 + i <= 2*q < i
        assert evaluate(inner, i) == native_r


@pytest.mark.parametrize('lower', [0, 1, -7, 20])
@pytest.mark.parametrize('factor', [2, 16, 64, 199])
def test_generated_inner_uses_whole_shifted_operand(lower, factor):
    change = coordinates().coordinate_change(3, 'Unroll', [1], [factor], unroll_lower=lower)
    inner = change.split('-> [', 1)[1].split(',')[2]
    for i in range(lower, lower + 398):
        assert evaluate(inner, i) == (i - lower) % factor


def test_wrong_origin_still_disagrees_with_native_map():
    change = coordinates().coordinate_change(3, 'Unroll', [1], [2], unroll_lower=0)
    inner = change.split('-> [', 1)[1].split(',')[2]
    assert all(evaluate(inner, i) != (i-1) % 2 for i in range(1, 399))
