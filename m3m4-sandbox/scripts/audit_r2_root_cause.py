"""R2.3: stdlib-only, offline observation of sealed R2.2 evidence. No framework imports."""
import argparse
from collections import Counter,defaultdict
import difflib
import hashlib
import json
from pathlib import Path
import re
import subprocess

COMMIT='d77c013f4d8e69b1530ba4f210f6eb16a3cc57be'
ARCHIVE_SHA='b160edae71c77948aa0985cb95fa07d025eca31d02781f776016ec7edbaef18f'
NAME='compilot-r22-pilot-d77c013-20261204'


def dump(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(v):return hashlib.sha256(dump(v).encode()).hexdigest()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def alpha(v):return re.sub(r'state-[0-9a-f]{64}','state-<RUN_LOCAL_ID>',dump(v))
def raw_text(receipt):
    raw=receipt.get('raw_response') or {}
    try:return raw['choices'][0]['message']['content']
    except (KeyError,IndexError,TypeError):return None


def differences(a,b,path=''):
    if type(a)!=type(b):return [dict(path=path,left=a,right=b)]
    if isinstance(a,dict):
        out=[]
        for k in sorted(a.keys()|b.keys()):out+=differences(a.get(k),b.get(k),path+'/'+k)
        return out
    if isinstance(a,list):
        out=[]
        for i in range(max(len(a),len(b))):out+=differences(a[i] if i<len(a) else None,b[i] if i<len(b) else None,path+'/'+str(i))
        return out
    return [] if a==b else [dict(path=path,left=a,right=b)]


def stop_pattern(text,prior):
    text=text or '';lower=text.lower();statuses=[r['outcome_statuses'] for r in prior]
    rejected=bool(prior) and all(s and all(x not in ('CONFIRMED','UNCONFIRMED','STOP','REVERT_INCUMBENT','RESET_ROOT') for x in s) for s in statuses)
    explicit=bool(re.search(r'optimal|no further|no more|best possible|cannot.*improv|already.*optimi',lower))
    bare=re.sub(r'</?schedule>','',lower)
    return dict(explicit_optimality_or_no_more_claim=explicit,last_three_all_rejected=rejected,
        rejection_revert_pattern=any('REVERT_INCUMBENT' in s for s in statuses) and any(any('CONFLICT' in x or 'REJECTED' in x or x in ('INVALID_SUBMISSION','STALE_ROLE') for x in s) for s in statuses),
        reason_visibility='BARE_STOP_NO_REASON' if not text or re.sub(r'[\s`{}":]','',bare) in ('stop','jsoncontrolstop','controlstop') else 'RAW_TEXT_AVAILABLE',
        causal_attribution='UNKNOWN: preceding rejection is an association, not a demonstrated cause')


class Audit:
    def __init__(self,archive_root,repo):
        self.base=archive_root;self.root=archive_root/NAME;self.repo=repo
        self.normal=read(self.root/'normalized-evidence.json');self.by_id={r['id']:r for r in self.normal['runs']}
        self.runs={};self.payloads={};self.events={}

    def ref(self,run,line=None,pointer=None):
        v=dict(path=f'runs/{run}/events.jsonl')
        if line is not None:v['line']=line
        if pointer:v['pointer']=pointer
        return v

    def load_run(self,run):
        rid=run['id'];folder=self.root/'runs'/rid
        es=[json.loads(line) for line in (folder/'events.jsonl').read_text(encoding='utf8').splitlines()]
        self.events[rid]=es;source=lambda n:self.ref(rid,n)
        root=es[0]['root_state'];states={root['state_id']:root};state_rows={};nodes={'root':root['state_id']}
        selected={}
        for n,e in enumerate(es,1):
            if e.get('candidate_ordinal') is not None and e['status'] not in ('CANDIDATE_STARTED','A_POST_RECEIPT','A_ROW'):
                selected[e['candidate_ordinal']]=(n,e)
        cache=read(folder/'controller/run-cache.json')['payload'] if run['arm']=='A' else {}
        cache_by_dsl={}
        for key,value in cache.get('builds',{}).items():
            scope,dsl=json.loads(key);cache_by_dsl[dump(dsl)]=dict(elf=value[1].rsplit('/',1)[-1],ref='runs/'+rid+'/controller/run-cache.json',entry=key)
        attempts=[]
        for normalized in run['attempts']:
            ordinal=normalized['ordinal'];line,e=selected[ordinal];row=e.get('row') or e;state=e.get('certified_state') or row.get('certified_state')
            if state:
                states[state['state_id']]=state;state_rows[state['state_id']]=ordinal
                if row.get('child_id'):nodes[row['child_id']]=state['state_id']
            transition=row.get('transition') or {};validation=row.get('validation') or {};measurement=row.get('measurement') or {}
            schedule=state['prefix'] if state else e.get('full_schedule');canonical=e.get('canonical') or transition.get('canonical')
            elf=e.get('elf_sha256') or validation.get('so_sha256') or validation.get('library_sha256');elf_source='event receipt'
            if not elf and schedule and dump(schedule) in cache_by_dsl:
                elf=cache_by_dsl[dump(schedule)]['elf'];elf_source=cache_by_dsl[dump(schedule)]
            if elf:
                artifact=folder/'native/run/native-artifacts'/elf
                assert artifact.is_file() and sha(artifact)==elf,(rid,ordinal,'ELF missing/mismatch')
            steps=transition.get('steps') or [];last=steps[-1] if steps else {};native=last.get('compiler_receipt') or {}
            attempts.append(dict(ordinal=ordinal,http=normalized['http'],source=source(line),status=normalized['raw_status'],
                proposal=e.get('proposal') or row.get('response'),full_schedule=schedule,canonical=canonical,
                state_id=state.get('state_id') if state else row.get('child_state_id'),
                parent_state_id=e.get('parent_state_id') or row.get('parent_state_id'),
                cohort_id=e.get('cohort_id'),candidate_index=e.get('candidate_index'),
                g3_status=normalized['g3_status'],native_legality=normalized['native_legality'],
                validation=normalized['validation_status'],measurement=normalized['measurement_status'],speedup=normalized['speedup'],
                elf_sha256=elf,elf_source=elf_source,schedule_id=normalized['schedule_id'],identity_source=normalized['schedule_identity_source'],
                B=normalized['B'],V=normalized['V'],E=normalized['E'],
                reason=dict(feedback=row.get('feedback'),error=row.get('error'),reason=row.get('reason') or transition.get('reason'),
                    native_status=native.get('status'),native_reason=native.get('reason'),last_action=last.get('action')),
                measurement_ref=measurement.get('measurement_ref'),validation_ref=validation.get('validation_ref')))
        amap={a['ordinal']:a for a in attempts};state_attempt={a['state_id']:a for a in attempts if a['state_id']}
        rounds=[];current=None;active=root['state_id'];inc=root['state_id'];best=1.;updates=[];switches=[];seen_a_rows=set()
        for n,e in enumerate(es,1):
            status=e['status']
            if status=='POST_STARTED':
                if current is not None:rounds.append(current)
                current=dict(http=e.get('http') or e['ledger']['http'],source=source(n),request=e.get('request'),
                    receipt_source=None,response=None,raw_output=None,outcome_statuses=[],candidate_ordinals=[],
                    active_before=active,incumbent_before=inc,incumbent_speedup_before=best)
            if status in ('POST_RECEIPT','A_POST_RECEIPT') and current is not None:
                rec=e['receipt'];current.update(receipt_source=source(n),response=rec.get('response'),raw_output=raw_text(rec),
                    input_tokens=rec.get('input_tokens'),output_tokens=rec.get('output_tokens'),finish_reason=rec.get('finish_reason'))
                self.payloads[rid,current['http']]=rec.get('raw_request')
                current['payload_sha256']=digest(rec.get('raw_request'))
            ordinal=e.get('candidate_ordinal')
            if ordinal in amap and selected[ordinal][0]==n:
                if current is not None:current['candidate_ordinals'].append(ordinal)
            if status=='A_ROW':
                row=e['row'];seen_a_rows.add(row['round_id'])
                if current is not None:current['outcome_statuses'].append(row['status'])
                newinc=nodes.get(row.get('incumbent'),inc);newactive=nodes.get(row.get('active'),active)
            elif status=='COHORT_COMPLETE':
                newinc=e['incumbent'];newactive=e['active']
                if current is not None:
                    current['outcome_statuses']=[amap[x]['status'] for x in current['candidate_ordinals']]
            elif status in ('STOP','REVERT_INCUMBENT','RESET_ROOT','NO_PROPOSAL','INVALID_SUBMISSION','STALE_ROLE','STRUCTURE_CONFLICT','SCOPE_CONFLICT'):
                newinc=inc;newactive=inc if status=='REVERT_INCUMBENT' else root['state_id'] if status=='RESET_ROOT' else active
                if current is not None and status not in current['outcome_statuses']:current['outcome_statuses'].append(status)
            else:continue
            if newactive!=active:
                switches.append(dict(source=source(n),http=current['http'] if current else 0,before=active,after=newactive))
            if newinc!=inc:
                a=state_attempt.get(newinc);newbest=a['speedup'] if a and a['speedup'] is not None else None
                updates.append(dict(source=source(n),http=current['http'] if current else 0,previous=inc,state_id=newinc,
                    candidate_ordinal=a['ordinal'] if a else None,search_speedup=newbest,full_schedule=states.get(newinc,{}).get('prefix')))
                best=newbest if newbest is not None else best
            active,inc=newactive,newinc
            if current is not None:current.update(active_after=active,incumbent_after=inc,incumbent_speedup_after=best)
        if current is not None:rounds.append(current)
        for r in rounds:
            if r['candidate_ordinals']:r['outcome_statuses']=[amap[x]['status'] for x in r['candidate_ordinals']]
            r.setdefault('active_after',r['active_before']);r.setdefault('incumbent_after',r['incumbent_before'])
            r.setdefault('incumbent_speedup_after',r['incumbent_speedup_before'])
        selections=list(folder.rglob('finalization/selection.json'));assert len(selections)==1
        selection=read(selections[0]);matches=[a for a in attempts if a['full_schedule']==selection['selected_schedule'] and a['canonical']==selection['selected_canonical']]
        champ=state_attempt.get(inc)
        if selection['selected_schedule']:
            assert matches,(rid,'winner absent');assert champ and champ['full_schedule']==selection['selected_schedule'],(rid,'incumbent reconstruction mismatch')
        chain=[];cursor=champ
        while cursor:
            assert cursor['ordinal'] not in [a['ordinal'] for a in chain]
            chain.append(cursor)
            if run['arm']=='A':break  # A rebuilds complete schedules from root, not from the active parent.
            cursor=state_attempt.get(cursor['parent_state_id'])
        chain.reverse()
        result=dict(run_id=rid,arm=run['arm'],kernel=run['kernel'],seed=run['seed'],termination=run['termination'],
            final_speedup=run['final_confirmed_speedup'],selection=selection,selection_ref=str(selections[0].relative_to(self.root)).replace('\\','/'),
            winner_lineage=chain,incumbent_updates=updates,active_switches=switches,attempts=attempts,rounds=rounds,
            root_state_id=root['state_id'],root_prefix=root['prefix'])
        self.runs[rid]=result
        return result

    def cohorts(self):
        out=[]
        for rid,run in self.runs.items():
            if run['arm']!='C':continue
            es=self.events[rid]
            for n,e in enumerate(es,1):
                if e.get('instantiation',{}).get('status')!='INSTANTIATED':continue
                candidates=[a for a in run['attempts'] if a['cohort_id']==e['cohort_id']]
                assert len(candidates)==e['instantiation']['emitted']
                assert {a['parent_state_id'] for a in candidates}=={e['base_state_id']}
                finish=next((dict(source=self.ref(rid,j+1),active=x['active'],incumbent=x['incumbent']) for j,x in enumerate(es[n:],n) if x['status']=='COHORT_COMPLETE'),None)
                original=candidates[0];pairs=[a for a in candidates[1:] if a['validation']=='VALID' and isinstance(a['speedup'],(int,float)) and original['validation']=='VALID' and isinstance(original['speedup'],(int,float))]
                winners=[a['ordinal'] for a in pairs if a['speedup']>original['speedup']]
                next_rounds=[r for r in run['rounds'] if r['http']>e['http']]
                parent=next((a for a in run['attempts'] if a['state_id']==e['base_state_id']),None)
                active_member=next((a for a in candidates if a['state_id']==finish['active']),None)
                incumbent_round=next(r for r in run['rounds'] if r['http']==e['http'])
                diagnosis={
                    ('01-gemm-MEDIUM-s17-C','c10'):'Original Unroll(2) is fastest among measured choices; factor 220 fails native coordinate rebinding, factors 44/10 are slightly slower. Parent contains parallelization but no inner tile. No proof of parameter optimality.',
                    ('08-gemm-MEDIUM-s89-C','c1'):'All certify. Original (10,10) is 1.676x; tested boundary-cover points are 0.766–0.998x. (240,220) is byte-identical to baseline. This is observed weakness of these specific points on this parent, not an illegal scope.',
                    ('08-gemm-MEDIUM-s89-C','c7'):'Original nested Tile3D is VALID but 0.507x. All three alternatives are native illegal and have UNKNOWN performance; they cannot be called slow.',
                    ('08-gemm-MEDIUM-s89-C','c13'):'Unroll(2)/(4) beat original Unroll(10), but remain below the 1.676x parent/incumbent. Factor 22 fails coordinate witness. Selected non-original changes active, not incumbent.',
                    ('24-3mm-MEDIUM-s17-C','c6'):'Original outer Unroll(4) wins; 180 fails coordinate witness, 36/9 are slower. Factor 9 slightly exceeds prior incumbent but loses to original. Only first region is parallel in this parent.'}[(rid,e['cohort_id'])]
                out.append(dict(run_id=rid,cohort_id=e['cohort_id'],http=e['http'],source=self.ref(rid,n),
                    observational_diagnosis=diagnosis,
                    parent_state=e['base_state_id'],parent_prefix=parent['full_schedule'] if parent else [],
                    instantiation=e['instantiation'],original_response=e['original_response'],candidates=candidates,
                    strict_raw_speedup_winners=winners,comparison_status='COMPARABLE' if pairs else 'UNKNOWN_NO_VALID_PAIR',
                    selected_candidate_ordinal=active_member['ordinal'] if active_member else None,
                    selected_is_nonoriginal=bool(active_member and active_member['candidate_index']>0),
                    incumbent_before_speedup=incumbent_round['incumbent_speedup_before'],
                    nonoriginal_beats_prior_incumbent=any(a['candidate_index']>0 and a['validation']=='VALID' and isinstance(a['speedup'],(int,float))
                        and a['speedup']>incumbent_round['incumbent_speedup_before'] for a in candidates),
                    nonoriginal_selected_and_refreshes_incumbent=bool(active_member and active_member['candidate_index']>0
                        and finish['incumbent']==active_member['state_id'] and finish['incumbent']!=incumbent_round['incumbent_before']),
                    finish=finish,next_rounds=next_rounds,next_request=next_rounds[0]['request'] if next_rounds else None,
                    later_rejections=[dict(http=r['http'],source=r['source'],statuses=r['outcome_statuses']) for r in next_rounds if any(s in ('STRUCTURE_CONFLICT','SCOPE_CONFLICT','CERTIFICATION_REJECTED') for s in r['outcome_statuses'])],
                    causal_verdict='UNKNOWN: observed sequence only; no intervention or paired replay of alternative feedback'))
        assert len(out)==5
        return out

    def compare_pair(self,b,c):
        left=self.runs[b];right=self.runs[c];rows=[]
        for i in range(max(len(left['rounds']),len(right['rounds']))):
            l=left['rounds'][i] if i<len(left['rounds']) else None;r=right['rounds'][i] if i<len(right['rounds']) else None
            item=dict(http=i+1,left=l,right=r)
            if l and r:
                p=self.payloads[b,i+1];q=self.payloads[c,i+1]
                item.update(payload_equal=p==q,payload_equal_after_state_id_mask=alpha(p)==alpha(q),
                    system_equal=[m for m in p['messages'] if m['role']=='system']==[m for m in q['messages'] if m['role']=='system'],
                    sampling_equal={k:v for k,v in p.items() if k!='messages'}=={k:v for k,v in q.items() if k!='messages'},
                    sampling_left={k:v for k,v in p.items() if k!='messages'},sampling_right={k:v for k,v in q.items() if k!='messages'},
                    response_equal=l['response']==r['response'],raw_output_equal=l['raw_output']==r['raw_output'],
                    payload_diff=differences(p,q),state_request_diff=differences(l['request'],r['request']))
            rows.append(item)
        return dict(left=b,right=c,rounds=rows,
            first_exact_prompt_difference=next((r['http'] for r in rows if r.get('payload_equal') is False),None),
            first_parsed_response_difference=next((r['http'] for r in rows if r.get('response_equal') is False),None),
            first_raw_output_difference=next((r['http'] for r in rows if r.get('raw_output_equal') is False),None),
            verdict='Not an identical-input causal comparison. Run-local state IDs and measured feedback are visible; stochastic/numerical service effects cannot be isolated offline.')

    def stop_audit(self):
        out=[]
        for rid,run in self.runs.items():
            for i,r in enumerate(run['rounds']):
                if 'STOP' not in r['outcome_statuses']:continue
                prior=run['rounds'][max(0,i-3):i]
                out.append(dict(run_id=rid,arm=run['arm'],http=r['http'],remaining_http=30-r['http'],
                    remaining_candidates=30-len(run['attempts']),source=r['receipt_source'],raw_output=r['raw_output'],parsed=r['response'],
                    last_three_rounds=prior,stop_request=r['request'],pattern=stop_pattern(r['raw_output'],prior)))
        return out

    def identity_audit(self):
        global_groups=defaultdict(list);unknown=[];redundant=[];within=[]
        for rid,run in self.runs.items():
            sel=run['selection'];seen={sel['baseline_sha256']:[dict(canonical='',full_schedule=[],source=dict(path=run['selection_ref']),kind='baseline')]}
            for a in run['attempts']:
                if a['schedule_id'] is None:unknown.append(dict(run_id=rid,arm=run['arm'],**a))
                elf=a['elf_sha256']
                if not elf:continue
                record=dict(run_id=rid,arm=run['arm'],kernel=run['kernel'],**a)
                global_groups[run['kernel'],elf].append(record)
                prev=seen.get(elf,[])
                if prev and any((x['canonical'],x['full_schedule'])!=(a['canonical'],a['full_schedule']) for x in prev):
                    redundant.append(dict(run_id=rid,arm=run['arm'],**a,prior_equivalent=prev[0]))
                seen.setdefault(elf,[]).append(record)
            for elf,group in seen.items():
                if len({dump([x['canonical'],x['full_schedule']]) for x in group})>1:
                    within.append(dict(run_id=rid,elf_sha256=elf,members=group))
        groups=[dict(kernel=k[0],elf_sha256=k[1],members=g,canonical_variants=len({x['canonical'] for x in g}),
            dsl_variants=len({dump(x['full_schedule']) for x in g})) for k,g in global_groups.items()
            if len({dump([x['canonical'],x['full_schedule']]) for x in g})>1]
        return dict(global_equivalence_groups=groups,within_run_groups=within,observed_later_equivalent_attempts=redundant,
            by_arm={a:dict(later_equivalent_attempts=sum(x['arm']==a for x in redundant),
                B=sum(x['B'] for x in redundant if x['arm']==a),E=sum(x['E'] for x in redundant if x['arm']==a),
                unknown_id_count=sum(x['arm']==a for x in unknown),unknown_statuses=dict(Counter(x['status'] for x in unknown if x['arm']==a))) for a in 'ABCD'},
            missing_id_proposals=unknown,unknown_runs=sorted({x['run_id'] for x in unknown}),
            cost_definition='Later within-run attempt with same ELF as a prior different DSL/canonical (baseline included). Actual B/E counted; potential redundancy, not proof these checks were safely skippable. Cross-run replication is not charged as waste.')

    def deterministic_stops(self):
        out=[]
        for rid,r in self.runs.items():
            if r['arm']!='D':continue
            es=self.events[rid];last=next((n,e) for n,e in reversed(list(enumerate(es,1))) if e.get('certified_state'))
            line,event=last;state=event['certified_state'];tree=state['tree'];specs={name:spec for b in tree.values() for name,spec in b.items()}
            missing=[]
            # Static evidence only: inspect rank-3 inner Tile2D operands and their shared scope.
            for receiver,block in tree.items():
                for name,spec in block.items():
                    if len(spec['levels'])<3:continue
                    owners=spec['levels'][1]['members']
                    absent=[x for x in owners if len(specs[x]['levels'])<=2]
                    if absent:missing.append(dict(receiver=receiver,levels=[1,2],affected=owners,missing_L2=absent))
            stop=next((n,e) for n,e in enumerate(es,1) if e['status']=='STOP')
            out.append(dict(run_id=rid,source=self.ref(rid,line,'/certified_state/tree'),stop_source=self.ref(rid,stop[0]),
                final_prefix=state['prefix'],inner_tiles_with_missing_affected_bounds=missing,
                verdict='Existing Tile prefix triggers STOP' if any('.Tile' in x for x in state['prefix']) else
                    'Static source+tree inference: first eligible inner Tile2D includes initialization computation without L2; extents raises missing affected level; deterministic_proposal catches ValueError and returns STOP. No P cohort is reached.',
                code_sources=['m3m4-sandbox/r2/core.py:238','m3m4-sandbox/r2/core.py:143','m3m4-sandbox/phase2_g/state.py:305','P0.6-final/vg/binding.py:86']))
        return out


def verify_inputs(base,repo):
    archive=base/(NAME+'.tar.gz');assert sha(archive)==ARCHIVE_SHA,'archive digest changed'
    files=read(base/'r22-pilot-d77c013-inputs/postrun-verification.json')['files'];assert len(files)==1928
    for name,expected in files.items():assert sha(base/NAME/name)==expected,name
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()==COMMIT,'audit expects frozen execution checkout'
    changed=subprocess.check_output(['git','diff',COMMIT,'--name-only'],cwd=repo,text=True).splitlines()
    allowed={'m3m4-sandbox/scripts/audit_r2_root_cause.py','m3m4-sandbox/reports/r2-3-root-cause-audit.md','m3m4-sandbox/reports/r2-3-root-cause-audit.json'}
    assert set(changed)<=allowed,changed
    return dict(archive_sha256=ARCHIVE_SHA,verified_files=len(files),source_commit=COMMIT,frozen_tracked_files_unchanged=True)


def render(data):
    lines=['# R2.3 Offline Root-Cause Audit','', '## Material Passport','',
        'Verification Status: ANALYZED. Local archived observations only; no cloud, LLM, native compilation or measurement. Source: d77c013 / report aa83f58. No causal counterfactual was executed.','',
        'Evidence references below are relative to the sealed experiment root; event lines are one-based. JSON contains complete candidate, request/reply and lineage records.','',
        '## 六项核心发现（观测与推断分离）','',
        '| 项目 | 结论 | 核心证据 |','|---|---|---|',
        '| 骨架与零 P 分叉 | B 的 GEMM 高分含内层分块与外层并行组合；C 的三条冠军未达到同一组合。两组 B/C 首轮系统提示/采样配置相同，但完整状态 SHA 已不同；后续测量反馈也不同，不能唯一归因为随机性或 P。 | 下方冠军表、zero_p_pairs 全轮逐字段比较 |',
        f"| P 同父对照 | {sum(bool(c['strict_raw_speedup_winners']) for c in data['p_cohorts'])}/5 组有非原参数严格胜过原参数；仅为搜索计时比较。非原参数被选中并刷新 incumbent 的组数为 {sum(c['nonoriginal_selected_and_refreshes_incumbent'] for c in data['p_cohorts'])}。 | p_cohorts，全部 20 个候选回执 |",
        '| 状态/反馈 | 下一轮反馈只展示选中候选的 last_outcome，并未把整个四候选账本塞进 Prompt。慢但 VALID 的状态仍可能成为 active；后续冲突有时与已签发 Unroll 的结构约束对应，但 STOP 因果不可识别。 | p_cohorts.next_request、finish、later_rejections；r2/core.py:316 |',
        '| STOP | B/C 的 12 个 STOP 全为裸控制指令，没有说明心理理由；其中 4 条到 HTTP 29 才停，不能统称“预算远未耗尽”。未发现统一历史窗口触发点。 | stops 的原文、最后三轮及剩余预算 |',
        '| D 收益 | GEMM：并行约 1.3×，同父 Tile2D 原参数 (48,44) 已约 2.54–2.62×；非原参数仅在 seed17 的搜索值略胜。3mm：依次覆盖三个独立 L0，约 1.27→1.98→3.6×，未触发 P。 | D 逐候选表、deterministic_stops 静态边界证据 |',
        '| ELF/UNKNOWN | 相同 ELF 的不同调度写法导致真实重复物理开销；UNKNOWN 来自拒收前无法构造完整身份，不等同于已验对调度无身份。 | identity 的逐候选与分组明细 |','',
        '### 关键反常轨迹','',
        '- `05-gemm-MEDIUM-s89-B`：Tile2D(10,22) → 再 Tile2D(10,10) → L0 Parallelize，冠军终验 2.649×。对应 C seed89 最终保留单次 Tile2D(10,10)，1.681×；没有认证成功的外层并行与之组合。完整增量链、canonical、ELF 见 runs[run_id].winner_lineage / selection。',
        '- `13-gemm-MEDIUM-s41-B`：重复 L0 并行后 Reverse(L1) → Tile2D(8,11) 将搜索值从约 1.335× 提到 2.770×，后续 Reverse(L0) 到 2.867×；终验 2.857×。中间 Fuse 与前一步 ELF 相同，不能将它当成独立性能增益。C 同种子不触发 P，冠军只是重复并行，终验 1.306×。',
        '- C 的 GEMM 失败路径不同：`01-gemm-MEDIUM-s17-C` HTTP8/11（回复行36/45）对 comp00 的 Tile2D 作用域冲突，HTTP15 原始 Unroll 后 HTTP16/17/19（行75/78/84）再 Tile 被结构约束拒绝；`16-gemm-MEDIUM-s41-C` HTTP5/9（行27/42）同样对 comp00 Tile 作用域冲突，HTTP10 STOP；`08-gemm-MEDIUM-s89-C` HTTP3/12（行18/63）试图并行分块后的内层角色，均 STRUCTURE_CONFLICT，没有提出成功的 L0 并行组合。',
        '- `09-3mm-MEDIUM-s89-C`：首个成功动作是内层 L1 Parallelize，搜索值仅 0.512×；随后仍推进慢状态，所有已测候选均低于 baseline，最终选择 ROOT（1.000×）。这是原始提案与状态推进轨迹，不是 P 扩展引起，因为该 run P=0。',
        '- `08-gemm-MEDIUM-s89-C` 的 c7：原始 Tile3D 候选 0.507×，三个非原候选全部原生非法；active 转到 0.507×，incumbent 留在 1.676×，下一轮结构冲突后 REVERT。c13 的非原 Unroll(2) 为 1.479×，胜过原 Unroll(10) 的 0.909×，但仍低于原父状态 1.676×。后续 L3 Parallelize 冲突、再 STOP；只能确认顺序，不能证明 P 导致 STOP。','',
        '## 1. Final champions and actual incumbent updates','', '| Run | Final speedup | Selected complete DSL | Updates |','|---|---:|---|---:|']
    for rid,r in data['runs'].items():
        lines.append(f"| {rid} | {r['final_speedup']:.6f} | `{'; '.join(r['selection']['selected_schedule']) or 'ROOT'}` | {len(r['incumbent_updates'])} |")
        lines.append(f"<!-- source: {r['selection_ref']} -->")
    for pair in data['zero_p_pairs']:
        lines+=['',f"### {pair['left']} vs {pair['right']}",f"First exact request difference: HTTP {pair['first_exact_prompt_difference']}; first parsed-response difference: HTTP {pair['first_parsed_response_difference']}; first raw-output difference: HTTP {pair['first_raw_output_difference']}.",
            'Run-local full state IDs are visible, despite identical system prompts and equivalent root state. State-ID masking is an analysis view only, not equality of actual prompts. Later measured feedback also differs. The archive cannot isolate pure sampling randomness from these input differences.','', '| HTTP | Same system | Same sampling | Same payload | Equal after ID masking | Same parsed action | B outcomes | C outcomes |','|---:|---|---|---|---|---|---|---|']
        for row in pair['rounds']:
            if row['left'] and row['right']:
                lines.append('| '+str(row['http'])+' | '+' | '.join(str(row[k]) for k in ('system_equal','sampling_equal','payload_equal','payload_equal_after_state_id_mask','response_equal'))+' | '+','.join(row['left']['outcome_statuses'])+' | '+','.join(row['right']['outcome_statuses'])+' |')
    lines+=['','## 2–3. All five C parameter cohorts and subsequent feedback','',
        '| Run / cohort | HTTP | Parent prefix | Strictly faster non-original candidate ordinals | Comparison |','|---|---:|---|---|---|']
    for c in data['p_cohorts']:
        lines.append(f"| {c['run_id']} / {c['cohort_id']} | {c['http']} | `{'; '.join(c['parent_prefix']) or 'ROOT'}` | {c['strict_raw_speedup_winners']} | {c['comparison_status']} |")
    for c in data['p_cohorts']:
        lines+=['',f"### {c['run_id']} / {c['cohort_id']} — events line {c['source']['line']}",c['observational_diagnosis'],'',
            '| Candidate | Action | Status | VALID | Search speedup | ELF SHA-256 | Event line |','|---:|---|---|---|---:|---|---:|']
        for a in c['candidates']:
            lines.append(f"| {a['ordinal']} | `{'; '.join(a['proposal'].get('deltas',[]))}` | {a['status']} | {a['validation']} | {a['speedup']} | {a['elf_sha256'] or 'UNKNOWN'} | {a['source']['line']} |")
        lines+=['','Active/incumbent immediately after cohort:','```json',json.dumps(c['finish'],ensure_ascii=False,indent=2),'```',
            'Exact next semantic request (actual wire payload remains at next POST_RECEIPT /receipt/raw_request):','```json',json.dumps(c['next_request'],ensure_ascii=False,indent=2),'```',
            'Later rejection rounds: '+', '.join(f"HTTP {x['http']} ({'/'.join(x['statuses'])})" for x in c['later_rejections'])+'. Causation remains UNKNOWN.']
    lines+=['','## 4. Early STOP (raw reasons, not inferred motives)','', '| Run | HTTP | Remaining HTTP/candidates | Last-three statuses | Reason visibility |','|---|---:|---|---|---|']
    for s in data['stops']:
        lines.append(f"| {s['run_id']} | {s['http']} | {s['remaining_http']}/{s['remaining_candidates']} | {'; '.join(','.join(r['outcome_statuses']) for r in s['last_three_rounds'])} | {s['pattern']['reason_visibility']} |")
        lines+=['',f"STOP source: `{s['source']['path']}:{s['source']['line']}`",'```text',s['raw_output'] or 'UNKNOWN','```']
    lines+=['','B/C maximum observed input is 3,645 tokens against the frozen 8,192 context. STOP locations vary (5, 10, 13, 24, 29 HTTP); grounded request construction exposes last_outcome, not a mandatory fixed-history STOP threshold. This rules out a logged context-cap failure, not unobservable model reasoning. A includes one STOP on HTTP30; it is recorded but not counted as early.']
    lines+=['','## 5. Deterministic D trajectories','',
        'D stops through the frozen deterministic proposal path, not an LLM motive. See r2/core.py deterministic_proposal: uncovered legal L0 regions first, then eligible Tile2D at positive levels; lack of eligible/static-bound tile falls back to STOP. For 3mm, shared L1 scope includes initialization computations without L2: G2 permits trailing padding, but P extents requires complete bounds for all affected computations. The deterministic path therefore returns STOP before a P cohort. This is a static source/tree inference, not a new native test.','',
        '| Run | Candidate | Complete schedule | Search speedup | Measured status | Event line |','|---|---:|---|---:|---|---:|']
    for rid,r in data['runs'].items():
        if r['arm']=='D':
            for a in r['attempts']:lines.append(f"| {rid} | {a['ordinal']} | `{'; '.join(a['full_schedule'] or [])}` | {a['speedup']} | {a['measurement']} | {a['source']['line']} |")
    lines+=['','Static D STOP evidence:','```json',json.dumps(data['deterministic_stops'],ensure_ascii=False,indent=2),'```']
    identity=data['identity']
    lines+=['','## 6. ELF equivalence and UNKNOWN identities','',identity['cost_definition'],'',
        '| Arm | Later equivalent attempts | Actual B | Actual E | Missing schedule identity | Failure classes |','|---|---:|---:|---:|---:|---|']
    for a,x in identity['by_arm'].items():lines.append(f"| {a} | {x['later_equivalent_attempts']} | {x['B']} | {x['E']} | {x['unknown_id_count']} | {x['unknown_statuses']} |")
    lines+=['','A single unknown schedule ID makes a run distinct-schedule curve None; aggregation propagates None. The affected run IDs and every missing-identity proposal are in JSON. Numerical-VALID identities remain separately traceable; malformed/rejected proposals must not be invented into canonical schedules.','',
        '## Integrity and inference limits','', '```json',json.dumps(data['integrity'],indent=2),'```',
        'No significance claim is made from three seeds. Numerical superiority within a search cohort is descriptive and is not a separately finalized superiority test. No unmeasured candidate receives an inferred performance. Equal ELF hashes prove identical artifact bytes, not that required protocol replication may be skipped.','',
        'Fallacy scan: 11/11 considered — Simpson, ecological, Berkson, collider, base-rate, regression-to-mean, survivorship, look-elsewhere, garden-of-forking-paths, correlation/causation, reverse-causality. This is a complete descriptive audit of the frozen sample, not a new hypothesis test. All failures and missing identities are retained; cross-arm differences and temporal ordering are not assigned causal interpretations.']
    lines+=['','## Appendix: complete canonical, champion lineage and incumbent replacements']
    for rid,r in data['runs'].items():
        lines+=['',f'### {rid}',f"Source: `{r['selection_ref']}`",'```text',r['selection']['selected_canonical'] or 'ROOT','```',
            '| Candidate / HTTP | Increment or complete A schedule | Search speedup | Event line |','|---|---|---:|---:|']
        previous=[]
        for a in r['winner_lineage']:
            full=a['full_schedule'];delta=full[len(previous):] if r['arm']!='A' and full[:len(previous)]==previous else full
            lines.append(f"| {a['ordinal']} / {a['http']} | `{'; '.join(delta)}` | {a['speedup']} | {a['source']['line']} |")
            previous=full
        lines+=['','Actual incumbent replacements (search values):','```json',json.dumps(r['incumbent_updates'],ensure_ascii=False,indent=2),'```']
    return '\n'.join(lines)+'\n'


def self_test():
    assert alpha({'id':'state-'+'a'*64})==alpha({'id':'state-'+'b'*64})
    assert alpha({'p':1.2})!=alpha({'p':1.3})
    assert differences({'x':1},{'x':2})==[dict(path='/x',left=1,right=2)]
    assert stop_pattern('{"control":"STOP"}',[])['reason_visibility']=='BARE_STOP_NO_REASON'
    assert stop_pattern('<schedule>STOP</schedule>',[])['reason_visibility']=='BARE_STOP_NO_REASON'
    assert not stop_pattern('{"control":"STOP"}',[])['explicit_optimality_or_no_more_claim']
    assert stop_pattern('This is optimal',[])['explicit_optimality_or_no_more_claim']
    print('PASS: offline audit helper self-tests')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path);p.add_argument('--check',action='store_true');p.add_argument('--self-test',action='store_true')
    args=p.parse_args();repo=Path(__file__).resolve().parents[2]
    if args.self_test:self_test();return
    if args.archive is None:p.error('--archive is required')
    integrity=verify_inputs(args.archive,repo);audit=Audit(args.archive,repo)
    for run in audit.normal['runs']:audit.load_run(run)
    data=dict(schema='r2-3-root-cause-audit-v1',integrity=integrity,runs=audit.runs,p_cohorts=audit.cohorts(),
        zero_p_pairs=[audit.compare_pair('13-gemm-MEDIUM-s41-B','16-gemm-MEDIUM-s41-C'),audit.compare_pair('12-3mm-MEDIUM-s89-B','09-3mm-MEDIUM-s89-C')],
        stops=audit.stop_audit(),identity=audit.identity_audit(),deterministic_stops=audit.deterministic_stops())
    assert len(data['runs'])==24
    data['summary']=dict(p_groups=5,p_groups_nonoriginal_beats_original=sum(bool(c['strict_raw_speedup_winners']) for c in data['p_cohorts']),
        p_groups_with_valid_pair=sum(c['comparison_status']=='COMPARABLE' for c in data['p_cohorts']),
        p_groups_selected_nonoriginal=sum(c['selected_is_nonoriginal'] for c in data['p_cohorts']),
        p_groups_nonoriginal_refreshes_incumbent=sum(c['nonoriginal_selected_and_refreshes_incumbent'] for c in data['p_cohorts']),
        model_stop_count=len(data['stops']),early_model_stop_count=sum(s['http']<30 for s in data['stops']),
        BC_bare_stop=sum(s['arm'] in 'BC' and s['pattern']['reason_visibility']=='BARE_STOP_NO_REASON' for s in data['stops']),
        BC_stop_at_http29=sum(s['arm'] in 'BC' and s['http']==29 for s in data['stops']),
        BC_max_input_tokens=max(r['input_tokens'] for run in data['runs'].values() if run['arm'] in 'BC' for r in run['rounds']),
        different_schedule_same_elf_global_groups=len(data['identity']['global_equivalence_groups']),
        unknown_identity_runs=len(data['identity']['unknown_runs']),unknown_identity_proposals=len(data['identity']['missing_id_proposals']),
        potential_redundant_B=sum(x['B'] for x in data['identity']['by_arm'].values()),potential_redundant_E=sum(x['E'] for x in data['identity']['by_arm'].values()))
    assert verify_inputs(args.archive,repo)==integrity
    out=repo/'m3m4-sandbox/reports/r2-3-root-cause-audit'
    outputs={out.with_suffix('.json'):(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode(),out.with_suffix('.md'):render(data).encode()}
    for dest,raw in outputs.items():
        if args.check:assert dest.read_bytes()==raw,('audit output differs',dest)
        else:dest.write_bytes(raw)
    print('PASS: R2.3 '+('checked' if args.check else 'generated')+'; 24 runs, 5 P cohorts; 1928 sealed files unchanged')


if __name__=='__main__':main()
