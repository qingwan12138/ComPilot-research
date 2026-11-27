"""Verify receipt counts, recovered transition phases, native results, candidate hashes, and freeze."""
from pathlib import Path
from collections import Counter
import csv,json,subprocess as sp,re
from binaries import run_audit,attrs
P=Path(__file__).resolve().parents[1];E=P/'evidence';R=P.parent
read=lambda p:json.loads(p.read_text())
def output(name,rr):
 with (E/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rr[0]));w.writeheader();w.writerows(rr)
def inspect(d):
 b=run_audit(d);s=read(d/'summary.json');rows=[];der=Counter()
 for f in sorted(d.glob('p*/planner.json')):
  x=read(f); c=read(f.parent/'candidate.json'); assert c==x['record']
  out=c['outcome']; why=x.get('first_failure'); trace=x.get('bindings',[]);calls=x.get('prefix_calls',[])
  attempted=bool(trace or calls)
  native_false=any(q.get('legality') is False for q in calls) or c.get('legality') is False
  n=sum(bool(t.strip()) for t in (x.get('candidate_text') or '').split('+'))
  complete=bool(x.get('canonical')) or (out=='illegal' and len(trace)==n and n>0)
  legal=bool(x.get('canonical')) and not native_false
  assert not legal or (attempted and complete)
  assert not c.get('E') or (legal and c['verification']['status']=='VALID')
  phase=x.get('decision_phase'); derived=x.get('derived_decision')
  if derived:der[derived]+=1
  rows.append(dict(run=d.name,proposal=f.parent.name,T=c.get('T',0),outcome=out,first_failure=why,pre_bind_invalid=why=='decision_precheck',post_bind_invalid=why=='decision_postbind',explicit=x.get('declared_decision'),raw_label=x.get('raw_decision_tag'),decision_phase=phase,explicit_correct=x.get('explicit_correct'),derived_decision=derived,binding_attempted=attempted,full_bound=complete,native_full_legal=legal,native_false_any=native_false,measured=c.get('E',0),feedback=c['feedback'].splitlines()[0],evidence=str(f.relative_to(P))))
 assert len(rows)==s['P'] and sum(r['T'] for r in rows)==s['T']
 counts=Counter(r['outcome'] for r in rows);fails=Counter(r['first_failure'] for r in rows)
 audit=json.loads(sp.check_output([__import__('sys').executable,'-B',str(R/'P0.5/evaluator/audit.py'),str(d)],text=True))
 assert not audit['scratch_survivors'] and not audit['temporary_cpp_o_so'] and not audit['unfinished_retention']
 (E/(d.name+'-gc.json')).write_text(json.dumps(audit,indent=2))
 prompt=(d/'system-prompt.txt').read_text()
 events=[json.loads(sp.check_output(['/root/miniconda3/bin/zstd','-dc',str(f)])) for f in sorted(d.glob('q*.json.zst'))]
 assert len(events)==s['Q_http'] and all(ev['request']['messages'][0]['content']==prompt for ev in events)
 mismatch=re.compile(r'E5[\s-]*2695|(?:48|forty.eight)[\s-]*(?:physical[\s-]*)?(?:cores?|核)',re.I)
 return rows,dict(run=d.name,arm=d.name.split('-')[1],kernel=s['kernel'],T=s['T'],P=s['P'],HTTP=len(events),E=s['E'],B=s['B'],V=s['V'],stop=s['stop'],stop_attempts=len(s['stop_attempts']),elapsed_s=s['H_s'],explicit_correct=sum(r['explicit_correct'] is True for r in rows),explicit_assessable=sum(isinstance(r['explicit_correct'],bool) for r in rows),derived=dict(der),bind_attempted=sum(r['binding_attempted'] for r in rows),full_bound=sum(r['full_bound'] for r in rows),native_legal=sum(r['native_full_legal'] for r in rows),native_false_any=sum(r['native_false_any'] for r in rows),decision_invalid=counts['decision_invalid'],pre_bind_invalid_events=fails['decision_precheck'],post_bind_invalid_events=fails['decision_postbind'],rebind_required=counts['rebind_required'],terminal_outcomes=dict(counts),unique_nonbaseline_binaries=b['unique_nonbaseline_binaries'],identical_to_baseline=b['noop_identical_binary'],best=b['best_measured'],minimum_raw_median=b['minimum_raw_median'],best_nonbaseline=b['best_nonbaseline'],confirmation=b['confirmation'],temp_survivors=audit['temporary_cpp_o_so'],actual_cpu=audit['actual_cpus'],http_length=sum(ev['finish_reason']=='length' for ev in events),old_hardware_mentions=sum(bool(mismatch.search(ev['response']['choices'][0]['message']['content'] or '')) for ev in events))
def main():
 rr=[];stats=[]
 for d in sorted((P/'formal').glob('P061-*')):
  if (d/'summary.json').exists():
   r,s=inspect(d);rr.extend(r);stats.append(s)
 output('formal-proposals.csv',rr);(E/'formal-metrics.json').write_text(json.dumps(stats,indent=2))
 print([(s['run'],s['T'],s['E'],s['unique_nonbaseline_binaries']) for s in stats])
if __name__=='__main__': main()
