"""Read-only historical R2 regression; no networking, G3, compilation or timing."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode=True
REPO=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(REPO/'m3m4-sandbox'))
from scripts import stage2b1_native_recovery as recovery


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=REPO.parent/'CP2A-eed7d67')
    p.add_argument('--archive',type=Path,default=REPO.parent/'ComPilot-Stage2A-eed7d67-20261202/compilot-stage2a-eed7d67-20261202.tar.gz')
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();a.out=recovery.check_workspace(a.out,[REPO,a.root,a.archive])
    recovery.bootstrap(REPO)
    from r2.core import normalize
    from phase2_g.state import State
    from phase2_g.transition import Rejection
    from scripts.replay_g2_119_offline import archive_check,digest
    source=REPO/'m3m4-sandbox/reports/stage2a-g2-119-replay.json'
    data=recovery.read(source)
    for name,h in data['integrity']['protected_input_sha256'].items():
        recovery.require(recovery.frozen_sha_matches((REPO/name).read_bytes(),h),'frozen input changed: '+name)
    before=archive_check(a.root,a.archive)
    sys.addaudithook(recovery.ExecutionFence(a.out,[],execute_native=False))
    a.out.mkdir();rows=[];journals={}
    for record in data['proposals']:
        assert digest(record['raw_request'])==record['raw_request_sha256']
        assert digest(record['raw_response'])==record['raw_response_sha256']
        checkpoint=a.root/record['source']['path']
        assert recovery.sha(checkpoint)==record['source']['sha256']
        original=recovery.read(checkpoint)['history'][record['round']-1]
        assert original['response']==record['original_response']
        assert original['parent_state_id']==record['base_state_id']
        path=a.root/record['source']['journal']
        if path not in journals:journals[path]=path.read_text(encoding='utf8').splitlines()
        envelope=json.loads(journals[path][record['restoration']['journal_line']-1])
        snapshot=envelope['snapshot']
        assert digest(snapshot)==envelope['sha256']==record['restoration']['snapshot_sha256']
        state=State.from_dict(snapshot['states'][record['parent_node']]);serial=record['wire_serial']
        assert snapshot['state_serials'][state.state_id]==serial
        assert snapshot['serial_states'][str(serial)]==state.state_id==record['base_state_id']
        row=dict(id=record['id'],base_state_id=state.state_id,snapshot_sha256=envelope['sha256'],
            source=record['source'],raw_request_sha256=record['raw_request_sha256'],
            raw_response_sha256=record['raw_response_sha256'],
            raw_model_response=record['raw_response'],original_response=record['original_response'])
        for enabled in (False,True):
            try:
                normalized,mapping=normalize(state,serial,record['original_response'],enabled=enabled,expected_base_id=state.state_id)
                row[str(enabled)]=dict(status='PASS',mapping=mapping)
                assert normalized==dict(record['mapped_submission'],control='APPLY_DELTA')
            except Rejection as exc:
                row[str(enabled)]=dict(status=exc.status,reason=str(exc),mapping=getattr(exc,'normalization',None))
            if enabled:
                expected=record['batch_preconditions']['status']=='PASS'
                assert (row['True']['status']=='PASS')==expected
            else:assert row['False']['status']=='INVALID_SUBMISSION'
        single=[]
        for delta in record['original_response']['deltas']:
            try:
                normalize(state,serial,dict(record['original_response'],deltas=[delta]),enabled=True,expected_base_id=state.state_id)
                single.append('PASS')
            except Rejection as exc:single.append(exc.status)
        row['single_action_g2']=single
        rows.append(row)
    assert len(rows)==119 and sum(r['True']['status']=='PASS' for r in rows)==90
    assert sum(all(s=='PASS' for s in r['single_action_g2']) for r in rows)==98
    assert archive_check(a.root,a.archive)==before
    report=dict(status='PASS',proposals=rows,single_action_g2_pass=98,enabled_pass=90,enabled_rejected=29,disabled_invalid=119,
        source_sha256=recovery.sha(source),archive_integrity=before,archive_unchanged=True,native_calls=0,llm_requests=0)
    recovery.write(a.out/'r2-119-regression.json',report)
    print('PASS: enabled 90/119; disabled INVALID_SUBMISSION 119/119; native=LLM=0')

if __name__=='__main__':main()
