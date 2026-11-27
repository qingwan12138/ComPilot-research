"""Regression checks for the actual frozen panel, without opening a network connection."""
import unittest,re
from panel import *
from judge_prime import ds
class Panel(unittest.TestCase):
    def test_freeze(self):
        rows,cases,bp=freeze()
        self.assertEqual(len(rows),48)
        self.assertEqual(len(cases),24)
        b=(OLD/'prompts/B.txt').read_text()
        it=iter(b)
        self.assertTrue(all(ch in it for ch in bp))
        self.assertEqual(re.findall('<schedule>.*?</schedule>',b),re.findall('<schedule>.*?</schedule>',bp))
        self.assertEqual(b.split('Effective target:')[1].split('For an optimization')[0],bp.split('Effective target:')[1].split('For an optimization')[0])
    def test_spontaneous_label_and_tuning(self):
        p,decl,raw=ds.parse_arm('Decision: NEW_SKELETON\n<schedule>comp91.Tile2D(L0,L1,4,16)</schedule>','Bprime')
        cur,_,_=ds.parse_arm('<schedule>comp91.Tile2D(L0,L1,4,8)</schedule>','Bprime')
        self.assertEqual(ds.classify('Bprime',decl,p,cur,'same','same','ast1','ast2'),'TUNE_PARAMETERS')
        with self.assertRaises(ds.DuplicateError):ds.classify('Bprime',decl,p,cur,'same','same','ast1','ast1')
        self.assertEqual(ds.classify('Bprime',decl,p,None,'same',None,'ast1',None),'NEW_SKELETON')
        self.assertEqual(ds.classify('Bprime',decl,p,cur,'new','old','a','b'),'STRUCTURAL_MUTATE')
    def test_stop(self):
        for text in ('STOP','<schedule>STOP</schedule>'):
            p,d,_=ds.parse_arm(text,'Bprime');self.assertEqual(ds.classify('Bprime',d,p,None,None,None),'STOP')
        p,d,_=ds.parse_arm('Decision: STOP\n<schedule>comp91.Reverse(L1)</schedule>','Bprime')
        with self.assertRaises(ds.DecisionError):ds.precheck('Bprime',d,p,True)
if __name__=='__main__':unittest.main()
