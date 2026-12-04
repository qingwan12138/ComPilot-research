"""Offline compiler facts and neutral projections; no execution or model client."""
from copy import deepcopy
import json
import re
from hashlib import sha256
from itertools import combinations
from phase2_g.state import State
from .grounding import axis_proof, normalize
from .parameters import instantiate
from .filters import parallel_noop
from .prompt import sanitize

GROUPS=('identity','receivers','axes','bounds','access','primitives','parameters','history','feedback')
OPS=('Parallelize','Tile2D','Tile3D','Unroll','Interchange','Reverse','Skew','Fuse')
CONDITIONS={
    'Parallelize':'L0/L1 only; one native axis; complete shared owners; native dependence legality required.',
    'Tile2D':'Two consecutive axes in one compatible scope; positive sizes; native legality required.',
    'Tile3D':'Three consecutive axes in one compatible scope; positive sizes; native legality required.',
    'Unroll':'One axis; integer factor >=2 within known extent; native legality required.',
    'Interchange':'Two distinct compatible axes; native legality required.',
    'Reverse':'One axis; native legality required.',
    'Skew':'Two compatible axes; native solver and legality required.',
    'Fuse':'Two receivers with compatible scopes; native binding and legality required.'}

def wire(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)

def evidence_identity(state):
    return dict(program=state.program,state_id=state.state_id,certificate=sha256(wire(state.to_dict()).encode()).hexdigest())

def bind_record(state,record):
    """Archive reader binds metadata to the actual sealed State, never tree alone."""
    result=deepcopy(record);result['certified_identity']=evidence_identity(state);return result

def token_count(value):
    """Exact Unicode lexical count, NOT a model-token estimate."""
    return len(re.findall(r'\w+|[^\w\s]',wire(value)))

def scan(value):
    """Reject decision annotations and fingerprints, including nested JSON strings."""
    if isinstance(value,dict):
        for key,item in value.items():
            normalized=re.sub(r'[^a-z]','',key.lower())
            if key!='ranking' and any(s in normalized for s in ('recommend','suggest','prefer','bestaction','priority','score','nextaction','rank','heuristic','chosenaction','sha256','elf')):
                raise ValueError('non-neutral or private field: '+key)
            if key=='ranking' and item is not None:raise ValueError('ranking must be null')
            scan(item)
    elif isinstance(value,(list,tuple)):
        for item in value:scan(item)
    elif isinstance(value,str):
        if re.search(r'[0-9a-fA-F]{64}',value):raise ValueError('full fingerprint leaked')
        if re.search(r'\b(recommended_action|best_action|action_priority|optimization_score|next_action)\b',value):
            raise ValueError('decision annotation leaked')
        try:decoded=json.loads(value)
        except (ValueError,TypeError):return
        if isinstance(decoded,(dict,list)):scan(decoded)

def _bound(node,ancestors,node_ids):
    lower=node.get('lower','UNKNOWN');upper=node.get('upper','UNKNOWN');condition=node.get('condition','UNKNOWN')
    tokens=set(re.findall(r'[A-Za-z_]\w*',str(lower)+' '+str(upper)+' '+str(condition)))
    deps=[node_ids[wire(a['node_id'])] for a in ancestors if a.get('ast_name',a.get('name')) in tokens]
    numeric=type(lower) is int and type(upper) is int and upper>lower
    kind=('ITERATOR_DEPENDENT_NON_RECTANGULAR' if deps else 'STATIC_NUMERIC' if numeric else
          'MIXED_OR_UNKNOWN' if 'UNKNOWN' in (lower,upper,condition) else 'SYMBOLIC_OR_DYNAMIC')
    return dict(lower=lower,upper=upper,condition=condition,extent=upper-lower if numeric and not deps else 'UNKNOWN',
                classification=kind,dependent_axes=deps)

def structural_targets(state):
    """Geometric enumeration, never a legality claim or optimization ranking."""
    for receiver,block in sorted(state.tree.items()):
        rank=max(len(s['levels']) for s in block.values())
        for op in OPS:
            if op in ('Tile2D','Tile3D','Skew'):
                width=3 if op=='Tile3D' else 2;levels=[tuple(range(i,i+width)) for i in range(rank-width+1)]
            elif op=='Interchange':levels=list(combinations(range(rank),2))
            else:levels=[(i,) for i in range(rank)]
            for level in levels:
                others=[r for r,b in sorted(state.tree.items()) if r!=receiver and any(len(s['levels'])>level[0] for s in b.values())] if op=='Fuse' else [None]
                for other in others:
                    factors=[2]*({'Tile2D':2,'Tile3D':3,'Unroll':1}.get(op,0))
                    args=([other] if other else [])+[f'L{i}' for i in level]+list(map(str,factors))
                    yield dict(op=op,receiver=receiver,levels=list(level),other=other,factors=factors,dsl=f'{receiver}.{op}('+','.join(args)+')',base_state_id=state.state_id)

def build_cse(state,*,serial,program_id,workload_size,target_profile='UNKNOWN',record=None,feedback=None):
    """Build from any certified State. record is optional exact-state archive evidence.

    The archive reader authenticates bytes. A record from another state is rejected,
    including ROOT evidence supplied for a child. No opcode legality is inferred.
    """
    State.from_dict(state.to_dict())
    if type(serial) is not int or serial<0:raise ValueError('short serial required')
    if record is not None and (record.get('certified_identity')!=evidence_identity(state) or record.get('semantics',{}).get('tree')!=state.tree):
        raise ValueError('metadata does not belong to this certified state')
    record=record or {};tree=state.tree;unknown=['certified dependence relations','performance/feedback unless supplied']
    roles=[r for group in state.prompt_contract(serial)['SCOPE_GROUPS'] for r in group['roles']]
    grouped={};paths={};nodes={}
    for receiver,block in tree.items():
        for name,spec in block.items():
            for level,node in enumerate(spec['levels']):
                key=wire(node['node_id']);nodes.setdefault(key,node);paths.setdefault(key,spec['levels'][:level])
                grouped.setdefault(key,[]).extend(r for r in roles if r['receiver']==receiver and r['computation']==name and r['level']==level)
    order=sorted(nodes,key=lambda k:(nodes[k].get('ast_line',10**9),k))
    ids={k:f'X{i}' for i,k in enumerate(order)};axes=[];bounds=[]
    for key in order:
        n=nodes[key];proof=axis_proof(state,grouped[key])
        axis=dict(axis_id=ids[key],native_node_id=n['node_id'],parent_axis_id=ids.get(wire(n.get('parent'))),
            ancestor_path=[ids[wire(a['node_id'])] for a in paths[key]],owners=proof['owners'],
            ownership='SHARED' if len(proof['owners'])>1 else 'PRIVATE',
            aliases=[dict(receiver=r['receiver'],computation=r['computation'],role=r['id'],level=r['level']) for r in grouped[key]],
            alias_proof='NATIVE_NODE_OWNERS_ANCESTOR_PATH_EQUAL',evidence_path='state.tree/'+key)
        bound=dict(axis_id=ids[key],**_bound(n,paths[key],ids))
        variants=[]
        for r in grouped[key]:
            other=tree[r['receiver']][r['computation']]['levels'][r['level']]
            v={field:other.get(field,'UNKNOWN') for field in ('lower','upper','condition')}
            if v not in variants:variants.append(v)
        if len(variants)>1:
            bound.update(classification='MIXED_OR_UNKNOWN',extent='UNKNOWN',conflicting_alias_bounds=variants)
            unknown.append('conflicting alias bounds at '+ids[key])
        axes.append(axis);bounds.append(bound)
    metadata=record.get('semantics',{}).get('dependence_information',{}).get('data',{})
    receivers=[];access=[]
    for receiver,block in tree.items():
        comps=[]
        for name,spec in block.items():
            m=metadata.get(name,{})
            entry=dict(computation_id=name,computation_name=name,read_buffers=[a.get('buffer_id','UNKNOWN') for a in m['accesses']] if 'accesses' in m else 'UNKNOWN',
                write_buffer=m.get('write_buffer_id','UNKNOWN'),reduction=m.get('comp_is_reduction','UNKNOWN'),
                pieces=spec.get('pieces') or 'UNKNOWN',uncertainty=spec.get('uncertainty') or 'UNKNOWN')
            comps.append(entry)
            access.append(dict(computation_id=name,receiver_id=receiver,metadata=deepcopy(m) if m else 'UNKNOWN',
                evidence_grade='ACCESS_METADATA_ONLY' if m else 'UNKNOWN',evidence_path='result.semantics.dependence_information.data/'+name))
        receivers.append(dict(receiver_id=receiver,computation_ids=list(block),computation_names=list(block),computations=comps))
    if any(c['pieces']=='UNKNOWN' or c['uncertainty']=='UNKNOWN' for r in receivers for c in r['computations']):unknown.append('pieces/uncertainty not recorded')
    if not metadata:unknown.append('access metadata absent for current state')
    def current_interface(dsl):
        try:
            normalize(state,serial,dict(control='APPLY_DELTA',base_state_id=f'S{serial}',state_version=serial,deltas=[dsl]),enabled=True,expected_base_id=state.state_id)
            return dict(stage='G2',structural_status='PASS',native_legality='NOT_PROBED')
        except ValueError as exc:
            return dict(stage='G2' if hasattr(exc,'normalization') else 'G1.1',structural_status='BINDING_REJECTED',reason=getattr(exc,'status','UNKNOWN'),native_legality='NOT_PROBED')
    geometric=list(structural_targets(state));primitives=[]
    for op in OPS:
        targets=[]
        for i,p in enumerate(record.get('probes',[])):
            t=p['target']
            if t['op']!=op:continue
            if t.get('base_state_id')!=state.state_id:raise ValueError('probe belongs to another state')
            raw=p.get('raw') or {};native=raw.get('status');historical=p.get('interface',{})
            calls=raw.get('calls',[])
            witnesses=[(j,w) for j,w in enumerate(calls) if w.get('operation')=='legality']
            witness=witnesses[-1][1] if witnesses else {}
            healthy=bool(witnesses) and not any(w.get('exception') for w in calls)
            feasible=healthy and native=='CERTIFIED' and witness.get('legality') is True and bool(witness.get('isl_ast'))
            infeasible=healthy and native=='illegal' and witness.get('legality') is False
            try:
                normalize(state,serial,dict(control='APPLY_DELTA',base_state_id=f'S{serial}',state_version=serial,deltas=[t['dsl']]),enabled=True,expected_base_id=state.state_id)
                current=dict(stage='G2',coordinate_adapter='R3.1A',status='PASS')
            except ValueError as exc:
                current=dict(stage='G2' if hasattr(exc,'normalization') else 'G1.1',coordinate_adapter='R3.1A',
                    status='BINDING_REJECTED',reason=getattr(exc,'status','UNKNOWN'))
            feasibility=('PROVEN_FEASIBLE' if feasible else 'PROVEN_INFEASIBLE' if infeasible else
                         'BINDING_REJECTED' if p.get('classification')=='BINDING_SCOPE_REJECTED' else 'UNKNOWN')
            targets.append(dict(dsl=t['dsl'],receiver=t['receiver'],levels=t['levels'],factors=t.get('factors',[]),
                other=t.get('other'),feasibility=feasibility,native_binder_status=native or 'NOT_PROBED',
                historical_interface={k:historical[k] for k in ('stage','status','code','error') if historical.get(k) is not None},
                current_interface=current,evidence_path=f'result.probes/{i}',
                native_witness_path=f'result.probes/{i}/raw/calls/{witnesses[-1][0]}' if witnesses else 'UNKNOWN'))
        tested=len(targets);seen={t['dsl'] for t in targets}
        omitted=[t for t in geometric if t['op']==op and t['dsl'] not in seen]
        targets.extend(dict(dsl=t['dsl'],receiver=t['receiver'],levels=t['levels'],factors=t['factors'],other=t['other'],
            feasibility='NOT_PROBED',native_binder_status='NOT_PROBED',historical_interface='NOT_PROBED',current_interface=current_interface(t['dsl']),evidence_path='structural enumeration only') for t in omitted)
        primitives.append(dict(operation=op,structural_preconditions=CONDITIONS[op],scope='exact target and exact certified state only',
            default_feasibility='NOT_PROBED',targets=targets,coverage=dict(tested=tested,
            native_certified=sum(t['feasibility']=='PROVEN_FEASIBLE' for t in targets),
            native_illegal=sum(t['feasibility']=='PROVEN_INFEASIBLE' for t in targets),omitted=len(omitted),
            total_structural_targets=len(targets))))
    parameters=[]
    for i,t in enumerate(t for t in geometric if t['op'] in ('Tile2D','Tile3D','Unroll')):
        if t.get('base_state_id')!=state.state_id:raise ValueError('parameter target belongs to another state')
        response=dict(control='APPLY_DELTA',base_state_id=f'S{serial}',state_version=serial,deltas=[t['dsl']])
        try:
            normalized,_=normalize(state,serial,response,enabled=True,expected_base_id=state.state_id)
            plans,audit=instantiate(state,serial,normalized,remaining=4)
            status=audit['status'];reason=audit.get('reason')
            consistent=True if status=='INSTANTIATED' else 'UNKNOWN'
        except ValueError as exc:status='BINDING_REJECTED';reason=getattr(exc,'status','UNKNOWN');consistent='UNKNOWN'
        parameters.append(dict(target=t['dsl'],status=status,boundaries_complete_and_consistent=consistent,
            fallback_reason=reason,static_extents=audit.get('bounds','UNKNOWN') if status=='INSTANTIATED' else 'UNKNOWN',
            native_parameter_legality='UNKNOWN',evidence_path='current state + frozen normalize/instantiate'))
    parallel=[]
    for i,step in enumerate(state.receipt.get('steps',[])):
        match=re.fullmatch(r'(comp\d+)\.Parallelize\(L(\d+)\)',step.get('action',''))
        if match:
            for spec in step.get('before',{}).get(match[1],{}).values():
                levels=spec.get('levels',[])
                if int(match[2])<len(levels):
                    node_id=levels[int(match[2])]['node_id'];key=wire(node_id)
                    if key in ids and not any(x['native_node_id']==node_id for x in parallel):
                        parallel.append(dict(native_node_id=node_id,axis_id=ids[key],evidence_path=f'state.receipt.steps/{i}',status='HISTORICAL_TRANSFORM_CURRENT_EFFECT_UNKNOWN'))
    duplicates=[]
    for t in geometric:
        if t['op']!='Parallelize':continue
        proof=parallel_noop(state,dict(deltas=[t['dsl']]),serial)
        if proof['status']=='IDEMPOTENT_SCOPE':
            duplicates.append(dict(action=t['dsl'],status=proof['status'],owners=proof['owners'],
                prior_step=proof['prior_step'],reason='identical native owner/path and no intervening structural transform'))
    perf=lambda:dict(state_id='UNKNOWN',speedup='UNKNOWN',measurement_status='UNKNOWN',noise_flagged='UNKNOWN')
    fb=dict(parent=perf(),active=perf(),incumbent=perf(),confirmation='UNKNOWN',noise='UNKNOWN',
        remaining_budget=dict(http='UNKNOWN',candidates='UNKNOWN'),exploration=dict(anchor='UNKNOWN',remaining_depth='UNKNOWN'),retained_states='UNKNOWN')
    if feedback is not None:fb.update(deepcopy(feedback))
    c=dict(identity=dict(program_id=program_id,workload_size=workload_size,target_profile=target_profile,state_id=f'S{serial}',
        state_version=serial,analysis_version='r3.1c-cse-v2',analysis_status='PARTIAL',unknown_facts=unknown),
        receivers=receivers,axes=axes,bounds=bounds,access=dict(dependence_status='ACCESS_METADATA_ONLY' if metadata else 'UNKNOWN',
        proven_dependences='UNKNOWN',relations=access),primitives=primitives,
        parameters=dict(axis_bounds=deepcopy(bounds),targets=parameters,unprobed_targets='UNKNOWN',policy='frozen P v2; no ranked parameters emitted'),
        history=dict(prefix=list(state.prefix),executed_transforms=list(state.prefix),parallel_nodes=parallel,
            parent_state='NONE' if state.base_state_id is None else 'UNKNOWN',duplicate_facts=duplicates,unproven_duplicates='UNKNOWN',recent_rejections='UNKNOWN'),
        feedback=fb,ranking=None,ordering='native AST line; receiver/computation canonical order; fixed primitive enum, no optimization priority')
    c=sanitize(c,{state.state_id:serial});scan(c);return c

def compact(cse):
    """Lossless core bounds/ownership, detail pointers for verbose target receipts."""
    c=deepcopy(cse)
    def table(fields,rows):return dict(columns=fields,rows=[[r[f] for f in fields] for r in rows])
    axes=[]
    for a in cse['axes']:
        a=deepcopy(a);a['aliases']=[[v[k] for k in ('receiver','computation','role','level')] for v in a['aliases']];axes.append(a)
    c['axes']=table(['axis_id','native_node_id','parent_axis_id','owners','ownership','aliases'],axes)
    c['axes']['alias_columns']=['receiver','computation','role','level']
    c['receivers']=table(['receiver_id','computation_id','read_buffers','write_buffer','reduction','pieces','uncertainty'],
        [dict(x,receiver_id=r['receiver_id']) for r in cse['receivers'] for x in r['computations']])
    c['bounds']=table(['axis_id','lower','upper','condition','extent','classification','dependent_axes'],cse['bounds'])
    conflicts=[b for b in cse['bounds'] if 'conflicting_alias_bounds' in b]
    if conflicts:c['bounds']['conflicting_alias_bounds']=deepcopy(conflicts)
    c['access']=dict(dependence_status=cse['access']['dependence_status'],proven_dependences=cse['access']['proven_dependences'],
        expressions=[dict(computation=r['computation_id'],write=r['metadata'].get('write_access_relation','UNKNOWN'),
            reads=[a.get('access_str','UNKNOWN') for a in r['metadata'].get('accesses',[])],
            reduction=r['metadata'].get('comp_is_reduction','UNKNOWN')) for r in cse['access']['relations'] if isinstance(r['metadata'],dict)],
        detail_query='access/<computation_id>; expressions are metadata, never a dependence proof')
    c['primitives']=table(['operation','tested','native_certified','native_illegal','omitted'],
        [dict(operation=p['operation'],**p['coverage']) for p in cse['primitives']])
    c['primitives']['detail_query']='primitive/<operation>: conditions and exact-target receipts; omitted targets NOT_PROBED; counts do not imply legality'
    c['primitives']['structural_preconditions']={p['operation']:p['structural_preconditions'] for p in cse['primitives']}
    c['primitives']['structural_status_is_not_native_legality']=True
    grouped={}
    for p in cse['parameters']['targets']:
        op=p['target'].split('.',1)[1].split('(',1)[0]
        key=(op,p['status'],p['fallback_reason']);grouped[key]=grouped.get(key,0)+1
    c['parameters']=dict(native_parameter_legality='UNKNOWN',target_statuses=dict(columns=['primitive','status','fallback_reason','count'],rows=[[op,s,r,n] for (op,s,r),n in grouped.items()]),
        bounds_source='bounds',unprobed_targets=cse['parameters']['unprobed_targets'],detail_query=['group','parameters'])
    scan(c);return c

def detailed(cse,kind,identity):
    if kind=='group' and identity in GROUPS:return deepcopy(cse[identity])
    selectors={'axis':('axes','axis_id'),'receiver':('receivers','receiver_id'),'primitive':('primitives','operation')}
    if kind=='access':rows=cse['access']['relations'];field='computation_id'
    elif kind=='computation':rows=[c for r in cse['receivers'] for c in r['computations']];field='computation_id'
    elif kind in selectors:group,field=selectors[kind];rows=cse[group]
    else:raise ValueError('unknown query type')
    found=[r for r in rows if r[field]==identity]
    if len(found)!=1:raise ValueError('unknown/ambiguous detail identity')
    return deepcopy(found[0])

def augment_request(base_request,*,cse_enabled=False,cse=None):
    if type(cse_enabled) is not bool:raise ValueError('explicit boolean required')
    result=deepcopy(base_request)
    if cse_enabled:
        if cse is None:raise ValueError('CSE required')
        scan(cse);result['compiler_semantic_environment']=compact(cse)
    return result
