import itertools,unittest
from semantics import *
def p(dsl):return parse_output('<schedule>'+dsl+'</schedule>')[0]
class Semantics(unittest.TestCase):
 def test_actions_and_decisions(self):
  base=p('comp00.Tile2D(L0,L1,4,8)'); tuned=p('comp00.Tile2D(L0,L1,8,8)')
  edited=p('comp00.Tile2D(L0,L1,4,8)+comp00.Unroll(L2,2)')
  stop=Proposal('STOP',(),'decision')
  cases=[
   ('NEW_SKELETON',base,None,True),('NEW_SKELETON',edited,base,True),('NEW_SKELETON',tuned,base,False),('NEW_SKELETON',base,base,False),
   ('STRUCTURAL_MUTATE',base,None,False),('STRUCTURAL_MUTATE',edited,base,True),('STRUCTURAL_MUTATE',tuned,base,False),
   ('TUNE_PARAMETERS',tuned,base,True),('TUNE_PARAMETERS',base,base,False),('TUNE_PARAMETERS',edited,base,False),('TUNE_PARAMETERS',tuned,None,False),
   ('STOP',stop,base,True),('STOP',tuned,base,False),('NEW_SKELETON',stop,None,False),(None,base,None,False),('FULL',base,None,False)]
  for d,a,b,ok in cases:
   with self.subTest(d=d,ok=ok):
    if ok:self.assertEqual(validate_decision(d,a,b),d)
    else:self.assertRaises(DecisionError,validate_decision,d,a,b)
  alias=p('comp00.Tile2D(@row,@column,8,8)')
  self.assertEqual(validate_decision('TUNE_PARAMETERS',alias,base,skeleton='same',current_skeleton='same'),'TUNE_PARAMETERS')
 def test_wire(self):
  for raw,d in [('Decision: NEW_SKELETON','NEW_SKELETON'),('<decision>STOP</decision>','STOP'),('',''),('Decision: UNKNOWN','UNKNOWN')]:
   a,l,r=parse_output(raw+'\n<schedule>comp00.Reverse(L0)</schedule>')
   self.assertEqual(l or '',d)
   if d=='STOP':self.assertRaises(DecisionError,validate_decision,l,a)
  self.assertEqual(parse_output('<schedule>no_further_transformations</schedule>')[0].decision,'STOP')
 def test_logical_retry(self):
  for kind,limits in [('opt',[512,768]),('init',[1024,1536])]:
   records=[];responses=iter(['length','stop','length','length']);ids=iter(range(1,5))
   def send(q):
    return 200,{},dict(id=str(q['max_tokens']),choices=[dict(finish_reason=next(responses),message=dict(content='ok'))],usage=dict(prompt_tokens=2,completion_tokens=1))
   self.assertEqual(request_model([],kind,11,send,records.append,ids.__next__,logical_id='L1'),'ok')
   self.assertIsNone(request_model([],kind,23,send,records.append,ids.__next__,logical_id='L2'))
   self.assertEqual([e['request']['max_tokens'] for e in records],limits*2)
   self.assertEqual([e['request']['seed'] for e in records],[11,11,23,23])
   self.assertEqual([e['logical_id'] for e in records],['L1','L1','L2','L2'])
   self.assertEqual([e['http_id'] for e in records],[1,2,3,4])
if __name__=='__main__':unittest.main()
