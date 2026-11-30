import json
from pathlib import Path
import unittest

from m3_search.program_features import (extract_program_features, temporal_macro_hint,
    temporal_parallel_violation, temporal_proposal_violation)

SANDBOX = Path(__file__).resolve().parents[1]
ARCHIVE = SANDBOX / 'pilot-c9i-multiseed/runs/C'


def fixture(kernel):
    return json.loads((ARCHIVE / (kernel + '-MEDIUM-s11') / 'program.json').read_text())


class Features(unittest.TestCase):
    def test_stage_edges(self):
        dag = extract_program_features(fixture('3mm'))
        self.assertEqual((dag['stage_count'], dag['m4_enabled']), (3, True))
        self.assertEqual(len(dag['stage_edges']), 2)
        single = extract_program_features(fixture('gemm'))
        self.assertEqual((single['stage_count'], single['m4_enabled']), (1, False))

    def test_unknown_and_mixed(self):
        self.assertIsNone(extract_program_features({})['stage_count'])
        doc = fixture('3mm')
        del doc['annotations']['computations']['E']['accesses']
        self.assertFalse(extract_program_features(doc)['m4_enabled'])
        doc = fixture('3mm')
        reads = doc['annotations']['computations']['E']['accesses']
        reads[:] = [r for r in reads if r['buffer_id'] != 5]
        self.assertIsNone(extract_program_features(doc)['stage_count'])

    def test_temporal(self):
        doc = fixture('fdtd-2d')
        # Rename iterator and computation IDs everywhere including access relations.
        import re
        doc = json.loads(re.sub(r'\bt\b', 'epoch', json.dumps(doc)).replace('comp03','comp99'))
        f = extract_program_features(doc)
        self.assertFalse(f['m4_enabled'])
        self.assertIn('comp99.Tile2D(', temporal_macro_hint(f))
        outer = ['comp99.Parallelize(L0)']
        self.assertTrue(temporal_proposal_violation(f, outer))
        self.assertIsNone(temporal_proposal_violation(f, ['comp99.Parallelize(L1)']))
        self.assertIsNone(temporal_proposal_violation(f, ['comp99.Interchange(L0,L1)', *outer]))
        self.assertTrue(temporal_proposal_violation(f, ['comp99.Tile2D(L1,L2,8,8)', *outer]))
        for role, expected in [('epoch', True), ('epoch.outer', True), ('i_m', False)]:
            bound = {'skeleton_witness': {'actions': [
                {'op': 'Parallelize', 'iterators': ['hz_out/' + role]}]}}
            self.assertEqual(bool(temporal_parallel_violation(f, bound)), expected)
        for row in doc['annotations']['computations'].values():
            row['accesses'] = []
        self.assertFalse(temporal_macro_hint(extract_program_features(doc)))

    def test_actual_frozen_parser(self):
        import os
        import subprocess
        import sys
        doc = fixture('fdtd-2d')
        example = temporal_macro_hint(extract_program_features(doc)).splitlines()[-1]
        parser = SANDBOX.parent / 'feasibility-v1.1/P0.5/planner'
        verify = ("from protocol import commands; import sys; actions=commands(sys.argv[1]); "
                  "assert len(actions) == 3; assert all(a.op == 'Tile2D' for a in actions)")
        subprocess.run([sys.executable, '-B', '-c', verify, example], cwd=parser, check=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))

    def test_identity_or_overwrite_has_no_time_witness(self):
        doc = fixture('fdtd-2d')
        for n, row in doc['annotations']['computations'].items():
            expr = row['simplified_expression_representation']
            if expr['expr_type'] == 'sub':
                row['simplified_expression_representation'] = expr['children'][0]
        self.assertIsNone(extract_program_features(doc)['time_axis'])

    def test_dag_uses_buffer_identity_and_not_kernel_symbols(self):
        import re
        doc = fixture('3mm')
        tokens = list(doc['annotations']['computations']) + list(doc['annotations']['iterators'])
        substitutions = {name: 'renamed_' + str(i) for i, name in enumerate(tokens)}
        pattern = re.compile(r'\b(?:' + '|'.join(map(re.escape, tokens)) + r')\b')
        renamed = json.loads(pattern.sub(lambda m: substitutions[m[0]], json.dumps(doc)))
        result = extract_program_features({'annotations': renamed['annotations'], 'ids': renamed['ids']})
        self.assertEqual(result['graph_kind'], 'producer_dag')
        self.assertEqual(result['stage_edges'], [[4, 6], [5, 6]])

    def test_shared_root_without_cross_stage_edges(self):
        doc = fixture('fdtd-2d')
        for row in doc['annotations']['computations'].values():
            row['accesses'] = [a for a in row['accesses'] if a['buffer_id'] == row['write_buffer_id']]
        result = extract_program_features(doc)
        self.assertEqual((result['graph_kind'], result['stage_count']), ('unknown', None))
        self.assertFalse(result['m4_enabled'])
