"""Offline frozen VG full-schedule binding with a legality-only native server."""
import csv
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parents[1]
FROZEN = HERE.parent / 'feasibility-v1.1'
SCRATCH = Path('/tmp/m3m4-vg-verify')
VG = FROZEN / 'P0.6-final/vg'
sys.dont_write_bytecode = True
sys.path[:0] = list(map(str, [HERE, VG, FROZEN/'P0.5/planner', FROZEN/'reference/src', FROZEN/'dependencies/TiraLib']))
from m3_search.diff_step import macro_diff, replay
from m3_search.controller import edit_witnesses, derive_skeleton


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def setup():
    import yaml
    SCRATCH.mkdir(exist_ok=True)
    os.chdir(SCRATCH)
    for key in ('HOME','TMPDIR','XDG_CACHE_HOME','XDG_CONFIG_HOME'):
        path = SCRATCH/key.lower()
        path.mkdir(exist_ok=True)
        os.environ[key] = str(path)
    config = yaml.safe_load((FROZEN/'configs/config.yaml').read_text())
    config['workspace'] = str(SCRATCH)
    (SCRATCH/'config.yaml').write_text(yaml.safe_dump(config))
    os.environ.update(TIRALIB_DIR=str(SCRATCH), LOOKUP_DIR_SUFFIX='verify',
                      OPENAI_API_KEY='offline', BASE_URL='http://127.0.0.1:1/v1')
    import coordinates
    # Select the same content-addressed source as frozen VG, with no build fallback.
    def cached_witness(program):
        source = (VG/'coordinate_witness.cpp.in').read_text().replace('@PROGRAM_BODY@', program.body)
        source = source.replace('@BUFFERS@', ','.join('&'+name for name in program.IO_buffer_names))
        directory = SCRATCH/'coordinate-witnesses'/hashlib.sha256(source.encode()).hexdigest()
        binary = directory/'coordinate_witness'
        if not os.access(binary, os.X_OK) or (directory/'source.cpp').read_text() != source:
            raise FileNotFoundError(f'cached native witness unavailable: {directory}')
        return binary
    coordinates.executable = cached_witness
    from tiralib.tiramisu.function_server import FunctionServer
    original = FunctionServer.run
    def restricted(server, operation='legality', *args, **kwargs):
        if operation not in ('legality', 'annotations'):
            raise RuntimeError(f'unsupported native operation {operation}')
        return original(server, operation, *args, **kwargs)
    FunctionServer.run = restricted


def load(kernel,size):
    import compilot_utils as cu
    from tiralib.config import BaseConfig
    from tiralib.tiramisu import TiramisuProgram
    work = SCRATCH/(kernel+'-'+size)
    work.mkdir(exist_ok=True)
    os.chdir(work)
    BaseConfig.base_config.workspace = str(work)
    with (FROZEN/'working_set_report.csv').open() as f:
        row, = [r for r in csv.DictReader(f) if (r['kernel'],r['size'])==(kernel,size)]
    src = FROZEN/row['generator']
    assert sha(src)==row['generator_sha256']
    from tiralib.tiramisu.function_server import FunctionServer
    from tiralib.tiramisu.tiramisu_tree import TiramisuTree
    p = TiramisuProgram()
    p.cpp_code = src.read_text()
    p.load_code_lines()
    # Attach an existing native server only after matching its generated source.
    for binary in sorted(work.glob(p.name + '_*_server')):
        p.temp_files_identifier = binary.name.removesuffix('_server')
        expected = FunctionServer._generate_server_code_from_program(p)
        if os.access(binary, os.X_OK) and binary.with_suffix('.cpp').read_text() == expected:
            break
    else:
        raise FileNotFoundError(f'no matching prebuilt diagnostic server in {work}')
    p.server = object.__new__(FunctionServer)
    p.server.tiramisu_program = p
    p.annotations = json.loads(p.server.get_annotations())
    p.tree = TiramisuTree.from_annotations(p.annotations)
    ids = cu.annots_to_c_prog(p.annotations,True)[2]
    shape = [int(x) for dims in re.findall(r'\[([^\]]+)\]',row['buffers']) for x in dims.split(',')]
    return p, ids, sha(src), shape


def bind_full(program,ids,source,shape,workload,text,*,controller_state=False):
    from binding import bind, BindingError
    from protocol import commands, Proposal, OPS
    actions = commands(text) if text else ()
    proposal = Proposal(None,actions,'full')
    try:
        sched,state,steps,calls,_ = bind(program,ids,proposal)
    except BindingError as e:
        return dict(ok=False,status=e.outcome,outcome=e.outcome,reason=str(e),
                    state=e.state,steps=e.steps,calls=e.calls,
                    proposal=text,source=source,workload=workload,
                    failed_action=len(e.steps),native_results=[c.get('legality') for c in e.calls],
                    completed_prefix=[s['action'] for s in e.steps if 'after' in s])
    rows=[]
    lineage=set()
    for action,step,optim in zip(actions,steps,sched.optims_list,strict=True):
        assert step['action']==action.render()
        assert all(x['verified'] for x in step.get('coordinate_proofs',{}).values())
        operands=[action.comp]+([action.args[0]] if action.op=='Fuse' else [])
        bindings=step['bindings']
        iterators=[b['comp']+'/'+b['role'] for b in bindings]
        lineage.update(iterators)
        params=list(optim.factors) if action.op=='Skew' else [int(v) for t,v in zip(OPS[action.op.lower()][1],action.args) if t=='N']
        targets=operands if action.op=='Fuse' else [action.comp]*len(bindings)
        operand_rows=[dict(target=t,computation=b['comp'],iterator=i,level=b['level'],scope=sorted(b['members']))
                      for t,b,i in zip(targets,bindings,iterators,strict=True)]
        rows.append(dict(op=action.op,computations=[c for t in operands for c in ids[t]],
                         iterators=iterators,params=params,structure=[],scope=json.dumps(sorted(set(step['affected_computations'])),separators=(',',':')),
                         index=step['step']-1,dsl=step['action'],affected_computations=step['affected_computations'],
                         operand_bindings=operand_rows,
                         native_action=step['native_action'],native_calls=step['native_call_indices']))
    lineage.update(name+'/'+node['role'] for block in state.values() for name,spec in block.items() for node in spec['levels'])
    schedule=[a.render() for a in actions]
    bound=dict(ok=True,status='accepted',active_schedule=schedule,native_results=[c.get('legality') for c in calls],
        canonical_native=str(sched),skeleton_witness=dict(workload=workload,source=source,shape=shape,
        computations=[c for group in ids.values() for c in group],targets=ids,lineage=sorted(lineage),actions=rows))
    if controller_state:
        bound.update(
            iterator_lineage={comp: [node['role'] for node in spec['levels']]
                              for group in state.values() for comp,spec in group.items()},
            computation_scope={name:list(group) for name,group in state.items()},
            parameter_instance={str(i):row['params'] for i,row in enumerate(rows) if row['params']},
            preconditions={})
    return bound


def cases():
    corpus=json.loads((HERE/'reports/bprime-macro-compatibility.json').read_text())['proposals']
    for run,num in [('2mm-MEDIUM-s23',2),('3mm-MEDIUM-s11',27),('3mm-MEDIUM-s11',20),('3mm-MEDIUM-s11',40)]:
        r,=[x for x in corpus if x['run']==run and x['logical_id'].endswith('/'+str(num))]
        kernel,size,_=run.split('-')
        receipt=r['raw'][-1]
        assert sha(FROZEN/'P1-Batch1/runs'/run/receipt['file'])==receipt['sha256']
        yield dict(label=run+'/'+r['logical_id'],origin='historical',receipt=receipt,kernel=kernel,size=size,
                   parent=r['parent_dsl'] or '',proposal=r['proposal_dsl'])
    rev='comp01.Reverse(L2)'
    inter='comp01.Interchange(L1,L2)'
    tile='comp01.Tile2D(L1,L2,8,8)'
    fuse='comp01.Fuse(comp00,L0)'
    skew='comp01.Skew(L1,L2)'
    for label,kernel,parent,proposal in [
        ('delete','gemm',inter+'+'+rev,inter),('replace','gemm',inter,tile),
        ('parameters','gemm',tile,tile.replace('8,8','4,8')),
        ('combined','2mm','', '+'.join([fuse,skew,inter])),
        ('combined-solved','gemm','', '+'.join([skew,inter,fuse])),
        ('combined-independent-branches','3mm','', '+'.join([fuse,'comp03.Skew(L1,L2)','comp05.Interchange(L1,L2)'])),
        ('ambiguous-repeated','gemm','+'.join([inter]*4),'+'.join([inter]*2)),
        ('skew','gemm','',skew),('interchange','gemm','',inter),('fuse','2mm','',fuse),
        ('repeated-delete','gemm',inter+'+'+inter,inter),
        ('native-illegal','gemm','','comp01.Parallelize(L1)'),
        *[(f'repeated-{n}','gemm','', '+'.join([inter]*n)) for n in [2,3,6,12]]]:
        yield dict(label=label,origin='constructed',kernel=kernel,size='MEDIUM',parent=parent,proposal=proposal)


def main():
    setup()
    import coordinates
    results=[]
    diagnostics = {}
    items=list(cases())
    for kernel,size in sorted({(c['kernel'],c['size']) for c in items}):
        program,ids,source,shape=load(kernel,size)
        workload=kernel+'-'+size
        server = Path.cwd() / (program.temp_files_identifier + '_server')
        witness = coordinates.executable(program)
        diagnostics[workload] = {}
        for kind, binary, cpp in [('Native Server', server, server.with_suffix('.cpp')),
                                  ('Coordinate Witness', witness, witness.parent/'source.cpp')]:
            diagnostics[workload][kind] = dict(executable=str(binary), executable_sha256=sha(binary),
                                               source=str(cpp), source_sha256=sha(cpp))
        cache={}
        for c in items:
            if (c['kernel'],c['size'])!=(kernel,size):
                continue
            source_dsl,target_dsl=c['parent'],c['proposal']
            for dsl in [source_dsl,target_dsl]:
                if dsl not in cache:
                    cache[dsl]=bind_full(program,ids,source,shape,workload,dsl)
            old,new=cache[source_dsl],cache[target_dsl]
            left=source_dsl.split('+') if source_dsl else []
            right=target_dsl.split('+') if target_dsl else []
            macro=macro_diff(left,right)
            assert replay(left,macro.edits)==right
            c.update(source_sha256=source,edits=[asdict(e) for e in macro.edits],edit_count=len(macro.edits),
                     replay_verified=True,parent_binding=old,proposal_binding=new)
            if old['ok'] and new['ok']:
                parent=SimpleNamespace(workload_key=workload,active_schedule=left,bound_actions=old['skeleton_witness']['actions'])
                derive_skeleton(parent,old,left)
                derive_skeleton(parent,new,right)
                witnesses=edit_witnesses(parent,new,macro.edits)
                for pair,edit in zip(witnesses,macro.edits,strict=True):
                    assert all((row['dsl'] if row else None)==dsl for row,dsl in zip((pair['before'],pair['after']),(edit.before,edit.after)))
                ambiguous = sum(side.get('binding')=='WITNESS_AMBIGUOUS' for pair in witnesses for side in pair.values() if side)
                c.update(edit_witnesses=witnesses,witness_verified=True,ambiguous_sides=ambiguous)
            else:
                c['witness_verified']=False
            print(c['label'],c['edit_count'],old['status'],new['status'],flush=True)
            results.append(c)
    data=dict(E=0,model_requests=0,source=str(VG/'binding.py'),vg_sha256=sha(VG/'binding.py'),diagnostics=diagnostics,cases=results)
    write_reports(data)


def write_reports(data):
    results = data['cases']
    for r in results:
        sides = [side for pair in r.get('edit_witnesses',[]) for side in pair.values() if side]
        r['ambiguous_sides'] = sum(side.get('binding') == 'WITNESS_AMBIGUOUS' for side in sides)
        r['unavailable_sides'] = sum(side.get('binding') == 'UNAVAILABLE' for side in sides)
        r['classification'] = ('REPAIR_FROM_INVALID_PARENT' if not r['parent_binding']['ok']
                               else 'VALID_PARENT')
    normal = [r for r in results if r['classification'] == 'VALID_PARENT']
    repairs = [r for r in results if r['classification'] == 'REPAIR_FROM_INVALID_PARENT']
    data['valid_parent_pairs'] = len(normal)
    data['valid_parent_pairs_verified'] = sum(r['witness_verified'] for r in normal)
    data['repair_from_invalid_parent_pairs'] = len(repairs)
    base = HERE/'reports/real-vg-macro-edge-verify'
    base.with_suffix('.json').write_text(json.dumps(data,indent=2)+'\n')
    lines = ['# Real frozen VG macro-edge verification','',
        f"{data['valid_parent_pairs_verified']}/{len(normal)} proposals from valid parents passed full native binding and M3 witness checks. "
        f"{len(repairs)} repair case(s) from invalid parents are listed separately. "
        f"Ordered edit replay passed for {sum(r['replay_verified'] for r in results)}/{len(results)} total pairs. E = 0 and model requests = 0.",'',
        'The native server accepted annotations and legality calls only. Each schedule was bound from its original generator through all prefixes, or until its first rejection. Reused complete schedules share their in-process result. A negative native call establishes illegality. A VG rebind rejection retains its prefix and failure reason in JSON. Ambiguous sides retain the DSL and omit iterator attribution.','',
        '| Case | Origin | Edits | Parent VG | Proposal VG | Native negative on proposal | Ambiguous sides |',
        '|---|---|---:|---|---|---|---:|']
    for r in normal:
        result = r['proposal_binding']
        lines.append(f"| {r['label']} | {r['origin']} | {r['edit_count']} | {r['parent_binding']['status']} | {result['status']} | {False in result['native_results']} | {r['ambiguous_sides']} |")
    lines += ['', '## REPAIR_FROM_INVALID_PARENT', '']
    for r in repairs:
        lines.append(f"- {r['label']}: parent {r['parent_binding']['status']}, "
                     f"proposal {r['proposal_binding']['status']}, {r['edit_count']} edit(s).")
    lines += ['', '## Rejected full schedules', '']
    for r in results:
        for label in ('parent_binding','proposal_binding'):
            b = r[label]
            if not b['ok']:
                lines.append(f"- {r['label']} ({label}): {b['reason']}")
    lines += ['', '## Prebuilt diagnostic provenance', '',
              '| Workload | Diagnostic | Executable SHA-256 | C++ source SHA-256 |',
              '|---|---|---|---|']
    for workload, entries in data['diagnostics'].items():
        for kind, entry in entries.items():
            lines.append(f"| {workload} | {kind} | `{entry['executable_sha256']}` | `{entry['source_sha256']}` |")
    lines += ['', '## Reproduction', '', '```bash',
        'cd /root/ComPilot-research/m3m4-sandbox',
        'source ../feasibility-v1.1/observed/p0env.sh',
        'TMPDIR=/tmp/m3m4-vg-verify "$P0_PY" -B scripts/verify_real_vg_macro_edge.py', '```','',
        'The frozen environment supplies the native compiler dependencies and interpreter. Prebuilt diagnostic binaries and their matching sources were read from /tmp/m3m4-vg-verify. No compiler fallback is enabled. JSON includes generator digests, historical receipt digests, full DSL, positional native rows, solved parameters, per-call legality and aligned edit evidence.']
    base.with_suffix('.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    main()

