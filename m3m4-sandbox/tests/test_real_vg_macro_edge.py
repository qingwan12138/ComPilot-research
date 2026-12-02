"""Cross-check the captured real VG run, including explicitly unresolved sides."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import pytest

from m3_search.controller import derive_skeleton
from m3_search.diff_step import edit_witnesses, macro_diff, replay

ROOT = Path(__file__).resolve().parents[1]


def test_frozen_full_schedule_native_results():
    data = json.loads((ROOT/'reports/real-vg-macro-edge-verify.json').read_text())
    assert data['E'] == data['model_requests'] == 0
    source = ROOT.parent / 'P0.6-final/vg/binding.py'
    assert hashlib.sha256(source.read_bytes()).hexdigest() == data['vg_sha256']
    cases = {r['label']: r for r in data['cases']}
    assert {r['edit_count'] for r in cases.values() if r['origin']=='historical'} >= {2,3,6,12}
    assert {r['edit_count'] for r in cases.values() if r['witness_verified']} >= {2,3,6,12}
    assert cases['native-illegal']['proposal_binding']['status'] == 'illegal'
    assert False in cases['native-illegal']['proposal_binding']['native_results']
    assert cases['ambiguous-repeated']['ambiguous_sides'] > 0
    assert cases['combined-solved']['witness_verified']
    for r in cases.values():
        old,new = r['parent_binding'],r['proposal_binding']
        left = r['parent'].split('+') if r['parent'] else []
        right = r['proposal'].split('+') if r['proposal'] else []
        assert replay(left,r['edits']) == right
        if r['witness_verified']:
            parent = SimpleNamespace(active_schedule=left,bound_actions=old['skeleton_witness']['actions'],
                                     workload_key=new['skeleton_witness']['workload'])
            derive_skeleton(parent,new,right)
            assert edit_witnesses(parent,new,macro_diff(left,right).edits) == r['edit_witnesses']
            for bound,schedule in [(old,left),(new,right)]:
                assert bound['status'] == 'accepted'
                assert [a['dsl'] for a in bound['skeleton_witness']['actions']] == schedule
                assert bound['native_results'] and all(bound['native_results'])
        else:
            assert not (old['ok'] and new['ok'])
    kinds = {e['kind'] for r in cases.values() if r['witness_verified'] for e in r['edits']}
    assert kinds == {'ADD','DELETE','REPLACE','PARAMETERS'}

def test_invalid_parent_repair_excluded_from_macro_edge_denominator():
    data = json.loads((ROOT/'reports/real-vg-macro-edge-verify.json').read_text())
    cases = {r['label']: r for r in data['cases']}
    assert cases['delete']['classification'] == 'REPAIR_FROM_INVALID_PARENT'
    assert cases['delete']['parent_binding']['status'] == 'illegal'
    assert cases['delete']['proposal_binding']['ok']
    assert cases['repeated-delete']['classification'] == 'VALID_PARENT'
    assert cases['repeated-delete']['witness_verified']
    assert data['repair_from_invalid_parent_pairs'] == 1
    assert data['valid_parent_pairs'] == len(cases) - 1
    assert data['valid_parent_pairs_verified'] == sum(
        r['witness_verified'] for r in cases.values() if r['parent_binding']['ok'])


def test_report_identifies_prebuilt_binaries_and_sources():
    data = json.loads((ROOT/'reports/real-vg-macro-edge-verify.json').read_text())
    if not all(Path(entry[field]).is_file() for entries in data['diagnostics'].values()
               for entry in entries.values() for field in ('executable','source')):
        pytest.skip("historical /tmp native binaries are not bundled; requires original Linux evidence host")
    markdown = (ROOT/'reports/real-vg-macro-edge-verify.md').read_text()
    workloads = {f"{row['kernel']}-{row['size']}" for row in data['cases']}
    assert set(data['diagnostics']) == workloads
    for workload, entries in data['diagnostics'].items():
        assert set(entries) == {'Native Server', 'Coordinate Witness'}
        for kind, entry in entries.items():
            binary = Path(entry['executable'])
            cpp = Path(entry['source'])
            assert binary.read_bytes()[:4] == b'\x7fELF'
            assert cpp.suffix == '.cpp'
            binary_hash = hashlib.sha256(binary.read_bytes()).hexdigest()
            cpp_hash = hashlib.sha256(cpp.read_bytes()).hexdigest()
            assert (binary_hash, cpp_hash) == (entry['executable_sha256'], entry['source_sha256'])
            assert f'| {workload} | {kind} | `{binary_hash}` | `{cpp_hash}` |' in markdown


def test_report_preserves_frozen_binding_error_receipts():
    cases = json.loads((ROOT/'reports/real-vg-macro-edge-verify.json').read_text())['cases']
    outcomes = set()
    for case in cases:
        for side in ('parent', 'proposal'):
            receipt = case[side + '_binding']
            if receipt['ok']:
                continue
            outcomes.add(receipt['outcome'])
            assert receipt['outcome'] == receipt['status']
            assert receipt['proposal'] == case[side]
            assert receipt['state'] and receipt['reason']
            assert receipt['failed_action'] == len(receipt['steps'])
            assert receipt['native_results'] == [c.get('legality') for c in receipt['calls']]
            assert receipt['completed_prefix'] == [
                s['action'] for s in receipt['steps'] if 'after' in s]
    assert outcomes == {'illegal', 'rebind_required'}
