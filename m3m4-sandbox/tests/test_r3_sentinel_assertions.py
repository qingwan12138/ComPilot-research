from copy import deepcopy
from types import SimpleNamespace
import pytest
from scripts.run_r3_1c import assert_root_before_post

@pytest.mark.parametrize('fault',[None,'binding','expressions','dependences','tested'])
def test_first_post_fails_closed(fault):
    c=dict(access=dict(expressions=[{'reads':['A(i)']}],proven_dependences='UNKNOWN'),primitives=dict(columns=['operation','tested'],rows=[['Parallelize',0]]))
    backend=SimpleNamespace(root_access=SimpleNamespace(audit={'status':'BOUND'}))
    if fault=='binding':backend.root_access.audit['status']='UNKNOWN'
    elif fault=='expressions':c['access']['expressions']=[]
    elif fault=='dependences':c['access']['proven_dependences']='NONE'
    elif fault=='tested':c['primitives']['rows'][0][1]=1
    sent=[];events=[]
    post=SimpleNamespace(prepare=lambda request,post_index:dict(input_tokens=100,payload=request))
    session=SimpleNamespace(request=lambda:dict(compiler_semantic_environment=c),post=post)
    def execute():
        assert_root_before_post(session,backend,events.append)
        sent.append('first POST')
    if fault:
        with pytest.raises(RuntimeError):execute()
        assert not sent and events[-1]['status']=='FAIL'
    else:
        execute();assert sent and events[-1]['status']=='PASS' and events[-1]['input_tokens']==100
