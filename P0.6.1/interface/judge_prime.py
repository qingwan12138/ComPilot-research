"""Legality-only judge. Reuses original native path and preserves comparable stage definitions."""
import importlib.util,json,sys
from panel import HERE,OLD,ROOT,DATA,freeze,read,write
import judge as old
spec=importlib.util.spec_from_file_location('decision61',HERE.parent/'semantics.py')
ds=importlib.util.module_from_spec(spec);spec.loader.exec_module(ds)
def main():
    rows,cases,_=freeze()
    vg=old.current_binding()
    old.HERE=HERE;old.DATA=DATA
    vg.coordinates.CACHE=DATA/'coordinate-witnesses'
    for c in cases.values():old.source_evidence(c)
    (HERE/'judgments').mkdir(exist_ok=True)
    results=[];history={}
    pools=old.witness_pool(cases)
    past=[json.loads(s) for s in (OLD/'requests.jsonl').read_text().splitlines()]
    with old.programs(cases) as programs:
        for row in rows:
            case=cases[row['context_id']];pr,ids=programs[case['kernel'],case['size']]
            files=sorted((HERE/'http').glob(row['logical_id']+'.attempt[12].json'))
            e=read(files[-1]);text=e['response']['choices'][0]['message']['content']
            p=decl=None;rejection=None
            if e['finish_reason']=='stop':
                try:
                    p,decl,_=ds.parse_arm(text,'Bprime')
                    ds.precheck('Bprime',decl,p,case['active'] is not None)
                except (ds.DecisionError,ds.frozen.ProposalError) as exc:rejection=str(exc)
            # Run original action/parser/native stages even when contract precheck rejects.
            r=old.annotate(row,case,pr,ids,vg,history)
            r.update(derived_decision=None,B_contract_effective=False,B_contract_label_ok=False,contract_rejection=rejection,semantic_duplicate=False)
            if p and (r.get('canonical') or r['stop']):
                cur,shape,err=(old.historical_shape(case,pr,ids,vg,history) if not r['stop'] else (None,None,None))
                if err:r['contract_rejection']=err
                else:
                    try:
                        ds.frozen.validate_decision(decl,p,cur,skeleton=r.get('canonical_skeleton'),current_skeleton=shape)
                        r['B_contract_label_ok']=True
                    except ds.DecisionError:pass
                    if not rejection:
                        try:r['derived_decision']=ds.classify('Bprime',decl,p,cur,r.get('canonical_skeleton'),shape,r.get('canonical'),(case['active'] or {}).get('canonical'))
                        except ds.DuplicateError as exc:r.update(semantic_duplicate=True,contract_rejection=str(exc))
                        except ds.DecisionError as exc:r['contract_rejection']=str(exc)
            r['B_contract_effective']=bool(r['novel_legal'] and r['B_contract_label_ok'])
            r['strict_decision_ok']=r['derived_decision'] is not None
            r['effective']=bool(r['novel_legal'] and r['strict_decision_ok'])
            if r.get('canonical') and r['legal']:
                r['outcome']='effective' if r['effective'] else 'duplicate' if not r['novel_legal'] or r['semantic_duplicate'] else 'decision_invalid'
            results.append(r)
    for r in results:
        if r['stop']:
            c=cases[r['context_id']];src=read(ROOT/c['program'])['source']
            witnesses=pools[c['kernel'],c['size']]+[dict(source=src,canonical=w['canonical'],dsl=w['dsl'],witness_path=w['judgment_path'],type='same_context_native_legal',arm=w['arm']) for w in past+results if w['context_id']==r['context_id'] and w['legal']]
            for w in witnesses:
                if w['source']==src and old.normalize(w['dsl']) not in c['seen_text'] and w['canonical'] not in c['seen_ast']:
                    r.update(stop_class='CONFIRMED_PREMATURE',stop_witness=w);break
        write(HERE/r['judgment_path'],r)
    omit={'steps','prefix_calls','final_native_ast','final_native_info','final_legality_dsl'}
    (HERE/'requests.jsonl').write_text(''.join(json.dumps({k:v for k,v in r.items() if k not in omit})+'\n' for r in results))
if __name__=='__main__':main()
