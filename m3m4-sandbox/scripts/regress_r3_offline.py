#!/usr/bin/env python3
"""Read-only archived regression. No native backend, transport, or subprocess experiments."""
import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase2_g.state import State
from r2.core import Budget, normalize
from r3.parameters import instantiate
from r3.filters import parallel_noop
from r3.prompt import payload_bytes
from r3.pipeline import Foundations
from phase2_g.messages import _serialize_request

ARCHIVE_SHA='b160edae71c77948aa0985cb95fa07d025eca31d02781f776016ec7edbaef18f'
INVENTORY_SHA='23919de54256b5b20dd5e6dd2546343848c07731fc44961524667d1f6ca515f0'
AUDIT_COMMIT='857dab23cc6f539e6c3fac566847a24a09a4fe85'


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def inventory(archive):
    root=archive/'compilot-r22-pilot-d77c013-20261204'
    tar=archive/'compilot-r22-pilot-d77c013-20261204.tar.gz'
    if sha(tar)!=ARCHIVE_SHA:raise ValueError('sealed tar fingerprint changed')
    inventory_file=archive/'r22-pilot-d77c013-inputs/postrun-verification.json'
    if sha(inventory_file)!=INVENTORY_SHA:raise ValueError('sealed inventory changed')
    record=json.loads(inventory_file.read_bytes())
    for name,digest in record['files'].items():
        if sha(root/name)!=digest:raise ValueError('sealed file changed: '+name)
    if len(record['files'])!=1928:raise ValueError('unexpected evidence inventory')
    return root,dict(tar_sha256=ARCHIVE_SHA,verified_files=len(record['files']),
                     inventory_sha256=sha(archive/'r22-pilot-d77c013-inputs/postrun-verification.json'))


def analyze(archive,repo):
    root,before=inventory(archive)
    audit=subprocess.check_output(['git','show',AUDIT_COMMIT+':m3m4-sandbox/reports/r2-3-root-cause-audit.json'],cwd=repo)
    json.loads(audit)  # immutable preceding audit, accessed without altering checkout
    cohorts=[];filtered=[];first=[];counts={a:Counter() for a in 'BC'};attempts=Counter()
    for file in sorted((root/'runs').glob('*/events.jsonl')):
        run=file.parent.name;arm=run[-1]
        if arm not in 'BC':continue
        rows=[json.loads(x) for x in file.read_text(encoding='utf8').splitlines()]
        states={};budget=Budget();root_id=None
        for line,row in enumerate(rows,1):
            for key in ('root_state','certified_state'):
                if isinstance(row.get(key),dict):
                    s=State.from_dict(row[key]);states[s.state_id]=s
                    if key=='root_state':root_id=s.state_id
            if row['status']=='POST_STARTED' and not any(x['run_id']==run for x in first):
                payload=row.get('prepared',{}).get('payload')
                if payload is not None:
                    augmented=deepcopy(payload);request=deepcopy(row['request'])
                    block=Foundations(states[root_id]).request()['state_management']
                    request['state_management']=block
                    old=_serialize_request(row['request']);new=_serialize_request(request);replaced=0
                    for message in augmented['messages']:
                        if old in message['content']:
                            message['content']=message['content'].replace(old,new);replaced+=1
                    if replaced!=1:raise ValueError('cannot locate frozen request inside historical payload')
                    first.append(dict(run_id=run,event_line=line,state_management=block,
                        original_sanitized_sha256=hashlib.sha256(payload_bytes(payload,{root_id:0})).hexdigest(),
                        payload_sha256=hashlib.sha256(payload_bytes(augmented,{root_id:0})).hexdigest()))
            if row['status']=='PARAMETER_COHORT':
                base=states[row['base_state_id']];p=row['original_response'];serial=p['state_version']
                mapped,_=normalize(base,serial,p,enabled=True,expected_base_id=base.state_id)
                if arm=='C' and row['instantiation']['status']=='INSTANTIATED':
                    plans,receipt=instantiate(base,serial,mapped,remaining=4)
                    if receipt['status']!='INSTANTIATED':raise ValueError('lost archived parameter scope')
                    for params in receipt['generated_parameters']:
                        if tuple(params)==tuple(receipt['bounds']):raise ValueError('degenerate generated corner')
                    cohorts.append(dict(run_id=run,event_line=line,source=file.relative_to(root).as_posix(),cohort_id=row['cohort_id'],
                        parent_state_id=base.state_id,parent_prefix=list(base.prefix),old_proposals=row['planned_proposals'],
                        new_proposals=plans,receipt=receipt,native_performance='UNKNOWN'))
            # Historical attempts, not planned candidates. One reservation per physical attempt.
            if row['status']=='CANDIDATE_STARTED':
                budget.candidate();attempts[arm]+=1
                base=states[row['parent_state_id']];p=row['proposal']
                hit=parallel_noop(base,p,p['state_version'])
                counts[arm][hit['status']]+=1
                if hit['status']!='UNKNOWN':
                    filtered.append(dict(run_id=run,event_line=line,source=file.relative_to(root).as_posix(),
                        proposal=p,proof=hit,charged_candidates=1,avoided_backend_calls=True,
                        historical_candidate_ordinal=row['candidate_ordinal']))
    if len(cohorts)!=5:raise ValueError(f'expected five C cohorts, got {len(cohorts)}')
    partial=[r for r in filtered if r['proof']['status']=='PARTIAL_IDEMPOTENT']
    if len(filtered)!=31 or {(r['run_id'],r['historical_candidate_ordinal']) for r in partial}!={('09-3mm-MEDIUM-s89-C',4),('09-3mm-MEDIUM-s89-C',5)}:
        raise ValueError('historical 31-hit classification changed unexpectedly')
    pairs={}
    for row in first:
        key='-'.join(row['run_id'].split('-')[1:-1])
        pairs.setdefault(key,[]).append(row['payload_sha256'])
    if len(pairs)!=6 or any(len(v)!=2 or len(set(v))!=1 for v in pairs.values()):
        raise ValueError('paired first request byte invariance failed')
    _,after=inventory(archive)
    if before!=after:raise ValueError('archive changed during analysis')
    return dict(stage='R3.0A.1',mode='offline_generation_only',archive=after,
        prior_audit=dict(commit=AUDIT_COMMIT,sha256=hashlib.sha256(audit).hexdigest()),
        cohorts=cohorts,filtered_proposals=filtered,filter_classification_by_arm={a:dict(c) for a,c in counts.items()},
        historical_attempts_by_arm=dict(attempts),filtered_candidates_charged=len(filtered),
        initial_payloads=first,first_request_equal_pairs=len(pairs),native_performance='UNKNOWN',llm_requests=0,native_calls=0)


def markdown(result):
    lines=['# R3.0A.1 offline evidence regression','',
        'Generation and proof replay only. All new native legality/performance results are UNKNOWN.',
        'Original LLM parameters are preserved; automatic full-extent Unroll and all-full Tile corners are excluded.',
        '', '| Run / cohort | Archived proposals | P v2 proposals | Source line |', '|---|---|---|---|']
    for r in result['cohorts']:
        old='; '.join(' + '.join(p['deltas']) for p in r['old_proposals'])
        new='; '.join(' + '.join(p['deltas']) for p in r['new_proposals'])
        lines.append(f"| {r['run_id']} / {r['cohort_id']} | {old} | {new} | {r['source']}:{r['event_line']} |")
    lines+=['','| Arm | Executed attempts examined | Fully redundant (pure no-op) | Partially redundant batch | UNKNOWN (certify normally) | Filtered candidates charged |', '|---|---:|---:|---:|---:|---:|']
    for arm in 'BC':
        c=result['filter_classification_by_arm'][arm];full=c.get('IDEMPOTENT_SCOPE',0);partial=c.get('PARTIAL_IDEMPOTENT',0)
        lines.append(f"| {arm} | {result['historical_attempts_by_arm'].get(arm,0)} | {full} | {partial} | {c.get('UNKNOWN',0)} | {full+partial} |")
    lines+=['','29 pure no-op proposals + 2 partial batches = 31 billed rejections. Partial batches are rejected whole without rewriting; UNKNOWN members are unproven, not proven novel.',
            '', '| Partial batch | Proven indices (zero based) | Unproven indices | Evidence |','|---|---|---|---|']
    for row in result['filtered_proposals']:
        if row['proof']['status']=='PARTIAL_IDEMPOTENT':
            lines.append(f"| {row['run_id']} candidate {row['historical_candidate_ordinal']} | {row['proof']['proven_indices']} | {row['proof']['unproven_indices']} | {row['source']}:{row['event_line']} |")
    lines+=['','ROOT state-management block added to the actual frozen request serialization: 6/6 paired B/C payloads remain byte-identical after sanitation. Original and augmented hashes are in JSON.']
    lines+=['',f"Archive SHA-256: `{result['archive']['tar_sha256']}`; 1,928 files verified before and after.",
        '', 'Every hit and parent identity is indexed in the JSON by run and event line. Counts are conservative compiler-tree proofs, not all ELF duplicates; no performance benefit is inferred.',
        'The preceding R2.3 audit is read by immutable Git blob; source SHA is recorded in JSON.']
    return '\n'.join(lines)+'\n'


def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--check',action='store_true')
    a=p.parse_args();archive=a.archive.resolve();out=a.out.resolve()
    if out.is_relative_to(archive):raise ValueError('outputs must be outside sealed archive')
    result=analyze(archive,Path(__file__).resolve().parents[2])
    outputs={out.with_suffix('.json'):(json.dumps(result,indent=2,ensure_ascii=False,sort_keys=True)+'\n').encode('utf8'),
             out.with_suffix('.md'):markdown(result).encode('utf8')}
    for path,data in outputs.items():
        if a.check:
            if path.read_bytes()!=data:raise ValueError('report differs: '+path.name)
        else:path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    print(json.dumps(dict(status='PASS',cohorts=len(result['cohorts']),classification=result['filter_classification_by_arm'],archive=result['archive'])))

if __name__=='__main__':main()
