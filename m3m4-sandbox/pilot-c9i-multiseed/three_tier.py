"""Confirm the selected exact ELF in randomized, interleaved three-arm blocks."""
import argparse
import itertools
import json
import os
from pathlib import Path
import random
from statistics import median
import time
import nativepilot as n

def read(path):
    return json.loads(path.read_text())

def confirm(run, selected_sha=None):
    run=Path(run).resolve()
    run.relative_to(n.HERE)
    if os.sched_getaffinity(0)!={1,3,5,7}:
        raise RuntimeError('launch with taskset -c 1,3,5,7')
    setup=read(run/'backend-setup.json')
    base=read(run/'unscheduled/candidate.json')
    paired=read(run/'confirmation/result.json')
    selected=read(run/paired['selected_folder']/'candidate.json')
    if selected['object']!=paired['selected_sha'] or base['object']!=paired['base_sha']:
        raise ValueError('paired confirmation does not match candidate receipts')
    if selected_sha and selected_sha!=selected['object']:
        raise ValueError('requested winner differs from paired confirmation')
    folder=run/'three-tier'
    folder.mkdir(exist_ok=True)
    labels=['unscheduled_1t','unscheduled_4t','optimized_4t']
    items={}
    for label,rec,threads in zip(labels,(base,base,selected),(1,4,4)):
        path=run/'native-artifacts'/rec['object']
        if n.backend.sha(path)!=rec['object']:
            raise ValueError('artifact hash mismatch')
        items[label]=(path,rec['object'],rec['parallel'],threads)
    def log(event,**kwargs):
        with (folder/'events.jsonl').open('a') as out:
            print(json.dumps(dict(event=event,**kwargs)),file=out)
    seed=setup['seed']
    rng=random.Random(f'{seed}/three-tier')
    timer=n.PinnedMeasurement(setup['kernel'],setup['size'],folder,[4,2,6,0],4,seed,log)
    tier,targets=n.measure.policy(base['latency_ms'])
    with n.timing_lock():
        result_file=folder/'result.json'
        if result_file.exists():
            result=read(result_file)
            if result['selected_sha']!=selected['object'] or result['base_sha']!=base['object']:
                raise RuntimeError('completed three-tier selection changed')
            return result
        progress=folder/'times.jsonl'
        if progress.exists():
            progress.rename(folder/f'times-interrupted-{time.time_ns()}.jsonl')
        verdicts={}
        for label,(path,_,parallel,configured) in items.items():
            verdicts[label]=timer.verify(path,parallel,47000+seed,configured)
            n.measure.write(folder/'verification.json',verdicts)
            if verdicts[label]['status']!='VALID':
                raise RuntimeError('three-tier verification failed for '+label)
        values={label:[] for label in labels}
        permutations=list(itertools.permutations(labels))
        with progress.open('x',buffering=1) as stream:
            def block(order,phase,index):
                for pos,label in enumerate(order,1):
                    row=timer.read(label,items[label],phase,index,pos)
                    print(json.dumps(row),file=stream)
                    if phase=='measured':
                        values[label].append(row['ms'])
            block(rng.choice(permutations),'warmup',0)
            count=0
            pending=[]
            for target in targets:
                for index in range(count+1,target+1):
                    if not pending:
                        pending=permutations.copy()
                        rng.shuffle(pending)
                    block(pending.pop(),'measured',index)
                count=target
                ratios=[a/b for a,b in zip(values[labels[1]],values[labels[2]])]
                center=median(ratios)
                mad=1.4826*median(abs(x-center) for x in ratios)
                if selected['object']==base['object']:
                    reason='same_binary_after_minimum_blocks'
                    break
                if abs(center-1)>max(.01,2*mad):
                    reason='outside_prespecified_noise_band'
                    break
                reason='tier_cap_within_noise_band'
        def ratio(a,b):
            return median(x/y for x,y in zip(values[a],values[b]))
        one,four,opt=labels
        result=dict(kernel=setup['kernel'],size=setup['size'],seed=seed,
                    selected_sha=selected['object'],base_sha=base['object'],
                    selected_schedule=selected['canonical'],tier=tier,tier_reference_ms=base['latency_ms'],
                    blocks=count,warmups_per_arm=1,terminal_reason=reason,scaled_MAD=mad,
                    median_ms={label:median(v) for label,v in values.items()},
                    paired_speedup=dict(optimized_vs_1t=ratio(one,opt),optimized_vs_4t=ratio(four,opt),
                                        unscheduled_4t_vs_1t=ratio(one,four)),
                    verification_file=str(folder/'verification.json'),raw_file=str(progress))
        n.measure.write(result_file,result)
        return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('--selected')
    args=parser.parse_args()
    print(json.dumps(confirm(args.run,args.selected),indent=2))
