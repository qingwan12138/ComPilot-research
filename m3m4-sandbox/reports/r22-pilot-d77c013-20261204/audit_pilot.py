"""Read-only diagnostics over sealed raw events and frozen summary, no native/LLM calls."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--experiment',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();root=args.experiment
    evidence=json.loads((root/'normalized-evidence.json').read_bytes())
    summary=json.loads((root/'summary/r2-evaluation.json').read_bytes())
    diagnostics={};byrun=[]
    fatal={'HOOK_ERROR','ARTIFACT_UNAVAILABLE','INVALID','EXECUTION_ERROR','TRANSPORT_ERROR','HTTP_ERROR','RESOURCE_STOP'}
    for run in evidence['runs']:
        events_path=root/'runs'/run['id']/'events.jsonl'
        events=[json.loads(line) for line in events_path.read_text(encoding='utf8').splitlines()]
        groups={e['cohort_id']:e for e in events if e.get('status')=='PARAMETER_COHORT' and e.get('instantiation',{}).get('status')=='INSTANTIATED'}
        attempts=run['attempts'];valid_ids={e['schedule_id'] for e in attempts if e.get('schedule_id') and e.get('validation_status')=='VALID'}
        selected={e['candidate_ordinal']:e for e in events if e.get('candidate_ordinal') is not None and e.get('status')!='CANDIDATE_STARTED'}
        hits=[dict(event_line=i+1,changes=e['mapping']['changes']) for i,e in enumerate(events) if isinstance(e.get('mapping'),dict) and e['mapping'].get('changes')]
        nonoriginal=[e for e in selected.values() if e.get('cohort_id') in groups and e.get('candidate_index',0)>0]
        infra=[];transitions=[]
        def scan(v,path):
            if isinstance(v,dict):
                if v.get('status')=='TRANSITION_REJECTED' or v.get('transition_status')=='TRANSITION_REJECTED':transitions.append(path)
                if v.get('exception') or v.get('fatal_status') or v.get('status') in fatal or v.get('transition_status') in fatal:infra.append(path)
                for k,item in v.items():
                    if k not in ('raw_request','raw_response','original_response','response','proposal','submission','request','raw_model_text'):scan(item,path+'/'+k)
            elif isinstance(v,list):
                for i,item in enumerate(v):scan(item,path+'/'+str(i))
        for ordinal,e in selected.items():scan(e.get('row') or e,'candidate/'+str(ordinal))
        row=dict(id=run['id'],arm=run['arm'],kernel=run['kernel'],seed=run['seed'],status=run['result'],
            termination=run['termination'],finalizer=run['finalizer_status'],speedup=run['final_confirmed_speedup'],
            http=run['http_requests'],candidates=len(attempts),unique_valid_schedules=len(valid_ids),
            unknown_valid_id_count=sum(e.get('validation_status')=='VALID' and not e.get('schedule_id') for e in attempts),
            tokens=run['input_tokens']+run['output_tokens'],mapping_hits=len(hits),mapped_references=sum(len(h['changes']) for h in hits),mapping_evidence=hits,
            parameter_cohorts=len(groups),parameter_planned=sum(len(e['planned_proposals']) for e in groups.values()),
            parameter_truncated_cohorts=sum(e['instantiation']['emitted']<e['instantiation']['available'] for e in groups.values()),
            nonoriginal_attempts=len(nonoriginal),nonoriginal_valid_measured=sum(e.get('validation_status')=='VALID' and e.get('E',0)>0 for e in nonoriginal),
            raw_status_counts=dict(Counter(e['raw_status'] for e in attempts)),transition_rejected_paths=transitions,infrastructure_fault_paths=infra,
            events_ref=str(events_path.relative_to(root)).replace('\\','/'),events_sha256=hashlib.sha256(events_path.read_bytes()).hexdigest())
        byrun.append(row)
    totals={}
    for arm in 'ABCD':
        pool=[r for r in byrun if r['arm']==arm]
        totals[arm]={k:sum(r[k] for r in pool) for k in ('http','candidates','unique_valid_schedules','unknown_valid_id_count','tokens','mapping_hits','mapped_references','parameter_cohorts','parameter_planned','parameter_truncated_cohorts','nonoriginal_attempts','nonoriginal_valid_measured')}
        totals[arm].update(completed=sum(r['status']=='PASS' for r in pool),finalizer_pass=sum(r['finalizer']=='PASS' for r in pool),
            raw_status_counts=dict(sum((Counter(r['raw_status_counts']) for r in pool),Counter())),
            transition_rejected_receipt_nodes=sum(len(r['transition_rejected_paths']) for r in pool),infrastructure_fault_nodes=sum(len(r['infrastructure_fault_paths']) for r in pool))
        totals[arm]['nonoriginal_candidate_budget_share']=totals[arm]['nonoriginal_attempts']/totals[arm]['candidates'] if totals[arm]['candidates'] else None
    turns={}
    for arm,axes in summary['aggregate_search_curves'].items():
        turns[arm]={}
        for axis,points in axes.items():
            if points is None:turns[arm][axis]=None;continue
            turns[arm][axis]=[p for i,p in enumerate(points) if i==0 or p['geomean_median']!=points[i-1]['geomean_median']]
    audit=dict(schema='r22-readonly-audit-v1',source_commit='d77c013f4d8e69b1530ba4f210f6eb16a3cc57be',
        status=summary['status'],by_arm=totals,runs=byrun,curve_turning_points=turns,
        definitions=dict(unique_valid_schedules='sum of within-run unique schedule IDs with numerical VALID; never assume identity when UNKNOWN',
            nonoriginal_candidate_budget_share='descriptive fraction only, not a causal estimate of displaced search quality',
            transition_rejected_receipt_nodes='recursive receipt occurrences; may exceed number of proposals',
            performance='unchanged frozen summary: independent Finalizer, median@30 and Best-of-3@30'))
    args.out.mkdir(exist_ok=True)
    (args.out/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    lines=['# R2.2 frozen 24-run Pilot report','', 'Execution commit: `d77c013f4d8e69b1530ba4f210f6eb16a3cc57be`. Date: 2026-12-04 (Asia/Shanghai).','',
        'Original Smoke UNKNOWN and GEMM A/C supplemental PASS remain separate, unchanged evidence. This Pilot was explicitly authorized after both. No code/strategy/budget changes or selective reruns.','',
        '| Arm | Completed | Finalizer PASS | HTTP | Candidates | Unique numerical-VALID schedules | Tokens | B / E | Search wall seconds |',
        '|---|---:|---:|---:|---:|---:|---:|---|---:|']
    for a,t in totals.items():
        c=summary['costs'][a];lines.append(f"| {a} | {t['completed']}/6 | {t['finalizer_pass']}/6 | {t['http']} | {t['candidates']} | {t['unique_valid_schedules']} | {t['tokens']} | {c['B']} / {c['E']} | {c['search_wall_seconds']:.2f} |")
    lines+=['','## Performance: independent Finalizer','', '| Arm | GEMM median | GEMM Best-of-3 | 3mm median | 3mm Best-of-3 | GM median | GM Best-of-3 |','|---|---:|---:|---:|---:|---:|---:|']
    for a in 'ABCD':
        vals=[summary['performance'][a][k][m] for k in ('gemm','3mm') for m in ('median_at30','best_of_3_at30')]+[summary['geomeans'][a][m] for m in ('median_at30','best_of_3_at30')]
        lines.append('| '+a+' | '+' | '.join('UNKNOWN' if v is None else f'{v:.6f}x' for v in vals)+' |')
    lines+=['','Relative ratios (C / comparator, not percentage-point differences):','', '```json',json.dumps(summary['relative'],indent=2),'```','', '## Every run','', '| Run | Result | Finalizer speedup | HTTP | Candidates | Termination |','|---|---|---:|---:|---:|---|']
    for r in byrun:lines.append(f"| {r['id']} | {r['status']} | {r['speedup']} | {r['http']} | {r['candidates']} | {r['termination']} |")
    lines+=['','## Mapping, parameter expansion and rejection diagnostics','', '```json',json.dumps(totals,indent=2),'```','', 'P budget share is descriptive, not evidence of the causal effect of displaced requests. Different STOP behavior is retained. Full per-proposal event indexes and SHA-256 references are in audit.json.','', '## Separate budget curves','', '| Arm | Axis | Budget | GM median search incumbent |','|---|---|---:|---:|']
    for a,axes in summary['aggregate_search_curves'].items():
        for axis in ('candidate_attempts','http_requests','distinct_schedules'):
            points=axes[axis]
            if points is None:continue
            for n in (0,5,10,15,20,30):lines.append(f"| {a} | {axis} | {n} | {points[n]['geomean_median']} |")
    lines+=['','D has no HTTP curve. Distinct-schedule curves retain UNKNOWN when identities are incomplete. Candidate-attempt curves count failed and duplicate proposals; they are not distinct-schedule curves. Curves show search incumbents, not retrospective Finalizer performance.','', '## Native legality and costs','', '```json',json.dumps(dict(diagnostics=summary['diagnostics'],costs=summary['costs']),indent=2),'```','', 'Search costs above exclude initialization and Finalizer, matching the frozen metric. Their complete physical receipts remain in the archive. Evidence verification and archive checksums are recorded separately. CPU/GPU remain idle awaiting release authorization; no subsequent experiment is started.']
    (args.out/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    print(json.dumps(dict(by_arm=totals,performance=summary['performance'],geomeans=summary['geomeans'],relative=summary['relative']),indent=2))


if __name__=='__main__':main()
