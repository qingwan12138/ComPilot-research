"""Measurement-linked, decision-neutral views; never mutate the full run registry."""
from copy import deepcopy
import json
import re

SUCCESS={'CONFIRMED','UNCONFIRMED','CERTIFIED_DUPLICATE','ELF_REUSED'}


def rejection_class(row):
    status=row.get('status','UNKNOWN')
    if status in SUCCESS:return None
    transition=row.get('transition') or row.get('callback_receipts',{}).get('certify',{}).get('transition') or {}
    native=[s.get('compiler_receipt',{}) for s in transition.get('steps',[])]
    if any(n.get('status')=='rebind_required' for n in native):return 'COORDINATE_REBIND_REQUIRED'
    if any(c.get('legality') is False for n in native for c in n.get('calls',[])):return 'NATIVE_LEGALITY'
    if status in {'STALE_ROLE','STALE_STATE','INVALID_SUBMISSION','NO_PROPOSAL'}:return 'PROTOCOL'
    if status=='BATCH_NOT_INDEPENDENT':return 'BATCH_INDEPENDENCE'
    if status in {'SCOPE_CONFLICT','STRUCTURE_CONFLICT','IDEMPOTENT_SCOPE','PARTIAL_IDEMPOTENT'}:return 'STRUCTURAL_BINDING'
    return 'UNKNOWN'  # An outer CERTIFICATION_REJECTED label is not a native proof.


def outcome(row,parent,classification='UNKNOWN'):
    state=row.get('state');identity=state.state_id if state is not None else row.get('state_id','UNKNOWN')
    measurement=row.get('measurement') or {}
    native=row.get('transition',{}).get('steps',[])
    return dict(candidate_ordinal=row['candidate_ordinal'],parent_state_id=parent,state_id=identity,
        proposal=deepcopy(row.get('proposal')),status=row.get('status','UNKNOWN'),
        validation_status=row.get('validation_status','UNKNOWN'),measurement_status=row.get('measurement_status','UNKNOWN'),
        speedup=row.get('speedup','UNKNOWN'),noise_flagged=measurement.get('noise_flagged','UNKNOWN'),
        classification=classification,new_measurement=bool(row.get('E',0)),
        duplicate_of=deepcopy(row.get('duplicate_of')),rejection_class=rejection_class(row),
        reason=row.get('reason',row.get('error',(row.get('transition') or {}).get('reason'))),
        native_diagnostics=[dict(action=s.get('action'),status=s.get('compiler_receipt',{}).get('status'),
            reason=s.get('compiler_receipt',{}).get('reason')) for s in native],
        state_decision=deepcopy(row.get('state_decision')),role_context=dict(state_id=parent,availability='HISTORICAL_NOT_CURRENT'))


def duplicate_reference(prior,registry):
    original=registry.get(prior,{})
    measured=original.get('validation_status')=='VALID' and original.get('measurement_status')=='CONFIRMED'
    return dict(state_id=prior,candidate_ordinal=original.get('candidate_ordinal','UNKNOWN'),
        measurement_status=original.get('measurement_status','UNKNOWN') if measured else 'UNKNOWN',
        speedup=original.get('speedup','UNKNOWN') if measured else 'UNKNOWN',
        classification=original.get('classification','UNKNOWN') if measured else 'UNKNOWN',
        noise_flagged=original.get('noise_flagged','UNKNOWN') if measured else 'UNKNOWN',new_measurement=False)


def history_view(history):
    groups={};recent=[];rejected=[];results=[]
    for index,h in enumerate(history,1):
        parent=h['parent_state_id']
        rows=deepcopy(h.get('cohort_outcomes',[]))
        if not rows:
            rows=[dict(candidate_ordinal=h.get('candidate_ordinal','UNKNOWN'),parent_state_id=parent,
                proposal=h.get('response'),status=h.get('status','UNKNOWN'),reason=h.get('error'),
                rejection_class=rejection_class(h))]
        recent.append(dict(cohort=index,parent_state_id=parent,role_context='HISTORICAL_NOT_CURRENT',results=rows))
        for row in rows:
            proposal=row.get('proposal') or h.get('response') or {}
            # Formatting-only normalization; no primitive/argument repair or member sorting.
            actions=[re.sub(r'\s+','',x) for x in proposal.get('deltas',[]) if isinstance(x,str)]
            key=json.dumps([parent,actions],sort_keys=True,separators=(',',':'))
            group=groups.setdefault(key,dict(parent_state_id=parent,actions=actions,attempts=0,repeat_count=0,outcomes=[]))
            group['attempts']+=1;group['repeat_count']=group['attempts']-1
            fact={k:deepcopy(row.get(k,'UNKNOWN')) for k in ('status','state_id','measurement_status','speedup','classification','duplicate_of','rejection_class')}
            # Duplicate certificates can have distinct state identities. Preserve
            # those separately while grouping by the exact original measurement.
            duplicate=row.get('status')=='CERTIFIED_DUPLICATE' and isinstance(row.get('duplicate_of'),dict)
            if duplicate:fact.pop('state_id')
            same=next((x for x in group['outcomes'] if x['result']==fact),None)
            if same is None:
                same=dict(result=fact,candidate_ordinals=[])
                if duplicate:same.update(original_candidate_reference=deepcopy(row['duplicate_of']),repeat_count=0,candidate_states={})
                group['outcomes'].append(same)
            same['candidate_ordinals'].append(row['candidate_ordinal'])
            if duplicate:
                same['repeat_count']+=1;same['candidate_states'][str(row['candidate_ordinal'])]=row.get('state_id','UNKNOWN')
            target=rejected if row.get('rejection_class') else results
            target.append(dict(cohort=index,candidate_ordinal=row['candidate_ordinal'],status=row.get('status'),
                ledger_group=list(groups).index(key),rejection_class=row.get('rejection_class')))
    return dict(recent_cohorts=recent[-2:],global_ledger=list(groups.values()),recent_rejections=rejected,
        historical_results=results,history_policy='two complete cohorts plus entire-run parent/action ledger')


def feedback_view(f):
    m=f.manager
    def perf(identity):
        row=f.measurements.get(identity,{})
        return dict(state_id=identity or 'NONE',candidate_ordinal=row.get('candidate_ordinal','UNKNOWN'),
            speedup=row.get('speedup','UNKNOWN'),measurement_status=row.get('measurement_status','UNKNOWN'),
            noise_flagged=row.get('noise_flagged','UNKNOWN'),classification=m.classifications.get(identity,'UNKNOWN'))
    active=perf(m.active_state);incumbent=perf(m.incumbent_state)
    recent=deepcopy(f.history[-1].get('cohort_outcomes',[])) if f.history else []
    latest=recent[-1] if recent else {}
    linked=latest.get('duplicate_of') or latest
    fb=dict(m.feedback(f.serials),active=active,incumbent=incumbent,parent=perf(m.states[m.active_state].base_state_id),
        latest_candidate=latest,recent_cohort=recent,remaining_budget=dict(http=f.budget.http_limit-f.budget.http,candidates=f.budget.remaining))
    fb['confirmation']={name:r.get('measurement_status','UNKNOWN') for name,r in [('active',active),('incumbent',incumbent),('latest_candidate',linked)]}
    fb['noise']={name:r.get('noise_flagged','UNKNOWN') for name,r in [('active',active),('incumbent',incumbent),('latest_candidate',linked)]}
    return fb
