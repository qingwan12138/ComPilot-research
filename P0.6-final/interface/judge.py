"""Judge collected outputs with strict semantics and native legality. No execution endpoint."""
import csv
import importlib.util
import json
import os
import random
import re
import sys
from pathlib import Path
from contextlib import contextmanager
from freeze import HERE,ROOT,DATA,WRAPPER,digest,read,sha,write
from driver import load_plan
from semantics import parse_output,validate_decision,DecisionError
from protocol import OPS,ProposalError
ACTION=re.compile(r'\bcomp[0-9]+\s*\.\s*[A-Za-z][A-Za-z0-9]*\s*\(',re.I)

def normalize(s):return ''.join((s or '').lower().split())
def complete_block(text):
    tags=list(re.finditer(r'</?\s*schedule\b[^>]*>',text,re.I))
    if len(tags)!=2 or len(re.findall(r'</?\s*schedule\b',text,re.I))!=2:return False
    first,last=tags
    return bool(re.fullmatch(r'<schedule\s*>',first.group(),re.I) and
                re.fullmatch(r'</schedule\s*>',last.group(),re.I) and text[first.end():last.start()].strip())
def contract_fields(text,finished):
    full=bool(finished and complete_block(text))
    fields=dict(complete=full,audit_recovered_dsl=None,audit_recovered_form=None,standalone_stop=False)
    if not finished:return fields,None,None,None,None
    try:proposal,decl,tag=parse_output(text)
    except ProposalError as exc:return fields,None,None,None,str(exc)
    if not full and proposal.actions:
        fields.update(audit_recovered_dsl=proposal.dsl,audit_recovered_form=proposal.form)
    if not full and not proposal.actions:fields['standalone_stop']=True
    return fields,proposal,decl,tag,None
def current_binding():
    p=HERE.parent/'vg/binding.py'
    spec=importlib.util.spec_from_file_location('validated_binding_for_interface',p)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.coordinates.CACHE=DATA/'coordinate-witnesses'
    return module
def role_usage(proposal):
    refs=[x for a in proposal.actions for t,x in zip(OPS[a.op.lower()][1],a.args) if t=='L']
    role=sum(x.startswith('@') for x in refs);levels=len(refs)-role
    mode='MIXED' if role and levels else 'ROLE_ONLY' if role else 'L_ONLY' if levels else 'NONE'
    return dict(role_mode=mode,role_arguments=role,L_arguments=levels)
@contextmanager
def programs(cases):
    import tempfile
    import yaml
    from tiralib.config import BaseConfig
    from tiralib.tiramisu import TiramisuProgram
    work=DATA/'native';work.mkdir(parents=True,exist_ok=True)
    old=os.getcwd();os.chdir(work)
    keys=('HOME','XDG_CONFIG_HOME','XDG_CACHE_HOME','TMPDIR','TMP','TEMP','TIRALIB_DIR')
    oldenv={k:os.environ.get(k) for k in keys};oldtmp=tempfile.tempdir
    try:
        config=yaml.safe_load((ROOT/'configs/config.yaml').read_text());config['workspace']=str(work)
        (work/'config.yaml').write_text(yaml.safe_dump(config))
        for key in keys:
            dest=work if key=='TIRALIB_DIR' else work/key.lower();dest.mkdir(exist_ok=True);os.environ[key]=str(dest)
        tempfile.tempdir=str(work/'tmpdir')
        import compilot_utils as cu
        BaseConfig.base_config.workspace=str(work)
        cache={};setup={}
        for case in cases.values():
            key=case['kernel'],case['size']
            if key in cache:continue
            historical=read(ROOT/case['program']);source=Path(historical['source'])
            random.seed('interface.v1/'+repr(key))
            pr=TiramisuProgram.init_server(source.read_text(),load_annotations=True,load_tree=True,reuse_server=True)
            nest,names,ids=cu.annots_to_c_prog(pr.annotations,True)
            assert nest==historical['nest'] and ids==historical['ids']
            exe=work/(pr.temp_files_identifier+'_server')
            cache[key]=(pr,ids)
            setup['/'.join(key)]=dict(source=str(source),source_sha256=sha(source),native_server=str(exe),native_server_sha256=sha(exe),ids=ids)
        write(HERE/'native-setup.json',setup)
        yield cache
    finally:
        os.chdir(old);tempfile.tempdir=oldtmp
        for k,v in oldenv.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
def historical_shape(case,pr,ids,vg,cache):
    active=case['active']
    if not active:return None,None,None
    key=(case['kernel'],case['size'],active['dsl'])
    if key not in cache:
        proposal,*_=parse_output(active['dsl'])
        try:
            sched,_,_,_,shape=vg.bind(pr,ids,proposal)
            if str(sched)!=active['canonical']:raise RuntimeError('historical candidate canonical changed on replay: '+active['evidence'])
            cache[key]=(proposal,shape,None)
        except vg.BindingError as exc:
            # Persist inability to obtain historical canonical lineage; never silently fall back.
            cache[key]=(proposal,None,'historical replay: '+str(exc))
    return cache[key]
def source_evidence(case):
    for path,expected in case['sources'].items():
        if sha(ROOT/path)!=expected:raise RuntimeError('historical source changed: '+path)
def annotate(row,case,pr,ids,vg,shape_cache):
    lid=row['logical_id'];base=HERE/'http';events=[]
    for f in [base/(lid+'.attempt1.json'),base/(lid+'.attempt2.json')]:
        if f.exists():events.append((f,read(f)))
    if not events or events[-1][1]['finish_reason']=='length' and len(events)!=2:raise RuntimeError('incomplete logical request '+lid)
    for i,(f,e) in enumerate(events,1):
        if e.get('error') or e['http_status']!=200:raise RuntimeError(f'unusable receipt: {f}')
        assert e['logical_id']==lid and e['attempt']==i and e['http_seed']==row['seed']
        if i==2:assert events[0][1]['finish_reason']=='length'
    f,event=events[-1];chosen=event['response']['choices'][0];text=chosen['message']['content'] or ''
    done=chosen['finish_reason']=='stop'
    r=dict(**row,kernel=case['kernel'],size=case['size'],stratum=case['group'],historical_outcome=case['historical_outcome'],P0_success_context=case['P0_success_context'],http_paths=[str(p.relative_to(HERE)) for p,e in events],http_ids=[e['http_id'] for p,e in events],http_attempts=len(events),finish_reason=chosen['finish_reason'],request_id=event['request_id'],complete=False,action=bool(ACTION.search(text)),wrapper_satisfied=bool(re.fullmatch(WRAPPER,text)),parsed=False,bound=False,legal=False,strict_decision_ok=False,decision_required=row['arm'] in ('A','B','C','D'),novel_legal=False,effective=False,historical_exact=False,stop=False,stop_class='NONE',role_mode='NONE',role_arguments=0,L_arguments=0,role_resolved=0,L_resolved=0,duplicate_text=False,duplicate_ast=False,diagnostic=None,judgment_path='judgments/'+lid+'.json')
    contract,proposal,decl,tag,error=contract_fields(text,done)
    r.update(contract)
    raw_bodies=re.findall(r'<schedule\s*>(.*?)</schedule\s*>',text,re.I|re.S)
    r['raw_role_mentions']=re.findall(r'@[A-Za-z_][\w.]*','\n'.join(raw_bodies))
    r['raw_level_mentions']=re.findall(r'\bL(?:-1|[0-9]+)\b','\n'.join(raw_bodies),re.I)
    if not done:return dict(r,outcome='truncated')
    if row['arm'] in ('C','D') and not r['wrapper_satisfied']:
        # The server can terminate generation with a model-level stop token before the
        # grammar has accepted the wrapper. Keep the real reply and the failure denominator.
        return dict(r,outcome='api_wrapper_violation',diagnostic='Server stop before a complete constrained envelope; see raw response and stop_reason')
    if error:return dict(r,outcome='parse_error',diagnostic=error)
    if proposal.actions and not r['complete']:return dict(r,outcome='no_complete_block',diagnostic='Recovery recorded for audit only')
    r.update(declared_decision=decl,raw_decision=tag,dsl=proposal.dsl,parser_form=proposal.form,**role_usage(proposal))
    if not proposal.actions:
        r.update(stop=True,stop_class='UNJUDGED',outcome='stop')
        try:
            if r['decision_required'] or decl is not None:validate_decision(decl,proposal)
            r['strict_decision_ok']=True
        except DecisionError as exc:r['diagnostic']=str(exc)
        return r
    r.update(parsed=True,duplicate_text=normalize(proposal.dsl) in set(case['seen_text']))
    try:
        sched,_,steps,calls,shape=vg.bind(pr,ids,proposal)
    except vg.BindingError as exc:
        steps=exc.steps;calls=exc.calls
        if any(c.get('exception') for c in calls):
            # Retain native diagnostic; compiler assertions/errors are distinct from dependency rejections.
            r['native_exception']=True
        bound=exc.outcome=='illegal' and len(steps)==len(proposal.actions)
        r.update(outcome=exc.outcome,bound=bound,steps=steps,prefix_calls=calls,diagnostic=str(exc))
    else:
        canonical=str(sched);verdict=pr.server.run('legality',sched)
        r.update(bound=True,legal=bool(verdict.legality),steps=steps,prefix_calls=calls,canonical=canonical,canonical_skeleton=shape,duplicate_ast=canonical in case['seen_ast'],historical_exact=bool(verdict.legality) and canonical==case['historical_canonical'],final_legality_dsl=sched.get_legality_str(),final_native_ast=verdict.isl_ast,final_native_info=verdict.additional_info)
        if r['decision_required'] or decl is not None:
            current,cshape,error=historical_shape(case,pr,ids,vg,shape_cache)
            try:
                if error:raise DecisionError(error)
                validate_decision(decl,proposal,current,skeleton=shape,current_skeleton=cshape)
                r['strict_decision_ok']=True
            except DecisionError as exc:r['diagnostic']=str(exc)
        else:r['strict_decision_ok']=True
        r['novel_legal']=r['legal'] and not (r['duplicate_ast'] or r['duplicate_text'])
        r['effective']=r['novel_legal'] and r['strict_decision_ok']
        r['outcome']='effective' if r['effective'] else 'illegal' if not r['legal'] else 'duplicate' if not r['novel_legal'] else 'decision_invalid'
    resolved=[q for s in steps for q in s.get('bindings',[]) if q.get('input','').startswith(('@','L'))]
    r['role_resolved']=sum(q['input'].startswith('@') for q in resolved)
    r['L_resolved']=sum(q['input'].startswith('L') for q in resolved)
    if r['outcome']=='rebind_required' and steps:
        step=steps[-1];failed=proposal.actions[len(steps)-1]
        supplied=[a for typ,a in zip(OPS[failed.op.lower()][1],failed.args) if typ=='L']
        prefix=[q['input'] for q in step.get('bindings',[]) if q.get('input','').startswith(('@','L'))]
        if len(prefix)<len(supplied):
            r.update(first_unresolved_ref=supplied[len(prefix)],first_unresolved_step=len(steps))
    return r
def witness_pool(cases):
    pools={}
    for c in cases.values():
        key=c['kernel'],c['size']
        if key in pools:continue
        base=ROOT/('runs' if c['size']=='MEDIUM' else 'P0.5/runs')
        pool=[]
        for p in sorted(base.glob('*-'+key[0]+'-'+key[1]+'-*/p*/candidate.json')):
            j=read(p)
            if j['outcome']!='ran' or not j.get('canonical'):continue
            source=read(p.parent.parent/'program.json')['source']
            pool.append(dict(source=source,canonical=j['canonical'],dsl=j['proposal'],witness_path=str(p.relative_to(ROOT)),witness_sha256=sha(p),type='historically_verified'))
        pools[key]=pool
    return pools
def main():
    plan,cases=load_plan();vg=current_binding()
    for c in cases.values():source_evidence(c)
    jdir=HERE/'judgments';jdir.mkdir(exist_ok=True)
    shape_cache={};results=[]
    with programs(cases) as cache:
        for row in plan['order']:
            case=cases[row['context_id']]
            r=annotate(row,case,*cache[(case['kernel'],case['size'])],vg,shape_cache)
            results.append(r);write(HERE/r['judgment_path'],r)
    pools=witness_pool(cases)
    for r in results:
        if not r['stop']:continue
        case=cases[r['context_id']];source=read(ROOT/case['program'])['source']
        same_context=[dict(source=source,canonical=w['canonical'],dsl=w['dsl'],witness_path=w['judgment_path'],type='same_context_native_legal') for w in results if w['context_id']==r['context_id'] and w['legal']]
        for w in pools[(r['kernel'],r['size'])]+same_context:
            if w['source']==source and normalize(w['dsl']) not in case['seen_text'] and w['canonical'] not in case['seen_ast']:
                r.update(stop_class='CONFIRMED_PREMATURE',stop_witness=w);break
        write(HERE/r['judgment_path'],r)
    keys=['logical_id','dispatch_index','context_id','kernel','size','stratum','seed','arm','P0_success_context','historical_outcome','http_attempts','http_ids','http_paths','request_id','finish_reason','complete','action','wrapper_satisfied','parsed','bound','legal','novel_legal','strict_decision_ok','effective','historical_exact','duplicate_text','duplicate_ast','stop','stop_class','stop_witness','role_mode','role_arguments','L_arguments','role_resolved','L_resolved','raw_role_mentions','raw_level_mentions','first_unresolved_ref','first_unresolved_step','audit_recovered_dsl','audit_recovered_form','standalone_stop','declared_decision','raw_decision','parser_form','dsl','canonical','diagnostic','outcome','judgment_path']
    assert len(results)==len({x['logical_id'] for x in results})==288
    stages=('complete','parsed','bound','legal','novel_legal','effective')
    for r in results:
        assert all(not r[b] or r[a] for a,b in zip(stages,stages[1:])),('non-nested funnel',r['logical_id'])
    compact=[{k:r.get(k) for k in keys} for r in results]
    for name in ['requests.jsonl','requests.csv']:
        path=HERE/name;tmp=path.with_suffix('.tmp')
        with tmp.open('w',encoding='utf-8',newline='') as f:
            if name.endswith('jsonl'):
                for r in compact:f.write(json.dumps(r,ensure_ascii=False)+'\n')
            else:
                w=csv.DictWriter(f,keys);w.writeheader()
                for row in compact:w.writerow({k:json.dumps(v) if isinstance(v,(dict,list)) else v for k,v in row.items()})
        tmp.replace(path)
    counts={}
    for arm in plan['prompts']:
        a=[r for r in compact if r['arm']==arm];succ=[r for r in a if r['P0_success_context']]
        counts[arm]={k:{'numerator':sum(bool(r[k]) for r in a),'denominator':len(a)} for k in ('complete','action','parsed','bound','legal','novel_legal','effective','stop')}
        counts[arm]['retention']={k:{'numerator':sum(bool(r[k]) for r in succ),'denominator':len(succ)} for k in ('novel_legal','effective','historical_exact')}
        counts[arm]['stop_witness']={k:sum(r['stop_class']==k for r in a) for k in ['CONFIRMED_PREMATURE','UNJUDGED']}
        counts[arm]['roles']={m:{'count':sum(r['role_mode']==m for r in a),'bound':sum(r['bound'] and r['role_mode']==m for r in a),'examples':[r['judgment_path'] for r in a if r['role_mode']==m][:3]} for m in ('L_ONLY','ROLE_ONLY','MIXED','NONE')}
    write(HERE/'stage-counts.json',counts)
    print('Judged 288 logical requests. Main ledger SHA256',sha(HERE/'requests.jsonl'),flush=True)
if __name__=='__main__':main()
