"""Offline transaction and denominator tests; no model, compilation or search."""
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
import os
import sys
import unittest
from protocol import ROOT, parse_reply, system_prompt
sys.path.insert(0,str(ROOT/'P0.5/evaluator'))
from loop import HTTPJournal,candidate,read_zframe

class Stub:
    ids={'comp00':['C0']}
    class Tree:
        def get_iterator_of_computation(self,name,level=None):
            return SimpleNamespace(level=0,id=(name,0),name='i',lower_bound=0,upper_bound=4)
    p=SimpleNamespace(tree=Tree())
    def record_reject(self,folder,proposal,outcome,feedback):
        return dict(proposal=proposal,outcome=outcome,feedback=feedback,T=int(outcome not in ('no_proposal','stop','duplicate')))
class TestDriver(unittest.TestCase):
    def test_budget(self):
        state={'seen':[]}
        for text,outcome,t,a in [(None,'no_proposal',0,0),('no program','no_proposal',0,0),
                                 ('<schedule>comp00.Spin(L0)</schedule>','format_invalid',1,1),
                                 ('<schedule>comp00.Spin(L0)</schedule>','duplicate',0,1),
                                 ('<schedule>STOP</schedule>','stop',0,0),
                                 ('TUNE_PARAMETERS\ncomp00.Unroll(L0,2)','decision_invalid',1,1)]:
            row=candidate(Stub(),Path('.'),text,None,state)
            self.assertEqual((row['record']['outcome'],row['record']['T'],row['A']),(outcome,t,a))
            self.assertIn('comp00',row['feedback'])
            self.assertIn('L0',row['feedback'])
            state['seen'].extend(row['newkeys'])
    def test_request_replay(self):
        parent=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/planner')
        parent.mkdir(exist_ok=True,parents=True)
        with TemporaryDirectory(dir=parent) as t:
            root=Path(t)
            def fake(payload):
                capped=payload['max_tokens']==1024
                return 200,{},dict(id='api-123',usage={'prompt_tokens':31,'completion_tokens':41},
                                   choices=[{'finish_reason':'length' if capped else 'stop','message':{'content':'done'}}])
            with patch('loop.post',side_effect=fake) as send:
                j=HTTPJournal(root,{'seed':11})
                self.assertEqual(j.exchange([],'init'),'done')
                self.assertEqual(send.call_count,2)
                j=HTTPJournal(root,{'seed':11})
                self.assertEqual(j.exchange([],'init'),'done')
                self.assertEqual(send.call_count,2)
                self.assertEqual(len((root/'http.jsonl').read_text().splitlines()),2)
                e=read_zframe(root/'q002.json.zst')
                self.assertEqual((e['request_id'],e['prompt_tokens'],e['completion_tokens']),('api-123',31,41))
                self.assertEqual(e['request']['max_tokens'],1536)
    def test_frozen_prompt(self):
        prompt=system_prompt()
        for token in ('Gold 6430','SIMD 32 B','48 KiB/core','2 MiB/core','60 MiB','4 benchmark threads',
                      'x86-64-linux-avx-large_buffers-sse41','  - 23','  - 85'):
            self.assertIn(token,prompt)
        self.assertNotIn('2695',prompt)

if __name__=='__main__':
    unittest.main()

