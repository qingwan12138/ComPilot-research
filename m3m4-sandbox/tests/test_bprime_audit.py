from collections import Counter
import json
from pathlib import Path

from scripts.audit_bprime_single_step import END, LABEL, count, verified_parent

ROOT = Path(__file__).resolve().parents[1]


def test_parent_requires_exact_unambiguous_driver_field():
    assert verified_parent(LABEL+'None None'+END, None, None)
    assert not verified_parent('no parent in prompt', None, None)
    assert not verified_parent(LABEL+'None None'+END+LABEL, None, None)
    assert not verified_parent(LABEL+'comp00.Reverse(L0) X'+END, 'comp00.Reverse(L0)', 'Y')


def test_comparable_retains_no_change_and_multi():
    tally=count([{'class':k} for k in ('STOP','PARSE_FAILURE','ADD','NO_CHANGE','NON_SINGLE_STEP_PROPOSAL')])
    assert (tally['all'],tally['comparable'],tally['single'])==(5,3,1)


def test_frozen_receipt_census():
    data=json.loads((ROOT/'reports/bprime-single-step.json').read_text())
    assert Counter(r['cohort'] for r in data['runs'])=={'sealed':6,'interrupted':8}
    proposals=data['proposals']
    assert len(proposals)==len({(r['run'],r['logical_id']) for r in proposals})==390
    assert sum(len(r['raw']) for r in proposals)==393
    assert sum(len(r['initialization']) for r in data['runs'])==12
    assert sum(len(r['intent_only']) for r in data['runs'])==4
    assert sum(r['transaction'] is None for r in proposals)==3
    assert all(r['parent_matches_prompt'] for r in proposals)
    assert all(ref['sha256'] and ref['request_id'] for r in proposals for ref in r['raw'])
    assert count(proposals)==data['totals']['all']

