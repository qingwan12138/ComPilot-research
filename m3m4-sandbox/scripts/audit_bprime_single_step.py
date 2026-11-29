"""Offline census of frozen P1 Bprime model generations; never sends requests."""
import argparse
from collections import Counter, defaultdict
import ctypes
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from dataclasses import asdict
from m3_search.diff_step import action_parts, diff_step, macro_diff, replay

SINGLES = ('ADD', 'DELETE', 'REPLACE', 'PARAMETERS')
COMPARABLE = (*SINGLES, 'NON_SINGLE_STEP_PROPOSAL', 'NO_CHANGE')
CLASSES = (*COMPARABLE, 'STOP', 'PARSE_FAILURE', 'UNKNOWN_PARENT', 'TRUNCATED', 'UNUSABLE_RESPONSE')
LABEL = '\nLast completely bound active skeleton (full DSL and id): '
END = '\nRecent results (proposal, outcome, verified time if available): '


def read(path):
    return json.loads(path.read_bytes())


def digest(content):
    return hashlib.sha256(content).hexdigest()


def receipt(path):
    raw = path.read_bytes()
    lib = ctypes.CDLL('libzstd.so.1')
    lib.ZSTD_getFrameContentSize.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    lib.ZSTD_getFrameContentSize.restype = ctypes.c_ulonglong
    size = lib.ZSTD_getFrameContentSize(raw, len(raw))
    if size > 2**27:
        raise ValueError(f'bad frame size in {path}')
    buf = ctypes.create_string_buffer(size)
    lib.ZSTD_decompress.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t]
    lib.ZSTD_decompress.restype = ctypes.c_size_t
    if lib.ZSTD_decompress(buf, size, raw, len(raw)) != size:
        raise ValueError(f'bad frame in {path}')
    return json.loads(buf.raw), digest(raw)


def verified_parent(prompt, active, skeleton):
    if prompt.count(LABEL) != 1 or prompt.count(END) != 1:
        return False
    field, sep, _ = prompt.partition(LABEL)[2].partition(END)
    return bool(sep) and field == f'{active} {skeleton}'


def count(rows):
    classes = Counter(row['class'] for row in rows)
    single = sum(classes[c] for c in SINGLES)
    comparable = sum(classes[c] for c in COMPARABLE)
    return dict(all=len(rows), comparable=comparable, single=single,
                single_over_all=single/len(rows) if rows else None,
                single_over_comparable=single/comparable if comparable else None,
                classes={c: classes[c] for c in CLASSES})


def audit_run(run, sealed, parser, commands, ProposalError):
    transactions = {int(p.parent.name[1:]): read(p) for p in run.glob('p*/planner.json')}
    events = defaultdict(list)
    raw_intents = []
    prompt = (run/'system-prompt.txt').read_text() if (run/'system-prompt.txt').exists() else None
    paths = sorted(run.glob('q*.intent.json'))
    receipts = set(run.glob('q*.json.zst'))
    for path in paths:
        intent = read(path)
        rawpath = path.with_name(path.name.replace('.intent.json', '.json.zst'))
        if rawpath not in receipts:
            raw_intents.append(dict(file=path.name, **intent))
            continue
        receipts.remove(rawpath)
        e, sha = receipt(rawpath)
        payload = e['request']
        expected = digest(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode())
        assert expected == intent['payload_sha256'] and e['q'] == intent['q']
        assert e['logical_id'] == intent['logical_id'] and payload['seed'] == intent['seed']
        assert payload['messages'][0] == {'role':'system', 'content':prompt}
        kind = e['kind']
        kernel, token, seq = e['logical_id'].split('/')
        assert kind == token and run.name.startswith(kernel+'-')
        assert kind in ('init','opt') and (int(seq) == 0) == (kind == 'init')
        ref = dict(file=rawpath.name, sha256=sha, q=e['q'], request_id=e['request_id'],
                   model=payload['model'], response_model=e['response'].get('model'),
                   finish=e['finish_reason'], attempt=e['attempt'], intent=path.name)
        events[int(seq)].append((e,ref))
    assert not receipts
    active = skeleton = None
    source = 'driver.py initial current=None'
    rows, init = [], []
    for seq, entries in sorted(events.items()):
        e, last_ref = entries[-1]
        refs = [ref for _,ref in entries]
        assert [r['attempt'] for r in refs] == list(range(1,len(refs)+1)) and len(refs)<=2
        assert all(r['finish']=='length' for r in refs[:-1])
        assert all(item['request']['messages'] == e['request']['messages'] for item,_ in entries)
        if seq == 0:
            init = refs
            continue
        txn = transactions.get(seq)
        if txn:
            assert txn['p']==seq and refs[0]['q']==txn['q_prior']+1 and refs[-1]['q']==txn['q_after']
        known = verified_parent(e['request']['messages'][-1]['content'],active,skeleton)
        row = dict(run=run.name,logical_id=e['logical_id'], cohort='sealed' if sealed else 'interrupted',
                   raw=refs,transaction=f'p{seq:03d}/planner.json' if txn else None,
                   parent_source=source,parent_dsl=active, parent_matches_prompt=known)
        choice = (e['response'].get('choices') or [{}])[0]
        if e['http_status']!=200 or choice.get('finish_reason')!=e['finish_reason']:
            row['class']='UNUSABLE_RESPONSE'
        elif e['finish_reason']=='length':
            row['class']='TRUNCATED'
        elif e['finish_reason']!='stop':
            row['class']='UNUSABLE_RESPONSE'
        else:
            try:
                proposal,declared,_ = parser.parse_arm(choice['message']['content'],'Bprime')
                parser.precheck('Bprime',declared,proposal,active is not None)
                row['proposal_dsl']=proposal.dsl
                if proposal.decision=='STOP':
                    row['class']='STOP'
                elif not known:
                    row['class']='UNKNOWN_PARENT'
                else:
                    parent = [a.render() for a in commands(active)] if active else []
                    actions = [a.render() for a in proposal.actions]
                    row['class'] = diff_step(parent, actions).kind
                    macro = macro_diff(parent, actions)
                    script = [asdict(edit) for edit in macro.edits]
                    reconstructed = replay(parent, script)
                    assert list(map(action_parts, reconstructed)) == list(map(action_parts, actions))
                    row['macro'] = dict(kind=macro.kind, reason=macro.reason, edit_count=len(script),
                                        edit_ops=script, replay_verified=True)
            except (ProposalError,parser.DecisionError) as exc:
                row.update({'class':'PARSE_FAILURE','reason':str(exc)})
        if 'macro' not in row:
            row['macro'] = dict(kind='NOT_COMPARABLE', reason=row['class'], replay_verified=False)
        rows.append(row)
        if txn and txn.get('active_dsl'):
            active,skeleton=txn['active_dsl'],txn['skeleton_id']
            source=row['transaction']
        elif not txn:
            assert seq==max(events)
    assert set(transactions)<=set(events)
    return dict(run=run.name, cohort='sealed' if sealed else 'interrupted', initialization=init,
                intent_only=raw_intents, raw_opt=sum(len(row['raw']) for row in rows),
                pending_receipted=sum(row['transaction'] is None for row in rows), **count(rows)), rows


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--frozen',type=Path,default=HERE.parent/'feasibility-v1.1')
    cli.add_argument('--output',type=Path,default=HERE/'reports')
    args=cli.parse_args()
    sys.path[:0]=[str(args.frozen/'P0.6.1'),str(args.frozen/'P0.5/planner')]
    import semantics
    from protocol import commands, ProposalError
    stage=args.frozen/'P1-Batch1'
    seals={p.stem for p in (stage/'evidence/completed').glob('*.json')}
    runs=sorted(p for p in (stage/'runs').iterdir() if p.is_dir())
    assert len(seals)==6 and len(runs)==14 and seals<={p.name for p in runs}
    details, rows=[],[]
    for p in runs:
        detail, result=audit_run(p,p.name in seals,semantics,commands,ProposalError)
        details.append(detail)
        rows.extend(result)
    totals={group:count([r for r in rows if group=='all' or r['cohort']==group])
            for group in ('all','sealed','interrupted')}
    totals['committed']=count([r for r in rows if r['transaction']])
    totals['pending']=count([r for r in rows if not r['transaction']])
    data=dict(source=str(stage), totals=totals, runs=details, proposals=rows)
    data['http_counts']=dict(initialization=sum(len(r['initialization']) for r in details),
                             optimization=sum(r['raw_opt'] for r in details),
                             optimization_retries=sum(len(r['raw'])-1 for r in rows),
                             unresolved_intent_files=sum(len(r['intent_only']) for r in details))
    output=args.output.resolve()
    if output != HERE/'reports':
        raise ValueError('reports must stay inside sandbox reports/')
    output.mkdir(exist_ok=True)

    lines=['# Frozen Bprime single-step compatibility','',
           'Each optimization logical ID with a raw HTTP receipt counts once, including uncommitted responses. Initialization, length retries and unresolved intent-only calls have separate counts. Comparable means two recoverable parsed DSL states. Rates measure syntax, independent of binding and verification.','',
           '| Cohort | Logical | Comparable | Single | Single / logical | Single / comparable | Multi | No change | STOP | Parse failure | Unknown parent | Truncated | Unusable |',
           '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for name,t in totals.items():
        c=t['classes']
        fmt=lambda x: '-' if x is None else f'{x:.1%}'
        lines.append('| '+' | '.join(map(str,[name,t['all'],t['comparable'],t['single'],fmt(t['single_over_all']),fmt(t['single_over_comparable']),*[c[k] for k in ('NON_SINGLE_STEP_PROPOSAL','NO_CHANGE','STOP','PARSE_FAILURE','UNKNOWN_PARENT','TRUNCATED','UNUSABLE_RESPONSE')]]))+' |')
    lines+=['','| Run | Cohort | Init HTTP | Opt HTTP | Logical opt | Pending logical | Intent only | Single | Comparable |',
            '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for r in details:
        lines.append('| '+' | '.join(map(str,[r['run'],r['cohort'],len(r['initialization']),r['raw_opt'],r['all'],r['pending_receipted'],len(r['intent_only']),r['single'],r['comparable']]))+' |')
    lines+=['','Single edit counts across all receipted logical optimization proposals: '+', '.join(f"{k} {totals['all']['classes'][k]}" for k in SINGLES)+'.','',
            'Each JSON proposal references its compressed request/response, SHA-256, request ID and prior active-state transaction. A root compares against an empty schedule only when the frozen user prompt explicitly names None None. The audit reads the current bound schedule from prior planner transactions and checks its complete DSL and skeleton ID against the recorded user message. Multi-edit proposals remain indivisible. No model call, compiler or timing run is part of this audit.']
    c=totals['all']
    lines += ['', '## Interface decision', '',
              f"{c['classes']['NON_SINGLE_STEP_PROPOSAL']}/{c['comparable']} comparable proposals have multiple edits. Under design v0.9 section 5.3, pause formal M3 sampling and reevaluate the frozen interface. This assessment describes historical Bprime prompts; it does not measure a prospective M3 policy.",
              '', 'HTTP accounting: '+json.dumps(data['http_counts'])+'. A pending length-limited receipt whose retry has only an intent is classified by its observed truncation. It is not a completed two-attempt failure.']
    historical_lines = lines
    macro_rows = [r['macro'] for r in rows]
    comparable = [r for r in macro_rows if r['replay_verified']]
    histogram = Counter(r['edit_count'] for r in comparable)
    outcomes = Counter(r['kind'] for r in macro_rows)
    excluded = Counter(r['reason'] for r in macro_rows if not r['replay_verified'])
    summary = dict(all=len(rows), comparable=len(comparable), outcomes=dict(outcomes),
                   exclusions=dict(excluded), edit_counts=dict(sorted(histogram.items())),
                   reconstructed=len(comparable), compatible_over_comparable=len(comparable)/c['comparable'],
                   compatible_over_all=len(comparable)/len(rows))
    changed = sum(r['edit_count'] > 0 for r in comparable)
    accepted = outcomes['SINGLE_STEP'] + outcomes['MACRO_STEP']
    summary.update(changing=changed, accepted=accepted, accepted_over_comparable=accepted/len(comparable),
                   accepted_over_all=accepted/len(rows), accepted_over_changing=accepted/changed)
    data['macro_summary'] = summary
    (output/'bprime-single-step.json').write_text(json.dumps(data,indent=2)+'\n')
    (output/'bprime-macro-compatibility.json').write_text(json.dumps(
        dict(summary=summary, proposals=rows), indent=2)+'\n')
    lines = ['# Frozen Bprime macro compatibility', '',
             f"Replay verified {len(comparable)}/{c['comparable']} comparable proposals "
             f"({summary['compatible_over_comparable']:.1%}) and {len(comparable)}/{len(rows)} "
             f"receipted optimization rounds ({summary['compatible_over_all']:.1%}).",
             f"Accepted by the syntax gate: {accepted}/{len(comparable)} comparable "
             f"({accepted/len(comparable):.1%}), {accepted}/{len(rows)} all "
             f"({accepted/len(rows):.1%}), {accepted}/{changed} changing ({accepted/changed:.1%}).",
             f"Single steps: {outcomes['SINGLE_STEP']}. Macro steps: {outcomes['MACRO_STEP']}. "
             f"Rejected unchanged proposals: {outcomes['NO_OP']}. " 
             "Only changed proposals are candidates for an edge after downstream gates.", '',
             'Excluded outcomes: '+json.dumps(dict(sorted(excluded.items())))+'.', '',
             '| Ordered edits | Proposals |', '|---:|---:|',
             *[f'| {k} | {v} |' for k,v in sorted(histogram.items())], '',
             'The accompanying JSON includes each logical ID, source receipt digest, original '
             'parent/proposal DSL, ordered edits and replay verification. This is syntactic compatibility.']
    (output/'bprime-macro-compatibility.md').write_text('\n'.join(lines)+'\n')
    (output/'bprime-single-step.md').write_text('\n'.join(historical_lines + ['', *lines])+'\n')
    print(json.dumps(summary))

if __name__=='__main__':
    main()
