"""Verify logical-to-HTTP linkage and old processor references on all 288 requests."""
from collections import Counter
from pathlib import Path
import json,re
D=Path(__file__).resolve().parent; I=D.parent/'interface'
rows=[json.loads(s) for s in (I/'requests.jsonl').read_text().splitlines()]
assert len(rows)==len({r['logical_id'] for r in rows})==288
old=re.compile(r'(?:E5[\s-]*2695|(?:48|forty.eight)[\s-]*(?:CPU[\s-]*)?(?:physical[\s-]*)?(?:cores?|核)|(?:cores?|核数)\s*[:=]\s*48\b)',re.I)
counts={}; excerpts=[]; all_ids=set()
for r in rows:
    n=counts.setdefault(r['arm'],Counter())
    receipts=[json.loads((I/p).read_text()) for p in r['http_paths']]
    assert 1<=len(receipts)<=2 and bool(len(receipts)==2)==(receipts[0]['finish_reason']=='length')
    n['logical']+=1; n['http']+=len(receipts)
    if receipts[-1]['finish_reason']=='length':n['logical_final_length']+=1
    for i,e in enumerate(receipts,1):
        assert e['attempt']==i and e['logical_id']==r['logical_id'] and e['logical_seed']==e['http_seed']==r['seed']
        assert e['request_id'] and e['prompt_tokens']>0 and e['completion_tokens']>0
        assert e['request_id'] not in all_ids
        all_ids.add(e['request_id'])
        n['http_length']+=e['finish_reason']=='length'
        n['input_tokens']+=e['prompt_tokens'];n['output_tokens']+=e['completion_tokens']
        out=e['response']['choices'][0]['message']['content'] or ''
        sent=e['request']['messages']
        if m:=old.search(out):
            n['old_hardware_replies']+=1
            excerpts.append(dict(arm=r['arm'],logical_id=r['logical_id'],attempt=i,role='assistant',match=out[max(m.start()-40,0):m.end()+60]))
        for msg in sent:
            if m:=old.search(msg['content']):
                n['old_hardware_in_'+msg['role']]+=1
                excerpts.append(dict(arm=r['arm'],logical_id=r['logical_id'],attempt=i,role=msg['role'],match=msg['content'][max(m.start()-40,0):m.end()+60]))
total=sum((n for n in counts.values()),Counter())
summary=dict(total=dict(total),per_arm=counts,hardware_excerpts=excerpts,distinct_service_ids=len(all_ids))
(D/'transport-audit.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
print(json.dumps(dict(total)))
