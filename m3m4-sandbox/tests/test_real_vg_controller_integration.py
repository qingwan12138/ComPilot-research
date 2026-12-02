"""Live frozen VG binds through Controller.step. Build and timing are inert fixtures."""
from pathlib import Path
import subprocess
import sys
import os
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(os.environ.get("COMPILOT_NATIVE_TESTS") != "1",
                    reason="requires explicitly enabled provisioned Linux native compiler (COMPILOT_NATIVE_TESTS=1)")
def test_live_vg_controller():
    # Native dependencies belong to the frozen interpreter. Keep its cwd, imports,
    # scratch files and environment isolated from the ordinary pytest process.
    subprocess.run(
        ['bash', '-c', 'source ../feasibility-v1.1/observed/p0env.sh && exec "$P0_PY" -B "$1"',
         'vg-integration', str(Path(__file__).resolve())], cwd=ROOT, check=True)


def check_native_controller():
    sys.path.insert(0, str(ROOT))
    from scripts import verify_real_vg_macro_edge as vg
    from m3_search.controller import Config, Controller, derive_skeleton
    from copy import deepcopy
    from dataclasses import replace
    from m3_search.distiller import distill
    from m3_search.diff_step import replay
    from m3_search.state import SearchNode, canonical
    from m3_search.keys import ArtifactCacheKey, KernelCodeKey, MeasurementCacheKey

    vg.setup()
    import binding
    assert Path(binding.__file__).resolve() == (vg.VG/'binding.py').resolve()
    program = vg.load('3mm', 'MEDIUM')
    workload = '3mm-MEDIUM'

    def bind_live(parent, schedule):
        result = vg.bind_full(*program, workload, '+'.join(schedule), controller_state=True)
        result['native_checks'] = len(result['native_results'])
        return result

    class NativeHooks:
        stop = False

        def request(self, context):
            self.context = context
            return {'content': context}, 'fixture-request'

        def propose(self, request):
            return {'stop': self.stop, 'full': self.schedule}, 'fixture-response'

        def parse(self, raw):
            return {'decision':'STOP'} if raw['stop'] else {'schedule':raw['full']}

        def validate(self, built):
            return {'validation_status':'VALID','validation_ref':'fixture-validation'}

        def measure(self, built):
            return {'measurement_status':'CONFIRMED', 'noise_flagged':False,
                    'measurement_ref':'fixture-measurement','paired_blocks':[[1,1]]*3}

        def static(self, built):
            return {}

        key = MeasurementCacheKey(
            ArtifactCacheKey('a'*64), KernelCodeKey('fixture','b'*64,'c'*64,'d'*64,'EM_X86_64','sysv'),
            workload,program[2],tuple(program[3]),'fixture-type','fixture-cc','fixture-llvm','fixture-halide',
            'fixture-tiramisu',(), 'fixture-cpu','fixture-exec',1,(0,), 'paired','fixture-base','independent')

        bind = staticmethod(bind_live)

        def legal(self, bound):
            results = bound['native_results']
            return {'ok': bool(results) and all(results), 'native_checks': 0}

        def build(self, bound):
            return {'ok': True, 'ref': 'fixture-build', 'measurement_key': self.key}

        def m4_event(self, parent, built, intrinsic):
            return {}

    samples = {c['label'].rsplit('/',1)[-1]: c for c in vg.cases()
               if c['origin']=='historical' and c['kernel']=='3mm'}
    for number in ('27','20'):
        case = samples[number]
        parent_schedule = case['parent'].split('+')
        parent_bound = bind_live(None, parent_schedule)
        assert parent_bound['ok']
        parent = SearchNode('historical-parent', None, 0, workload, parent_schedule, parent_schedule,
                            parent_bound['iterator_lineage'], parent_bound['computation_scope'],
                            parent_bound['parameter_instance'], '',
                            bound_actions=parent_bound['skeleton_witness']['actions'])
        derive_skeleton(parent, parent_bound, parent_schedule)
        parent.skeleton_key = parent_bound['skeleton_key']
        parent.canonical_skeleton = parent_bound['canonical_skeleton']
        initial_parent = deepcopy(parent)
        ctl = Controller(parent, Config(context_cap=16384), clock=lambda: 0, baseline_key=NativeHooks.key)
        hooks = NativeHooks()
        hooks.schedule = case['proposal'].split('+')
        attempt = ctl.step(hooks)
        assert attempt.proposal == hooks.schedule
        actual = attempt.stages['BIND']
        if number=='27':
            assert attempt.status == 'CONFIRMED', attempt.stages
            child = ctl.tree.nodes[attempt.child_id]
            edge, = ctl.tree.edges
            assert (edge.parent_id, edge.child_id) == (parent.node_id, child.node_id)
            assert edge.edge_kind=='MACRO_STEP' and edge.edit_count == 3
            assert replay(parent_schedule, edge.edit_ops) == child.active_schedule == hooks.schedule
            assert child.bound_actions == actual['skeleton_witness']['actions']
            assert child.skeleton_key == actual['skeleton_key']
            assert len(ctl.tree.nodes) == 2 and child.depth == 1
            stats = ctl.tree.skeleton_stats[parent.skeleton_key]
            assert stats.expansions == stats.valid_evals == 1
            assert child.reward == 0.0 and ctl.tree.nodes[parent.node_id].Q_stats
            # This is a fixture-hook invocation count. Native VG permits legality only.
            assert attempt.ledger_delta['E'] == 1
            assert attempt.stages['RESULT']['measurement_ref'] == 'fixture-measurement'
            for pair, edit in zip(edge.edit_witnesses, edge.edit_ops, strict=True):
                for side in ('before','after'):
                    if edit[side]:
                        assert pair[side]['dsl'] == edit[side]
                        assert pair[side]['computations'] and pair[side]['iterators']
        else:
            assert attempt.status == 'BIND_FAILED' and actual['status']=='rebind_required'
            assert actual['failed_action']==6 and len(actual['completed_prefix'])==5
            assert 'comp01.Reverse(L3)' in actual['reason']
            assert 'native schedule L5' in actual['reason']
            assert attempt.child_id is None and len(ctl.tree.nodes)==1 and not ctl.tree.edges
            assert all(attempt.ledger_delta[k]==0 for k in ('B','V','E'))
            assert all(s.valid_evals == 0 for s in ctl.tree.skeleton_stats.values())
            scope_event = attempt.stages['M4_FRONTEND']['event']
            assert scope_event['step'] == 6 and scope_event['comp_id'] == 'comp01'
            assert (scope_event['computation'], scope_event['requested']) == ('AB', 'L3')
            hooks.stop = True
            following = ctl.step(hooks)
            assert following.status == 'STOP' and following.parent_id == parent.node_id
            assert canonical(actual['reason']) in hooks.context and 'BIND_FAILED' in hooks.context
            assert len(hooks.context.encode()) <= ctl.config.context_cap
            assert attempt.blacklist is None
            other_scope = replace(parent, preconditions={'different_scope':True})
            assert canonical(actual['reason']) not in distill(ctl.tree, other_scope, 16384)

            # Mutate independent copies of the actual opt/20 receipt. Keep both copies
            # of the native result in agreement to exercise the outcome check itself.
            for damage in ("native_false", "wrong_state", "native_none", "legacy_none",
                           "missing_legality", "legacy_missing", "unknown_comp", "unsupported",
                           "empty_calls", "legacy_empty_calls", "setup", "legacy_setup"):
                corrupt = deepcopy(actual)
                expected = "RECEIPT_REJECTED"
                if damage == "wrong_state":
                    corrupt["state"] = {}
                elif damage in ("empty_calls", "legacy_empty_calls", "setup", "legacy_setup"):
                    corrupt["calls"] = []
                    corrupt["native_results"] = []
                    if damage in ("setup", "legacy_setup"):
                        corrupt.update(steps=[], completed_prefix=[], failed_action=0,
                                       reason="VG initialization failed before action 1")
                        expected = "UNKNOWN_BINDING_FAILURE"
                elif damage in ("unknown_comp", "unsupported"):
                    error = ("ValueError: unknown computation ID comp99" if damage == "unknown_comp"
                             else "ValueError: unsupported transform parameter")
                    corrupt["reason"] = corrupt["steps"][-1]["error"] = error
                    expected = "UNKNOWN_BINDING_FAILURE"
                else:
                    value = False if damage == "native_false" else None
                    corrupt["calls"][-1]["legality"] = corrupt["native_results"][-1] = value
                    if damage in ("missing_legality", "legacy_missing"):
                        del corrupt["calls"][-1]["legality"]
                reason = corrupt["reason"]
                if damage.startswith("legacy_"):
                    corrupt = {"ok": False, "planner_receipt": {
                        "record": {"outcome": "rebind_required", "proposal": corrupt["proposal"]},
                        "bindings": corrupt["steps"], "prefix_calls": corrupt["calls"], "feedback": reason}}
                rejected = Controller(deepcopy(initial_parent), Config(context_cap=16384), clock=lambda: 0, baseline_key=NativeHooks.key)
                bad_hooks = NativeHooks()
                bad_hooks.schedule = case["proposal"].split("+")
                bad_hooks.bind = lambda *_: corrupt
                attempt = rejected.step(bad_hooks)
                assert attempt.status == expected
                raw = attempt.stages["BIND"]
                assert (raw["reason"] if "reason" in raw else raw["planner_receipt"]["feedback"]) == reason
                assert "M4_FRONTEND" not in attempt.stages and attempt.blacklist is None
                assert attempt.child_id is None and len(rejected.tree.nodes) == 1 and not rejected.tree.edges
                assert not rejected.prefix_memory.to_rows()
                assert all(attempt.ledger_delta[k] == 0 for k in "BVE")


    case, = [c for c in vg.cases() if c['label'] == 'native-illegal']
    program = vg.load(case['kernel'], case['size'])
    workload = case['kernel'] + '-' + case['size']
    root_bound = bind_live(None, [])
    assert root_bound['ok']
    parent = SearchNode('gemm-root', None, 0, workload, [], [],
                        root_bound['iterator_lineage'], root_bound['computation_scope'],
                        root_bound['parameter_instance'], '')
    derive_skeleton(parent, root_bound, [])
    parent.skeleton_key = root_bound['skeleton_key']
    parent.canonical_skeleton = root_bound['canonical_skeleton']
    cfg = Config(context_cap=16384, source=program[2],
                 compiler=vg.sha(vg.FROZEN/'compiler_flags_report.md'),
                 target=vg.sha(vg.FROZEN/'target_profile.yaml'))
    ctl = Controller(parent, cfg, clock=lambda: 0)
    hooks = NativeHooks()
    hooks.schedule = case['proposal'].split('+')
    connections = []

    def forbid_model_network(event, args):
        if event == 'socket.connect':
            connections.append(event)
            raise AssertionError('offline fixture attempted a network connection')

    sys.addaudithook(forbid_model_network)
    for repeat in (False, True):
        attempt = ctl.step(hooks)
        assert attempt.status == 'NATIVE_ILLEGAL', attempt.stages
        assert attempt.parent_id == parent.node_id and attempt.proposal == hooks.schedule
        bound = attempt.stages['BIND']
        assert bound['outcome'] == 'illegal' and bound['source'] == cfg.source
        assert bound['steps'][-1]['error'] and 'planner_receipt' not in bound
        negative, = [c for c in bound['calls'] if c.get('legality') is False]
        prefix = negative['schedule']
        event = attempt.stages['M4_FRONTEND']['event']
        assert event['canonical_prefix'] == attempt.blacklist['prefix'] == prefix
        if not repeat:
            first = attempt.attempt_id
        else:
            assert prefix in hooks.context and first in hooks.context
        assert event['first_occurrence'] == attempt.blacklist['first_occurrence'] == first
        assert event['repeat'] is attempt.blacklist['repeat'] is repeat
        memory, = ctl.prefix_memory.to_rows()
        assert memory['first'] == first and memory['prefix'] == prefix
        assert attempt.child_id is None and list(ctl.tree.nodes) == [parent.node_id]
        assert not ctl.tree.edges and all(attempt.ledger_delta[k] == 0 for k in 'BVE')

    hooks.stop = True
    assert ctl.step(hooks).status == 'STOP'
    assert prefix in hooks.context and first in hooks.context
    assert 'REPEAT_ILLEGAL_PREFIX' in hooks.context
    assert all(ctl.ledger[k] == 0 for k in 'BVE') and not connections


if __name__=='__main__':
    check_native_controller()
