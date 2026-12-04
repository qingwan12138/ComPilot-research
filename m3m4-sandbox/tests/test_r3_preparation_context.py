import json
from copy import deepcopy
import pytest
from test_r3_foundations import root
from test_r3_1c import FileBackend, Post, current
from r3.session import Session
from r3.tokenizer import load, count


@pytest.fixture(scope='module')
def tokenizer():
    tok, info=load()
    assert tok is not None, 'pinned local Qwen tokenizer required, no substitute'
    assert info['local_files_only']
    return tok


def test_feedback_duplicate_keeps_original_measurement(root,tmp_path):
    class IndependentWitness(FileBackend):
        def certify(self,parent,p,*,record_receipt):
            from phase2_g.state import State
            result=super().certify(parent,p,record_receipt=record_receipt)
            old=result['state'];receipt=old.receipt;receipt['witness_instance']=self.count
            child=State.issued(old.program,old.version,old.tree,receipt,prefix=old.prefix,base_state_id=old.base_state_id)
            self.rows[child.state_id]=self.rows.pop(old.state_id);result['state']=child
            return result
    s=Session(root,IndependentWitness(tmp_path,[.38,.38]),Post([current('comp01.Interchange(L1,L2)')]*2),program_id='gemm')
    s.step();s.step();r=s.request()
    duplicate=r['cohort_feedback'][0]['duplicate_of']
    assert duplicate['candidate_ordinal']==1
    assert duplicate['state_id']=='S1'
    assert duplicate['measurement_status']=='CONFIRMED'
    assert duplicate['speedup']==.38 and duplicate['classification']=='severe_degradation'
    assert duplicate['new_measurement'] is False
    assert r['feedback']['confirmation']['latest_candidate']=='CONFIRMED'
    assert all(h['status']!='CONFIRMED' for h in r['history']['recent_rejections'])


def test_shared_feedback_parent_and_recent_cohorts(root,tmp_path):
    s=Session(root,FileBackend(tmp_path,[1.3,1.5,1.8]),Post([current('comp01.Interchange(L1,L2)'),current('comp01.Reverse(L1)'),current('comp01.Reverse(L2)')]),program_id='gemm')
    for _ in range(3):s.step()
    r=s.request();c=r['compiler_semantic_environment']
    assert r['history']['parent_state']=='S2'
    assert c['history']['parent_state']=='S2'
    assert r['feedback']==c['feedback']
    assert r['feedback']['active']['measurement_status']=='CONFIRMED'
    assert len(r['history']['recent_cohorts'])==2
    assert len(r['history']['global_ledger'])==3
    assert len(s.f.history)==3


@pytest.mark.parametrize('n',[7168,7169,7680,7681])
def test_real_token_boundaries(tokenizer,n):
    from r3.context import enforce_window
    # Repeated whitespace-separated tokens have exactly linear Qwen growth.
    messages=[dict(role='user',content='')]
    overhead=count(tokenizer,messages)
    messages[0]['content']=' x'*(n-overhead)
    assert count(tokenizer,messages)==n
    prepared=dict(payload=dict(messages=messages),input_tokens=n,max_model_len=8192,reserved_output_tokens=512)
    result=enforce_window(prepared,tokenizer)
    assert result['status']==('CONTEXT_BUDGET_EXHAUSTED' if n>7680 else 'READY')
    assert result['compression_attempted']==(n>7168)
    assert result['prepared']['payload']==prepared['payload']


def test_ledger_does_not_merge_parents():
    from r3.feedback import history_view
    cohorts=[dict(parent_state_id=p,cohort_outcomes=[dict(candidate_ordinal=i,proposal={'deltas':['comp00.Reverse(L0)']},status='CERTIFICATION_REJECTED')]) for i,p in enumerate(['a','b','a'],1)]
    view=history_view(cohorts)
    assert len(view['global_ledger'])==2
    assert [x['attempts'] for x in view['global_ledger']]==[2,1]
    assert len(cohorts)==3


def test_rejection_classification():
    from r3.feedback import rejection_class
    assert rejection_class({'status':'CERTIFICATION_REJECTED','transition':{'steps':[{'compiler_receipt':{'status':'rebind_required','calls':[{'legality':True}]}}]}})=='COORDINATE_REBIND_REQUIRED'
    assert rejection_class({'status':'CERTIFICATION_REJECTED','transition':{'steps':[{'compiler_receipt':{'status':'illegal','calls':[{'legality':False}]}}]}})=='NATIVE_LEGALITY'
    assert rejection_class({'status':'STALE_ROLE'})=='PROTOCOL'


def test_duplicate_unknown_does_not_borrow_other_speed():
    from r3.feedback import duplicate_reference
    registry={'other':dict(candidate_ordinal=7,validation_status='VALID',measurement_status='CONFIRMED',speedup=10.)}
    assert duplicate_reference('missing',registry)['speedup']=='UNKNOWN'
    assert duplicate_reference('missing',registry)['candidate_ordinal']=='UNKNOWN'


def test_context_exhaustion_finalizes_without_post(root,tmp_path,tokenizer):
    from phase2_g.messages import WindowedPost,read_bdouble
    sent=[]
    post=WindowedPost(arm='A+G',program=' x'*8000,bdouble=read_bdouble(),tokenizer=tokenizer,base_url='unused',model='offline',seed=1,send=sent.append)
    s=Session(root,FileBackend(tmp_path,[]),post,program_id='gemm')
    result=s.run()
    assert result['stop_reason']=='CONTEXT_BUDGET_EXHAUSTED'
    assert result['finalizer']['status']=='PASS'
    assert result['http']==result['candidates']==0 and not sent


def test_fifteen_rounds_thirty_candidates_shared_view(root,tmp_path,tokenizer):
    from phase2_g.messages import make_messages,read_bdouble
    from r3.context import enforce_window
    # Five four-candidate Tile cohorts and ten single Reverse cohorts.
    actions=[];speeds=[]
    for i in range(15):
        tile=i%3==0;actions.append(current('comp01.Tile2D(L1,L2,7,9)' if tile else 'comp01.Reverse(L1)'))
        speeds.extend([1.1+i*.2+j*.01 for j in range(4 if tile else 1)])
    assert len(speeds)==30
    s=Session(root,FileBackend(tmp_path,speeds),Post(actions),program_id='gemm',http_limit=16,candidate_limit=30)
    for i in range(15):
        s.cse_enabled=False;b=s.request();s.cse_enabled=True;c=s.request()
        assert {k:v for k,v in c.items() if k!='compiler_semantic_environment'}==b
        assert len(b['history']['recent_cohorts'])==min(i,2)
        assert sum(g['attempts'] for g in b['history']['global_ledger'])==s.f.budget.candidates
        for request in (b,c):
            messages=make_messages('A+G','synthetic program',request,read_bdouble())
            result=enforce_window(dict(payload={'messages':messages},max_model_len=8192,reserved_output_tokens=512),tokenizer)
            assert result['prepared']['input_tokens']==count(tokenizer,result['prepared']['payload']['messages'])
            assert result['status']=='READY' or result['after_tokens']>7680
        s.step()
    assert s.f.budget.candidates==30 and len(s.f.history)==15
    assert len(s.f.manager.states)>=16
