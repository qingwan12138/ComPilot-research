"""Offline tests of the Linux adapter's frozen compiler and physical callback boundary."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from m3_search.keys import ArtifactCacheKey, KernelCodeKey, MeasurementCacheKey
from phase2_stage1a.cache import Build, RunCache, Scope
from phase2_g.native_runner import BoundSchedules, CertifiedSchedule, NativeRuntime, _pilot_classes, sha, timing_lock, REPO


class NativeAdapterTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root/"persistent-candidate"
        self.path.write_bytes(b"test-only-bytes")
        artifact = ArtifactCacheKey(sha(self.path))
        kernel = KernelCodeKey("test","1"*64,"2"*64,"3"*64,"x86","abi")
        key = MeasurementCacheKey(artifact, kernel, "kernel-MEDIUM", "source", (2,), "io",
            "compiler","llvm","halide","tir",("flags",),"target","exec",4,(4,2,6,0),"timer","base","verify")
        self.scope = Scope("run",23,"kernel","machine",key.execution_contract_fingerprint)
        self.build = Build(self.path,key,dict(parallel=True))
        self.calls = [dict(operation="legality",legality=True,schedule="",legality_dsl="empty"),
                      dict(operation="legality",legality=True,schedule="P(0)",legality_dsl="P(0,L)")]
        self.state = SimpleNamespace(receipt=dict(canonical="P(0)",calls=self.calls,steps=[]),program=self.scope.contract,
                                     prefix=("comp00.Parallelize(L0)",),to_dict=lambda:dict(fixture=True))

    def test_compiler_input_matches_final_frozen_witness(self):
        schedule = CertifiedSchedule.from_state(self.state)
        self.assertEqual(str(schedule), "P(0)")
        self.assertEqual(schedule.get_legality_str(), "P(0,L)")
        self.calls[-1]["schedule"] = ""
        with self.assertRaises(ValueError):
            CertifiedSchedule.from_state(self.state)

    def test_lock_requires_existing_inode(self):
        with self.assertRaises(FileNotFoundError), timing_lock(self.root/"missing"):
            pass

    @unittest.skipUnless(os.name == "posix", "Linux flock")
    def test_lock_covers_critical_section(self):
        import fcntl
        lock = self.root/"timing.lock"
        lock.touch()
        with timing_lock(lock), lock.open("rb") as other:
            with self.assertRaises(BlockingIOError):
                fcntl.flock(other,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with timing_lock(lock):
            pass

    def test_loads_only_model_free_pilot_classes(self):
        native,pinned = _pilot_classes(REPO/"pilot-c9i-multiseed",SimpleNamespace(Backend=object),
                                      SimpleNamespace(Measurement=object))
        self.assertEqual(native.__name__,"PilotBackend")
        self.assertEqual(pinned.__name__,"PinnedMeasurement")

    def test_real_cache_orchestrates_native_callbacks_and_restores_elf(self):
        runtime = NativeRuntime.__new__(NativeRuntime)
        runtime.scope, runtime.lock, runtime.backend_rejected = self.scope,self.root/"lock",RuntimeError
        runtime.schedules = BoundSchedules(SimpleNamespace(BindingError=ValueError))
        runtime.write = lambda path, obj: path.write_text(json.dumps(obj))
        runtime.b = Mock(run=self.root,seed=23)
        runtime.b.clean_folder.side_effect = lambda folder: folder
        def compile_schedule(schedule,record,label):
            self.assertEqual((str(schedule),schedule.get_legality_str()),("P(0)","P(0,L)"))
            record.update(B=1)
            return self.path
        runtime.b.compile.side_effect = compile_schedule
        runtime._product = Mock(return_value=self.build)
        runtime.baseline = self.build,None,None
        digest = self.build.key.artifact.so_sha256
        runtime.b.measure.verify.return_value = dict(status="VALID",library_sha256=digest)
        def paired(folder,base,candidate,tag):
            self.assertEqual(base,(self.path,digest,False))
            self.assertEqual(candidate,(self.path,digest,True))
            progress = folder/"times.jsonl"
            progress.write_text("fixture")
            return dict(baseline_raw_ms=[4]*3,raw_ms=[2]*3,blocks=3,
                        paired_speedup=2,scaled_MAD=0,raw_file=str(progress))
        runtime.b.measure.paired.side_effect = paired
        def attempt(cache):
            return cache.attempt("round","root",list(self.state.prefix),lambda:runtime.build(self.state),
                                 runtime.verify,runtime.measure)
        cache_file = self.root/"cache.json"
        with patch("phase2_g.native_runner.timing_lock",side_effect=lambda path:nullcontext()) as lock:
            first = attempt(RunCache(self.scope,state_path=cache_file))
            second = attempt(RunCache(self.scope,state_path=cache_file))
        self.assertEqual(first.ledger_delta,dict(B=1,V=1,E=1))
        self.assertEqual(first.status,"CONFIRMED")
        self.assertEqual(second.ledger_delta,dict(B=0,V=0,E=0))
        self.assertEqual(second.measurement, first.measurement)
        self.assertEqual(lock.call_count,2)
        runtime.b.measure.verify.assert_called_once_with(self.path,True,23)
        controller = SimpleNamespace(cache_path=cache_file, history=[
            dict(validation=first.validation,measurement=first.measurement)],tree=SimpleNamespace(nodes={}))
        runtime.audit_evidence(controller)
        ref = Path(first.validation["validation_ref"])
        original = ref.read_bytes()
        ref.write_bytes(original+b" ")
        with self.assertRaisesRegex(ValueError, "native evidence"):
            runtime.audit_evidence(controller)
        from phase2_g.controller import ResourceStop
        with self.assertRaisesRegex(ResourceStop, "native evidence"):
            attempt(runtime.guard_cache(RunCache(self.scope,state_path=cache_file)))
        ref.write_bytes(original)
        measured = Path(first.measurement["measurement_ref"])
        measured.unlink()
        with self.assertRaisesRegex(ValueError, "native evidence"):
            runtime.audit_evidence(controller)
        runtime._product.assert_called_once()
        self.assertEqual(runtime._product.call_args.args[:2],(digest,True))

    def test_live_compilation_consumes_exact_object_returned_by_native_binder(self):
        from phase2_g.native_runner import BoundSchedules, shared_program
        schedule = CertifiedSchedule("P(0)", "P(0,L)")
        module = SimpleNamespace(BindingError=ValueError,
                                 bind=Mock(return_value=(schedule,{},[],self.calls,None)))
        registry = BoundSchedules(module)
        registry.bind("program", {}, "proposal")
        self.assertIs(registry.compiler_input(self.state), schedule)
        self.calls[-1]["seconds"] = 3
        self.assertIsNot(registry.compiler_input(self.state), schedule)
        self.assertEqual(module.bind.call_count,1)
        self.assertIn('comp00', shared_program("for i", {"comp00":["prod"]}, {}))

    def test_root_cost_counts_server_and_all_coordinate_witnesses_at_call_boundary(self):
        from phase2_g.transition import FrozenBinder
        server = SimpleNamespace(run=Mock(return_value={}),endpoint="unchanged")
        program = SimpleNamespace(server=server)
        calls = [dict(operation="legality")]
        def bind(p, ids, proposal):
            self.assertEqual(p.server.endpoint,"unchanged")
            p.server.endpoint = "forwarded"
            p.server.run("legality", "")
            for flag in ("", "--prove", "--extrema"):
                subprocess.run([str(self.root/"coordinate_witness"),flag],check=True)
            return CertifiedSchedule("", "empty"),{},[],calls,[]
        registry = BoundSchedules(SimpleNamespace(BindingError=ValueError,bind=bind))
        binder = FrozenBinder(registry,program,{},self.scope.contract)
        with patch("subprocess.run") as process, patch("phase2_g.transition.State.issued") as issued:
            self.assertIs(binder.root(),issued.return_value)
            self.assertIs(subprocess.run,process)
        self.assertEqual(registry.native_call_count,4)
        self.assertEqual(binder.cost_snapshot()["native_legality_calls"],4)
        self.assertEqual(binder.cost_snapshot()["native_prefix_replay_steps"],0)
        self.assertEqual(binder.cost_snapshot()["g3_binder_calls"],0)
        self.assertIs(program.server,server)
        self.assertEqual(server.endpoint,"forwarded")
        self.assertEqual(calls,[dict(operation="legality")])

    def test_parallel_witness_not_double_counted_and_build_or_timing_not_counted(self):
        server = SimpleNamespace(run=Mock(return_value={}))
        program = SimpleNamespace(server=server)
        calls = [dict(operation="legality"),dict(operation="materialized_parallel_legality")]
        def bind(p, ids, proposal):
            p.server.run("legality", "P(0)")
            subprocess.run([str(self.root/"coordinate_witness"),"--parallel","P(0)"])
            subprocess.run(["c++","coordinate_witness.cpp","-o","coordinate_witness"])
            subprocess.run(["time_kernel","gemm","MEDIUM"])
            return CertifiedSchedule("P(0)","P(0,L)"),{},[],calls,[]
        registry = BoundSchedules(SimpleNamespace(BindingError=ValueError,bind=bind))
        with patch("subprocess.run") as process:
            result = registry.bind(program,{},object())
            self.assertIs(subprocess.run,process)
            subprocess.run([str(self.root/"coordinate_witness"),"--prove"])
        self.assertEqual(registry.native_call_count,2)
        self.assertEqual(result[3],calls)
        self.assertIsNot(result[3],calls)  # Native receipts cross a JSON ownership boundary.
        self.assertIs(program.server,server)

    def test_failed_witness_and_server_calls_count_and_restore_after_binding_error(self):
        from phase2_g.transition import FrozenBinder
        class BindingFailure(Exception):
            outcome = "rebind_required"
        for failing in ("witness", "server"):
            with self.subTest(failing=failing):
                server = SimpleNamespace(run=Mock(return_value={}))
                program = SimpleNamespace(server=server)
                error = BindingFailure("native attempt failed")
                error.state,error.steps,error.calls = {},[],[]
                if failing == "server":
                    server.run.side_effect = RuntimeError("native server failed")
                def bind(p, ids, proposal):
                    try:
                        p.server.run("legality", "")
                        error.calls.append(dict(operation="legality"))
                        subprocess.run([str(self.root/"coordinate_witness"),"--prove"])
                    except Exception as cause:
                        raise error from cause
                registry = BoundSchedules(SimpleNamespace(BindingError=BindingFailure,bind=bind))
                binder = FrozenBinder(registry,program,{},self.scope.contract)
                with patch("subprocess.run",side_effect=subprocess.TimeoutExpired("coordinate_witness",10)) as process:
                    with self.assertRaises(BindingFailure):
                        binder.bind(object())
                    self.assertIs(subprocess.run,process)
                expected = 2 if failing == "witness" else 1
                self.assertEqual(registry.native_call_count,expected)
                self.assertEqual(binder.cost_snapshot()["native_legality_calls"],expected)
                self.assertIs(program.server,server)
                self.assertIsNone(registry.last)


    def test_complete_binding_keeps_ordered_native_skeleton_and_rejection_evidence(self):
        from phase2_stage1a.lexical import protocol
        from phase2_g.native_runner import NativeBindingRejected
        proposal = protocol.parse_reply("comp00.Parallelize(L0)")
        tree = {"comp00":{"A":{"levels":[]}}}
        self.calls[-1]["isl_ast"] = "native AST"
        steps = [dict(step=1,action=proposal.dsl,before=tree,after=tree,bindings=[{"comp":"A"}],
                      native_action="P(0)",affected_computations=["A"],canonical_prefix="P(0)",
                      witness_ast="native AST",native_call_indices=[1])]
        shape = [["comp00","Parallelize",[["A","i"]]]]
        schedule = CertifiedSchedule("P(0)", "P(0,L)")
        class BindingFailure(Exception):
            outcome = "illegal"
        def bind(program, ids, request):
            for call in self.calls:
                program.server.run(call["operation"],call["schedule"])
            return schedule,tree,steps,self.calls,shape
        module = SimpleNamespace(BindingError=BindingFailure,bind=Mock(side_effect=bind))
        runtime = NativeRuntime.__new__(NativeRuntime)
        from phase2_g.transition import FrozenBinder
        program = SimpleNamespace(server=SimpleNamespace(run=Mock()))
        runtime.binder = FrozenBinder(BoundSchedules(module),program,{"comp00":["A"]},self.scope.contract)
        runtime.b = SimpleNamespace(p=object(),ids={"comp00":["A"]})
        runtime.root_state = SimpleNamespace(state_id="root")
        runtime.scope = self.scope
        state = runtime.certify_complete(proposal)
        self.assertEqual(state.receipt["skeleton_shape"],shape)
        self.assertIs(runtime.binder.native.compiler_input(state),schedule)
        self.assertEqual(runtime.binder.cost_snapshot()["native_legality_calls"],2)
        self.assertEqual(runtime.binder.cost_snapshot()["native_prefix_replay_steps"],1)
        err = BindingFailure("stopped at native solver")
        err.steps,err.calls,err.state = steps,self.calls,tree
        def failed_bind(program, ids, request):
            bind(program,ids,request)
            raise err
        module.bind.side_effect = failed_bind
        runtime._folder = lambda kind:self.root
        runtime.write = lambda path, data:path.write_text(json.dumps(data))
        with self.assertRaises(NativeBindingRejected) as captured:
            runtime.certify_complete(proposal)
        self.assertEqual(json.loads((self.root/"vg.json").read_text()),captured.exception.receipt)
        costs = runtime.binder.cost_snapshot()
        self.assertEqual(costs["native_legality_calls"],4)
        self.assertEqual(costs["native_prefix_replay_steps"],2)
        self.assertEqual(costs["g3_binder_calls"],0)
        self.assertGreaterEqual(costs["state_cert_seconds"],0)

    def test_static_initial_scope_is_exact_frozen_phase1_function_output(self):
        from phase2_g.native_runner import initial_scope_prompt
        tree = SimpleNamespace(computations=["A"],roots=[("i",0)],iterators={
            ("i",0):SimpleNamespace(name="i",level=0,parent_iterator=None,
                computations_list=["A"],child_iterators=[])})
        source = REPO.parent/"P0.6.1/scope/scope_summary.py"
        namespace = {}
        exec(compile(source.read_bytes(),str(source),"exec"),namespace)
        self.assertEqual(initial_scope_prompt(REPO.parent,tree,{"comp00":["A"]}),
                         namespace["scope_prompt"](tree,{"comp00":["A"]}))

    def test_native_finalize_uses_persisted_incumbent_and_shared_finalizer(self):
        from phase2_g.finalizer import Finalizer
        from phase2_stage1a.cache import RunCache
        runtime = NativeRuntime.__new__(NativeRuntime)
        runtime.b = SimpleNamespace(run=self.root,seed=23)
        runtime.baseline = self.build,{},dict(latency_ms=4)
        runtime.scope = self.scope
        runtime.audit_evidence = Mock()
        root_state = SimpleNamespace(prefix=(),receipt=dict(canonical=""))
        node = SimpleNamespace(active_schedule=[],measurement_key=self.build.key.digest)
        cache = self.root/"final-cache.json"
        RunCache(self.scope,state_path=cache)
        controller = SimpleNamespace(root="root",incumbent="root",states={"root":root_state},
            tree=SimpleNamespace(nodes={"root":node}),cache_path=cache)
        runtime.lock = self.root/"lock"
        runtime.b.measure = Mock()
        expected = dict(status="PASS",final_confirmed_speedup=1.0,search_incumbent_speedup=1.0)
        with patch.object(Finalizer,"run",return_value=expected) as final:
            result = runtime.finalize(controller)
        self.assertEqual(result,expected)
        final.assert_called_once()
        runtime.audit_evidence.assert_called_once_with(controller)

    def test_preflight_accepts_both_sizes_and_checks_official_heavy_inputs(self):
        from phase2_g.native_runner import provisioned_case
        import csv
        snapshot,pilot = self.root/"snapshot",self.root/"pilot"
        verify = snapshot/"P0.5/verify"
        files = ["bin/time_kernel","bin/function_gemm_MEDIUM_init.so","bin/function_gemm_MEDIUM_ref.so",
                 "bin/function_cholesky_LARGE_ref.so","verify.py","inputs.py","oracle.py","specs.tsv"]
        for item in files:
            path = verify/item
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(b"fixture")
        for path in [pilot/"stage1/pin.so",pilot/"env312/bin/python",pilot/"native-work/execution_profile.yaml"]:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(b"fixture")
        generator = snapshot/"generator.cpp"
        generator.write_bytes(b"generator")
        rows = [("gemm","MEDIUM"),("cholesky","LARGE")]
        with (snapshot/"working_set_report.csv").open("w",newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["kernel","size","generator","generator_sha256"])
            for kernel,size in rows: writer.writerow([kernel,size,generator.name,sha(generator)])
        specs = {k:dict(kernel=k,size=z,stem=f"function_{k}_{z}") for k,z in rows}
        (verify/"specs.json").write_text(json.dumps(specs))
        timing = self.root/"input.bin"
        timing.write_bytes(b"both sizes are selected from frozen specs")
        entry = dict(kernel="cholesky",size="LARGE",purpose="official_timing",path=str(timing),
                     bytes=timing.stat().st_size,sha256=sha(timing))
        (verify/"cache-manifest.json").write_text(json.dumps(dict(files=[entry])))
        self.assertEqual(provisioned_case(snapshot,pilot,"gemm","MEDIUM",timer_root=verify)["timing_inputs"],{})
        actual = provisioned_case(snapshot,pilot,"cholesky","LARGE",timer_root=verify)
        self.assertEqual(actual["timing_inputs"],{str(timing):sha(timing)})
        timing.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"timing input"):
            provisioned_case(snapshot,pilot,"cholesky","LARGE",timer_root=verify)

    def test_large_verifier_runs_frozen_script_with_local_input_cache(self):
        from phase2_g.native_runner import isolate_verify_cache
        import subprocess
        import sys
        verify,work = self.root/"frozen",self.root/"work"
        verify.mkdir()
        work.mkdir()
        (verify/"inputs.py").write_text('from pathlib import Path\nCACHE = Path(__file__).parent/"frozen-cache"')
        (verify/"verify.py").write_text(
            'import subprocess,sys\n'
            'if "--worker" in sys.argv:\n'
            '    import inputs\n'
            '    (inputs.CACHE/"observed").write_text("fixture")\n'
            'else:\n'
            '    subprocess.run([sys.executable,__file__,"--worker"],check=True)\n')
        target = isolate_verify_cache(verify,work)
        subprocess.run([sys.executable,"-B",str(target/"verify.py")],check=True,
                       env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1"))
        self.assertEqual((work/"verification-inputs/observed").read_text(),"fixture")
        self.assertFalse((verify/"frozen-cache").exists())

    def test_disk_guard_interrupts_build_and_leaves_physical_receipt(self):
        from phase2_g.controller import ResourceStop
        class DiskGuard(RuntimeError): pass
        run = NativeRuntime.__new__(NativeRuntime)
        run.b = Mock(run=self.root)
        run.b.clean_folder.side_effect = lambda folder: folder
        run.b.compile.side_effect = DiskGuard("less than three GiB free")
        run.disk_guard,run.backend_rejected,run.scope = DiskGuard,RuntimeError,self.scope
        run.schedules = BoundSchedules(SimpleNamespace(BindingError=ValueError))
        run.write = lambda path, data:path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ResourceStop,"build"):
            run.build(self.state)
        receipt, = self.root.glob("build-*/resource-stop.json")
        self.assertEqual(json.loads(receipt.read_text())["operation"],"build")

    def test_baseline_candidate_file_and_run_path_containment(self):
        run = NativeRuntime.__new__(NativeRuntime)
        run.b = SimpleNamespace(run=self.root/"run")
        baseline = run.b.run/"unscheduled/candidate.json"
        baseline.parent.mkdir(parents=True)
        baseline.write_text('{"verification":{"status":"VALID"}}')
        raw = baseline.parent/"times.jsonl"
        raw.write_text("frozen baseline raw timings")
        receipt = dict(validation_ref=str(baseline),validation_sha256=sha(baseline),
                       measurement_ref=str(raw),paired_raw_sha256=sha(raw),
                       measurement_record_ref=str(baseline),measurement_record_sha256=sha(baseline),
                       validation_status="VALID",measurement_status="UNCONFIRMED")
        run._audit_record(receipt,{})
        outside = self.root/"validation.json"
        outside.write_bytes(baseline.read_bytes())
        with self.assertRaisesRegex(ValueError,"outside"):
            run._audit_record(dict(receipt,validation_ref=str(outside)),{})
        baseline.unlink()
        with self.assertRaisesRegex(ValueError,"unavailable"):
            run._audit_record(receipt,{})

    def test_disk_guard_interrupts_paired_measurement_before_result_is_returned(self):
        from phase2_g.controller import ResourceStop
        class DiskGuard(RuntimeError): pass
        run = NativeRuntime.__new__(NativeRuntime)
        run.b = Mock(run=self.root)
        run.b.clean_folder.side_effect = lambda folder:folder
        run.b.measure.paired.side_effect = DiskGuard("disk limit")
        run.disk_guard,run.lock = DiskGuard,self.root/"lock"
        run.baseline = self.build,None,None
        run.write = lambda path, data:path.write_text(json.dumps(data))
        validation = self.root/"validation.json"
        validation.write_text("verified")
        receipt = dict(measurement_key=self.build.key.digest,validation_status="VALID",
                       validation_ref=str(validation),validation_sha256=sha(validation))
        with patch("phase2_g.native_runner.timing_lock",return_value=nullcontext()):
            with self.assertRaisesRegex(ResourceStop,"measure"):
                run.measure(self.build,receipt)
        record, = self.root.glob("paired-*/resource-stop.json")
        self.assertEqual(json.loads(record.read_text())["details"]["measurement_key"],self.build.key.digest)
