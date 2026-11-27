import importlib.util
import re
import unittest
from collections import Counter
from pathlib import Path
from freeze import *
from driver import extra,load_plan
from judge import contract_fields,normalize,role_usage
from semantics import parse_output

class Interface(unittest.TestCase):
    def test_freeze_and_randomization(self):
        plan,cases=load_plan()
        self.assertEqual(len(plan['order']),288)
        self.assertEqual({(r['context_id'],r['arm'],r['seed']) for r in plan['order']},{(c,a,s) for c in cases for a in ARMS for s in (11,23)})
        self.assertEqual(Counter(c['kernel'] for c in cases.values()),{k:6 for k in SELECTION})
        self.assertEqual(Counter(c['group'] for c in cases.values()),dict(initial=4,after_legal=8,after_failure=8,multistep_changed=4))
        self.assertEqual(sum(c['P0_success_context'] for c in cases.values()),8)
        for c in cases.values():
            self.assertEqual([h['p'] for h in c['history']],list(range(1,c['p'])))
            self.assertEqual(digest(c['user']),c['user_sha256'])
            if c['active']:self.assertLess(c['active']['p'],c['p'])
            self.assertNotIn('Return the next decision and full schedule',c['user'])
    def test_isolation_and_common_parameters(self):
        p=prompts();self.assertEqual(p['A'],system_prompt());self.assertEqual(p['B'],p['A']+EXAMPLES)
        self.assertEqual(p['B'],p['D']);self.assertEqual(p['A'],p['C'])
        self.assertEqual(extra('C'),extra('D'))
        self.assertTrue(all(not extra(a) for a in ['A','B','R',"R'"]))
        self.assertIn('@role',p["R'"]);self.assertNotIn('NEW_SKELETON',p["R'"])
        self.assertTrue(all(op+'(' in EXAMPLES for op in ('Fuse','Tile2D','Tile3D','Reverse','Skew','Unroll','Parallelize','Interchange')))
        self.assertTrue(all(c in {'comp91','comp92'} for c in re.findall(r'comp[0-9]+',EXAMPLES)))
    def test_wrapper_bounds_only(self):
        for x in ('Reasoning: arbitrary\n!\nDecision: STOP\n<schedule>IGNORED semantics</schedule>','Reasoning: unbounded\nDecision: TUNE_PARAMETERS\n<schedule>comp93.NotAnOp(1234,-987655)\nhello</schedule>'):
            self.assertIsNotNone(re.fullmatch(WRAPPER,x))
        self.assertIsNone(re.fullmatch(WRAPPER,'PURPLE_PROBE_361'))
        self.assertIsNone(re.fullmatch(WRAPPER,'STOP'))
        self.assertIsNone(re.fullmatch(WRAPPER,'Reasoning: x\nDecision: STOP\n<schedule>STOP</schedule>extra'))
        self.assertIsNotNone(re.fullmatch(WRAPPER,'Reasoning: x\n\nDecision: STOP  \n\n<schedule>arbitrary <stuff>\n!</schedule>'))
    def test_strict_complete_funnel(self):
        samples=[('STOP',False,True),('<schedule>STOP</schedule>',True,False),('Decision: STOP',False,True),
            ('<schedule>comp00.Reverse(L0)</schedule>',True,False),('<schedule> </schedule>',False,False),
            ('<schedule>full',False,False),('<schedule>x</schedule><schedule>y</schedule>',False,False),
            ('Reasoning with no proposal',False,False),('comp00.Reverse(L0)',False,False),
            ('comp00.Reverse(L0)</schedule>',False,False),('<schedule>x</schedule><schedule',False,False)]
        for text,full,stop in samples:
            with self.subTest(text=text):
                fields,proposal,*_=contract_fields(text,True)
                self.assertEqual(fields['complete'],full)
                self.assertEqual(fields['standalone_stop'],stop)
                if text.startswith('comp00.'):self.assertEqual(fields['audit_recovered_dsl'],'comp00.Reverse(L0)')
        fields,*_=contract_fields(samples[3][0],False)
        self.assertFalse(fields['complete'])
    def test_role_groups(self):
        for d,m in [('comp00.Interchange(@i,L1)','MIXED'),('comp00.Tile2D(@i,@j,2,4)','ROLE_ONLY'),('comp01.Unroll(L-1,3)','L_ONLY')]:
            self.assertEqual(role_usage(parse_output(d)[0])['role_mode'],m)
if __name__=='__main__':unittest.main()
