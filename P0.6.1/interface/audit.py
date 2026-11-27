"""Verify wire provenance and order without any endpoint request."""
import re
from panel import *
from collections import Counter
def main():
    rows,cases,sysmsg=freeze()
    historical=read(OLD.parent/'evidence/session-04.json')
    run=read(HERE.parent/'evidence/service.json')
    assert historical['cmd']==run['command']
    version=re.compile(r'vLLM API server version ([0-9.]+)')
    versions=[version.search(p.read_text()).group(1) for p in [OLD.parent/'evidence/model-04.log',HERE.parent/'evidence/vllm.log']]
    assert versions==['0.11.2']*2
    checks=[];arrivals={}
    for row in rows:
        prior=read(OLD/'http'/(row['matched_B']+'.attempt1.json'))
        attempts=sorted((HERE/'http').glob(row['logical_id']+'.attempt[12].json'))
        assert 1<=len(attempts)<=2
        previous=None
        for n,p in enumerate(attempts,1):
            e=read(p);i=read(p.with_suffix('.intent.json'))
            if n==2:assert previous['finish_reason']=='length'
            expected={**prior['request'],'messages':prompt_msg(sysmsg,cases[row['context_id']]['user']),'max_tokens':(512,768)[n-1]}
            assert expected==e['request']==i['request'] and digest(expected)==i['request_sha256']
            assert e['http_seed']==row['seed'] and e['http_status']==200 and not e.get('error')
            assert not set(expected)&{'structured_outputs','bad_words','guided_regex','grammar','logit_bias'}
            checks.append(dict(logical_id=row['logical_id'],attempt=n,dispatch_index=row['dispatch_index'],source_lid=row['matched_B'],request_sha256=digest(expected),source_request_sha256=digest(prior['request']),response_sha256=digest(e['response']),request_id=e['request_id'],raw_decision_vocabulary=bool(re.search(r'^\s*(?:decision\s*:|NEW_SKELETON|STRUCTURAL_MUTATE|TUNE_PARAMETERS)',e['response']['choices'][0]['message']['content'],re.M|re.I))))
            if n==1:arrivals[row['logical_id']]=i['started_unix']
            previous=e
    assert sorted(arrivals,key=arrivals.get)==[r['logical_id'] for r in rows]
    assert len(list((HERE/'http').glob('*.intent.json')))==len(checks)==len({r['request_id'] for r in checks})
    old_events=[read(p) for p in (OLD/'http').glob('*.attempt[12].json')]
    events=[read(p) for p in (HERE/'http').glob('*.attempt[12].json')]
    def max_pending(ev):
        marks=sorted([(r['started_unix'],1) for r in ev]+[(r['started_unix']+r['seconds'],-1) for r in ev])
        peak=n=0
        for _,i in marks:n+=i;peak=max(peak,n)
        return peak
    write(HERE/'transport-audit.json',dict(frozen_service_command=run['command'],model_version=versions[1],logical_count=len(rows),http_count=len(checks),length_retry_count=len(checks)-len(rows),finish_reasons=dict(Counter(e['finish_reason'] for e in events)),old_six_arm_observed_client_peak_inflight=max_pending(old_events),new_Bprime_observed_client_peak_inflight=max_pending(events),Bprime_order='B marginal frozen dispatch order; one client request at a time',limitation='Historical six-arm requests were interleaved and batched, while Bprime was collected later and sequentially. Common seeds do not equalize batch scheduling.',checks=checks))
if __name__=='__main__':main()
