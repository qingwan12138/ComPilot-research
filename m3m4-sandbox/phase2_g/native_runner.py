"""Linux adapter for the frozen VG compiler and pinned, paired pilot evaluator."""
from __future__ import annotations

import ast
import csv
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

from m3_search.controller import Config
from m3_search.keys import ArtifactCacheKey, KernelCodeKey, MeasurementCacheKey, canonical_json
from m3_search.selector import paired_reward
from m3_search.state import SearchNode, fingerprint
from phase2_stage1a.cache import Build, BuildFailure, Scope
from phase2_stage1a.lexical import _bound_final
from .controller import ResourceStop, grounded_node
from .state import State
from .transition import Engine, FrozenBinder

REPO = Path(__file__).resolve().parents[1]
PINNED_NATIVE_SOURCES = {
    "P0.5/evaluator/backend.py": "4fd825778512fa231beee19d2d90925f044ed12093b93475db2f4c4b52670c30",
    "P0.5/evaluator/measure.py": "2138ea308a1ecfe66ea987f60b83d9a1aeb3376285a7e06f129553850f8c2abf",
    "P0.5/planner/protocol.py": "8fa5aeb0bd7c292b998cd287cbd94ae5c64fdc6bec82d66ae256f5ef1f04fa58",
    "P0.6-final/vg/binding.py": "2bf3a1edfe43ade171c34ca90b94630b908a19902c593dff5f0f2e1bc48d6fbc",
    "P0.6-final/vg/coordinates.py": "9fd9f1270bcd84e1194dbde9a18b41c6cd89b0657cddaf16e82a5c39ab2e3003",
    "P0.6-final/vg/native_tree.py": "c052cfed19fb583015b4682f7d4d3591e085dbfa2b108b7693aa32673584bd2f",
    "P0.6-final/vg/split_proof.py": "ba80312f3c348494113044f885f6dd35899a0d16a7f66c3eed5be45e631eb226",
    "P0.6-final/vg/ownership.py": "7867beb1473b0f0ddddd8cf3f9df88faa7a8adc6f73458fa9dd53da2cabb9a47",
    "P0.6-final/vg/coordinate_witness.cpp.in": "2ef1b221cde471cc1f791a5041feab4f53ccecc33f030be82dd858ded981060e",
    "P0.6.1/scope/scope_summary.py": "8ba35067c6fcb94b8965c5710fa9de347fd7f4df849ff6442705cb7af8115cbb",
}



def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@contextmanager
def timing_lock(path):
    # Use the existing, shared pilot inode even for read-only deployments.
    with Path(path).open("rb") as stream:
        import fcntl
        # Separate pilot deployments still share the host's Stage 1D lock.
        host = "/var/tmp/compilot-stage1d-timing.lock"
        descriptor = os.open(host, os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW, 0o644)
        with os.fdopen(descriptor, "rb") as host_stream:
            fcntl.flock(host_stream, fcntl.LOCK_EX)
            fcntl.flock(stream, fcntl.LOCK_EX)
            yield


@dataclass(frozen=True)
class CertifiedSchedule:
    """Exact two serialized inputs used by frozen Backend.compile, including after restart."""
    canonical: str
    legality: str

    @classmethod
    def from_state(cls, state):
        receipt = state.receipt
        call = [c for c in receipt["calls"] if c["operation"] == "legality"][-1]
        if (call.get("legality") is not True or call.get("exception")
                or call["schedule"] != receipt["canonical"] or not isinstance(call["legality_dsl"], str)):
            raise ValueError("inconsistent final frozen compiler witness")
        return cls(call["schedule"], call["legality_dsl"])

    def __str__(self):
        return self.canonical

    def get_legality_str(self):
        return self.legality


class BoundSchedules:
    """Keep the live schedule paired with its receipt, replay certified inputs after restart."""
    def __init__(self, module):
        self.module = module
        self.BindingError = module.BindingError
        self.last = None
        self._native_call_count = 0

    @property
    def native_call_count(self):
        """Cumulative physical native invocations, independent of frozen receipt coverage."""
        return self._native_call_count

    def _count_native_call(self):
        self._native_call_count += 1

    def bind(self, program, ids, proposal):
        self.last = None
        # Frozen calls omit capture/prove/extrema processes; count at their
        # actual invocation boundaries without changing receipt/state identity.
        # NativeRuntime owns one dedicated serial process, so this patch cannot
        # overlap another bind, compiler, verifier, or timer operation.
        original_run = subprocess.run
        def counted_run(*args, **kwargs):
            command = args[0] if args else kwargs.get("args")
            if (isinstance(command,(list,tuple)) and command
                    and isinstance(command[0],(str,bytes,os.PathLike))
                    and Path(os.fsdecode(command[0])).name == "coordinate_witness"):
                self._count_native_call()
            return original_run(*args,**kwargs)

        with ExitStack() as stack:
            stack.enter_context(patch.object(subprocess,"run",counted_run))
            server = getattr(program,"server",None)
            if server is not None:
                stack.enter_context(patch.object(program,"server",_CountedServer(server,self._count_native_call)))
            result = self.module.bind(program, ids, proposal)
        schedule, tree, steps, calls, shape = result
        # The frozen binder emits tuple node IDs, while State owns JSON data.
        # Normalize at this native boundary so live and restored receipts have
        # the same representation; preserve the exact live compiler schedule.
        tree, steps, calls, shape = json.loads(json.dumps(
            [tree, steps, calls, shape], allow_nan=False))
        self.last = fingerprint([str(schedule),steps,calls]), schedule
        return schedule, tree, steps, calls, shape

    def compiler_input(self, state):
        expected = CertifiedSchedule.from_state(state)
        receipt = state.receipt
        identity = fingerprint([expected.canonical,receipt["steps"],receipt["calls"]])
        if self.last and self.last[0] == identity:
            schedule = self.last[1]
            if str(schedule) != expected.canonical or schedule.get_legality_str() != expected.legality:
                raise ValueError("live native schedule changed after certification")
            return schedule
        return expected


class _CountedServer:
    """Transparent server proxy; count attempts before entering the native implementation."""
    __slots__ = ("_server", "_count")

    def __init__(self, server, count):
        object.__setattr__(self,"_server",server)
        object.__setattr__(self,"_count",count)

    def __getattr__(self, name):
        return getattr(self._server,name)

    def __setattr__(self, name, value):
        setattr(self._server,name,value)

    def run(self, *args, **kwargs):
        self._count()
        return self._server.run(*args,**kwargs)


def shared_program(nest, ids, renamed_loops):
    return ("Annotated loop nest:\n" + str(nest)
            + "\nComputation IDs: " + json.dumps(ids, sort_keys=True)
            + "\nRenamed loops: " + json.dumps(renamed_loops, sort_keys=True))


def initial_scope_prompt(snapshot, tree, ids):
    """Execute the exact pinned Phase 1 scope formatter against the untouched tree."""
    relative = "P0.6.1/scope/scope_summary.py"
    path = Path(snapshot)/relative
    if sha(path) != PINNED_NATIVE_SOURCES[relative]:
        raise ValueError("initial scope formatter differs from frozen Phase 1")
    namespace = {}
    exec(compile(path.read_bytes(),str(path),"exec"),namespace)
    return namespace["scope_prompt"](tree,ids)


TIMER_VERIFY = Path("/root/ComPilot-research/feasibility-v1.1/P0.5/verify")


def provisioned_case(snapshot, pilot, kernel, size, *, timer_root=TIMER_VERIFY):
    """Verify the frozen binary's actual read-only input locations before opening a server."""
    verifier = snapshot/"P0.5/verify"
    specs = json.loads((verifier/"specs.json").read_bytes())
    entries = [s for s in specs.values() if (s["kernel"],s["size"]) == (kernel,size)]
    with (snapshot/"working_set_report.csv").open() as stream:
        rows = [r for r in csv.DictReader(stream) if (r["kernel"],r["size"]) == (kernel,size)]
    if len(entries) != 1 or len(rows) != 1:
        raise ValueError(f"kernel/size absent or ambiguous in frozen inventory: {kernel}/{size}")
    spec,row = entries[0],rows[0]
    if sha(snapshot/row["generator"]) != row["generator_sha256"]:
        raise ValueError("unsealed generator")
    heavy = size == "LARGE" and kernel in ("cholesky","ludcmp")
    required = [pilot/"env312/bin/python",pilot/"stage1/pin.so",pilot/"native-work/execution_profile.yaml",
                verifier/"verify.py",verifier/"oracle.py",verifier/"inputs.py",verifier/"bin/time_kernel",
                verifier/"bin"/(spec["stem"]+"_ref.so")]
    for path in required:
        if not path.is_file():
            raise FileNotFoundError(f"missing provisioned {kernel}/{size} dependency: {path}")
    # The pinned C++ timer embeds this directory in its executable.
    timer_sources = ["specs.tsv"]
    if not heavy:
        timer_sources.append("bin/"+spec["stem"]+"_init.so")
    inputs = {}
    for name in timer_sources:
        digest = sha(timer_root/name)
        if digest != sha(verifier/name):
            raise ValueError(f"frozen timer input disagrees with selected snapshot: {name}")
    if heavy:
        files = json.loads((verifier/"cache-manifest.json").read_bytes())["files"]
        matches = [e for e in files if (e["kernel"],e["size"],e["purpose"]) == (kernel,size,"official_timing")]
        if len(matches) != 1:
            raise ValueError("missing official heavy timing input in frozen manifest")
        entry = matches[0]
        path = Path(entry["path"])
        if path.stat().st_size != entry["bytes"] or sha(path) != entry["sha256"]:
            raise ValueError(f"official heavy timing input changed: {path}")
        inputs[str(path)] = entry["sha256"]
    return dict(row=row,spec=spec,heavy=heavy,timing_inputs=inputs,
                timer_sources={name:sha(timer_root/name) for name in timer_sources})


def isolate_verify_cache(verifier, work):
    """Preserve frozen worker generation, file locking and byte checks in a run-local cache."""
    target = work/"verify"
    target.mkdir(exist_ok=True)
    cache = work/"verification-inputs"
    cache.mkdir(exist_ok=True)
    # The frozen parent starts sys.executable + __file__ + --worker. Keeping this
    # entry point in __file__ routes the independent worker through the same shim.
    # Source globals and inputs.V point at the original reference libraries.
    script = (
        "import sys\nfrom pathlib import Path\n"
        f"source = Path({str(verifier)!r})\n"
        "sys.path.insert(0, str(source))\n"
        "if '--worker' in sys.argv:\n"
        "    import inputs\n"
        f"    inputs.CACHE = Path({str(cache)!r})\n"
        "    __file__ = str(source / 'verify.py')\n"
        "exec(compile((source/'verify.py').read_bytes(),str(source/'verify.py'),'exec'))\n"
    )
    dest = target/"verify.py"
    if dest.exists():
        if dest.read_text(encoding="utf-8") != script:
            raise ValueError("run-local verifier wrapper changed")
    else:
        with dest.open("x",encoding="utf-8") as stream:
            stream.write(script)
    return target


def _pilot_classes(pilot, backend, measure):
    # The frozen entry module imports a planner driver. Load only its two native classes.
    path = pilot / "nativepilot.py"
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != "d33635f0df10aabfe56631c4989afbb96650d44d5bbd6293397b67e4836f6e41":
        raise ValueError("unexpected native pilot source fingerprint")
    import shutil
    env = dict(backend=backend, measure=measure, HERE=pilot, shutil=shutil,
               subprocess=subprocess, json=json, time=time)
    tree = ast.parse(raw, filename=str(path))
    tree.body = [n for n in tree.body if isinstance(n, ast.ClassDef)
                 and n.name in ("PinnedMeasurement", "PilotBackend")]
    exec(compile(tree, str(path), "exec"), env)
    return env["PilotBackend"], env["PinnedMeasurement"]


def _receipt(build, verified, ref):
    digest = build.key.artifact.so_sha256
    if verified["status"] in ("VALID", "INVALID") and verified.get("library_sha256") != digest:
        raise ValueError("independent verification identified a different shared object")
    return dict(verified, validation_status=verified["status"], validation_ref=str(ref),
                so_sha256=digest, measurement_key=build.key.digest)


def _timed(build, verified, rec):
    blocks = list(map(list, zip(rec["baseline_raw_ms"], rec["raw_ms"], strict=True)))
    if len(blocks) != rec["blocks"] or not Path(rec["raw_file"]).is_file():
        raise ValueError("missing or incomplete paired timing evidence")
    noisy = abs(rec["paired_speedup"] - 1) <= max(.01, 2 * rec["scaled_MAD"])
    return dict(rec, measurement_status="UNCONFIRMED" if noisy else "CONFIRMED",
                measurement_ref=rec["raw_file"], paired_raw_sha256=sha(rec["raw_file"]),
                validation_status=verified["validation_status"],
                validation_ref=verified["validation_ref"], validation_sha256=verified["validation_sha256"],
                measurement_key=build.key.digest,
                paired_blocks=blocks, noise_flagged=noisy)


class NativeBindingRejected(ValueError):
    def __init__(self, error, ref):
        super().__init__(str(error))
        self.receipt = dict(status=error.outcome, reason=str(error), calls=error.calls,
                            steps=error.steps, state=error.state, receipt_ref=str(ref))


class EvidenceCheckedCache:
    """Verify physical evidence on return from RunCache, including hits during an active round."""
    def __init__(self,cache,check):
        self.cache, self.check = cache, check

    def attempt(self,*args,**kwargs):
        outcome = self.cache.attempt(*args,**kwargs)
        self.check(outcome.validation, outcome.measurement)
        return outcome


class NativeRuntime:
    disk_guard = ()

    def __init__(self, args, b, binding, snapshot, pilot, profile, lock, measure, case, verify_entry):
        self.b, self.lock, self.write = b, lock, measure.write
        self.disk_guard = measure.DiskGuard
        self.computation_ids = tuple(sorted(b.ids))
        self.program_description = shared_program(b.nest, b.ids, b.loop_names)
        self.scope_prompt = initial_scope_prompt(snapshot, b.p.tree, b.ids)
        row = case["row"]
        source = sha(b.src)
        if source != row["generator_sha256"]:
            raise ValueError("unsealed generator")
        cpus = tuple(b.measure.cpus)
        if cpus != (4, 2, 6, 0) or b.measure.primary != 4:
            raise ValueError("unexpected pinned execution profile")
        linked = subprocess.check_output(["ldd", str(b.server)], text=True)
        libs = {name:sha(path) for name,path in re.findall(r"^\s*(\S+) => (/\S+)", linked, re.M)}
        halide = {k:v for k,v in libs.items() if "halide" in k.lower()}
        if not halide or not any("tiramisu" in k.lower() for k in libs):
            raise ValueError("missing compiler library identity")
        generator_lib = importlib.import_module("tiralib.tiramisu.tiramisu_program")
        machine = fingerprint([os.uname().nodename, Path("/etc/machine-id").read_text().strip()])
        cpu = Path("/proc/cpuinfo").read_text().split("\n\n")[0]
        target = fingerprint([machine, sha(snapshot/"target_profile.yaml"), cpu.split("flags")[1].splitlines()[0]])
        verifier = measure.VERIFY
        spec = case["spec"]
        self.contract = dict(
            workload=b.kernel+"-"+b.size, source=source,
            shape=tuple(int(x) for group in re.findall(r"\[([^\]]+)\]", row["buffers"]) for x in group.split(",")),
            io_contract=row["dtype"]+"/"+row["buffers"], compiler=fingerprint([sha(b.server), libs]),
            llvm="LLVM embedded in Halide DSO:"+fingerprint(halide), halide=fingerprint(halide),
            tiralib=sha(generator_lib.__file__), compile_options=(sha(snapshot/"configs/config.yaml"),
            sha(snapshot/"compiler_flags_report.md")), target_profile=target,
            execution_profile=fingerprint([sha(profile), sha(pilot/"stage1/pin.so")]),
            threads=4, cpu_affinity=cpus, measurement_protocol=fingerprint([sha(measure.__file__),
            sha(pilot/"nativepilot.py"), sha(verifier/"bin/time_kernel"),case["timing_inputs"],case["timer_sources"],b.seed,"search",3]),
            verification_contract=fingerprint([b.seed, "run-local-frozen-inputs" if case["heavy"] else "frozen-inputs", *[sha(verifier/name) for name in
            ("verify.py","oracle.py","inputs.py","specs.json","bin/"+spec["stem"]+"_ref.so")]]))
        base_file = b.run / "unscheduled/candidate.json"
        if args.resume:
            base = json.loads(base_file.read_bytes())
        else:
            try:
                base = b.baseline()
            except self.disk_guard as exc:
                self._stop_for_storage(b.run,"baseline",exc,dict(seed=b.seed,kernel=b.kernel,size=b.size))
        if base.get("outcome") != "ran" or base["verification"]["status"] != "VALID":
            raise ValueError("unscheduled native baseline failed: "+str(base.get("feedback")))
        self.contract["paired_baseline"] = base["object"]
        root_build = self._product(base["object"], False, base_file.parent)
        base_v = dict(_receipt(root_build, base["verification"], base_file),validation_sha256=sha(base_file))
        baseline_time = dict(_timed(root_build, base_v, base), measurement_record_ref=str(base_file),
                             measurement_record_sha256=base_v["validation_sha256"])
        self.baseline = root_build, base_v, baseline_time
        run_id = getattr(args, "run_id", None) or str(Path(args.out).resolve())
        self.scope = Scope(run_id, b.seed, b.kernel, machine, root_build.key.execution_contract_fingerprint)
        settings = dict(scope=asdict(self.scope), arm=args.arm, snapshot=str(snapshot), pilot=str(pilot),
                        shared_timing_lock=str(lock), run=str(b.run), scratch_parent=str(b.storage),
                        verify_entry=str(verify_entry/"verify.py"), verify_entry_sha256=sha(verify_entry/"verify.py"),
                        timing_inputs=case["timing_inputs"],
                        generator=str(b.src), generator_sha256=source, compiler_libraries=libs,
                        backend_sha256=sha(sys.modules["backend"].__file__),
                        pin_sha256=sha(pilot/"stage1/pin.so"), adapter_sha256=sha(__file__),
                        baseline_sha256=base["object"], baseline_receipt_sha256=sha(base_file),
                        baseline_times_sha256=self.baseline[2]["paired_raw_sha256"])
        provenance = b.run/"stage1d-native.json"
        if args.resume:
            if json.loads(provenance.read_bytes()) != settings:
                raise ValueError("native provenance changed since checkpoint")
        else:
            self.write(provenance, settings)
        self.config = Config(run_id=run_id, seed=b.seed, budget_axis=getattr(args,"budget_axis","T"),
                             budget_limit=getattr(args,"budget_limit",30),context_cap=getattr(args,"context_cap",4096),
                             source=source,compiler=self.contract["compiler"],target=target)
        self.schedules = BoundSchedules(binding)
        self.binder = FrozenBinder(self.schedules, b.p, b.ids, self.scope.contract)
        self.engine = Engine(self.binder)
        saved = b.run / "root-state.json"
        if args.resume:
            self.root_state = State.from_dict(json.loads(saved.read_bytes()))
            if self.root_state.program != self.scope.contract or self.root_state.prefix:
                raise ValueError("native contract changed since checkpoint")
        else:
            self.root_state = self.binder.root()
            self.write(saved, self.root_state.to_dict())
        root = SearchNode("root", None, 0, root_build.key.workload, [], [], {}, {}, {}, "")
        self.root_node = grounded_node(root, self.root_state, root_build.key)
        self.root_node.node_id, self.root_node.parent_id, self.root_node.depth = "root", None, 0

    def certify_complete(self, proposal):
        try:
            schedule, tree, steps, calls, shape = self.binder.bind(proposal)
        except self.binder.native.BindingError as error:
            path = self._folder("binding-rejection")/"vg.json"
            rejection = NativeBindingRejected(error,path)
            self.write(path,rejection.receipt)
            raise rejection from error
        proof = dict(status="CERTIFIED", canonical=str(schedule), proposal_dsl=proposal.dsl,
                     steps=steps, calls=calls, state=tree, skeleton_shape=shape)
        if not _bound_final(SimpleNamespace(proposal=proposal), proof):
            raise ValueError("incomplete frozen full-schedule legality witness")
        return State.issued(self.scope.contract, 1, tree, proof,
                            prefix=tuple(a.render() for a in proposal.actions),base_state_id=self.root_state.state_id)

    def _product(self, digest, parallel, folder):
        from m4_static.binary_e1 import analyze
        from m4_static.schema import serialize
        path = self.b.artifact_dir / digest
        if sha(path) != digest:
            raise ValueError("persisted native artifact digest mismatch")
        static = serialize(analyze(path, target=os.uname().machine, config=self.contract["execution_profile"]))
        key = MeasurementCacheKey(ArtifactCacheKey(digest),KernelCodeKey(**static["KernelCodeKey"]),**self.contract)
        contract_path = folder/"measurement-contract.json"
        payload = dict(key=asdict(key),digest=key.digest)
        if contract_path.exists():
            existing = json.loads(contract_path.read_bytes())
            if existing.get("digest") != key.digest or MeasurementCacheKey.from_dict(existing["key"]) != key:
                raise ValueError("persisted execution contract differs from current native configuration")
        else:
            self.write(contract_path, payload)
        return Build(path, key, dict(parallel=parallel, folder=str(folder)))

    def _folder(self, kind):
        return self.b.clean_folder(Path(tempfile.mkdtemp(prefix=kind+"-",dir=self.b.run)))

    def build(self, state):
        if state.program != self.scope.contract:
            raise ValueError("certified state belongs to another native execution contract")
        schedule = self.schedules.compiler_input(state)
        folder = self._folder("build")
        self.write(folder/"vg.json", state.to_dict())
        rec = dict(B=0,S=0,canonical=str(schedule),proposal=list(state.prefix))
        try:
            path = self.b.compile(schedule, rec, "candidate")
            parallel = any(a.split(".",1)[1].startswith("Parallelize(") for a in state.prefix)
            return self._product(sha(path), parallel, folder)
        except self.disk_guard as exc:
            self._stop_for_storage(folder,"build",exc,rec)
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError, self.backend_rejected) as exc:
            rec["error"] = str(exc)
            return BuildFailure("COMPILE_REJECTED", bool(rec["B"]))
        finally:
            self.write(folder/"build.json", rec)
            self.b.cleanup()

    def verify(self, build):
        folder = self._folder("verify")
        dest = folder / "validation.json"
        with timing_lock(self.lock):
            try:
                raw = self.b.measure.verify(build.path, build.evidence["parallel"], self.b.seed)
                result = _receipt(build, raw, dest)
            except self.disk_guard as exc:
                self._stop_for_storage(folder,"verify",exc,dict(measurement_key=build.key.digest))
            except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
                result = _receipt(build, dict(status="UNKNOWN", error=str(exc)), dest)
        self.write(dest, result)
        return dict(result,validation_sha256=sha(dest))

    def measure(self, build, verification):
        folder = self._folder("paired")
        base = self.baseline[0]
        if not base.intact() or not build.intact() or verification["measurement_key"] != build.key.digest:
            raise ValueError("measurement input changed")
        self._check_before_use(verification)
        candidate = (build.path, build.key.artifact.so_sha256, build.evidence["parallel"])
        try:
            with timing_lock(self.lock):
                raw = self.b.measure.paired(folder, (base.path,base.key.artifact.so_sha256,False),
                                            candidate, "search/"+build.key.digest)
            result = _timed(build, verification, raw)
        except self.disk_guard as exc:
            self._stop_for_storage(folder,"measure",exc,dict(measurement_key=build.key.digest))
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
            result = dict(measurement_status="MEASUREMENT_UNAVAILABLE",error=str(exc),
                          measurement_key=build.key.digest,validation_status=verification["validation_status"],
                          validation_ref=verification["validation_ref"],validation_sha256=verification["validation_sha256"])
            partial = folder/"times.jsonl"
            if partial.is_file():
                result.update(measurement_ref=str(partial),paired_raw_sha256=sha(partial))
        dest = folder/"measurement.json"
        self.write(dest, result)
        return dict(result,measurement_record_ref=str(dest),measurement_record_sha256=sha(dest))

    def guard_cache(self, cache):
        return EvidenceCheckedCache(cache,self._check_before_use)

    def finalize(self, controller):
        """Resolve the already selected persisted ELF, then independently confirm it."""
        from .finalizer import Finalizer, _write
        from statistics import median
        result = dict(status="FAIL",finalization_status="FINALIZATION_FAILED",
                      search_incumbent_speedup=None,final_confirmed_speedup=None)
        try:
            self.audit_evidence(controller)
            node = controller.tree.nodes[controller.incumbent]
            state = controller.states[controller.incumbent]
            schedule = list(state.prefix)
            if schedule != list(node.active_schedule):
                raise ValueError("selected node and certified full schedule disagree")
            if controller.incumbent == controller.root:
                selected = self.baseline[0]
                if schedule or node.measurement_key != selected.key.digest:
                    raise ValueError("baseline selection differs from the native root")
                speedup = 1.0
            else:
                envelope = json.loads(controller.cache_path.read_bytes())
                cache = envelope["payload"]
                scope = canonical_json(asdict(self.scope))
                if (envelope["sha256"] != hashlib.sha256(canonical_json(cache).encode()).hexdigest()
                        or cache["scope"] != scope):
                    raise ValueError("selected artifact cache checksum or scope changed")
                _, path, digest, evidence = cache["builds"][canonical_json([scope,schedule])]
                key = MeasurementCacheKey.from_dict(cache["keys"][digest])
                if (key.digest != digest or digest != node.measurement_key
                        or key.execution_contract_fingerprint != self.scope.contract):
                    raise ValueError("selected artifact differs from incumbent measurement identity")
                selected = Build(Path(path),key,evidence)
                if selected.path.resolve() != (self.b.artifact_dir/key.artifact.so_sha256).resolve():
                    raise ValueError("selected artifact is outside its persistent native store")
                search = cache["measurements"][digest][1]
                if paired_reward(search) is None:
                    raise ValueError("selected incumbent lacks valid search measurement evidence")
                speedup = median(b/c for b,c in search["paired_blocks"])
            result["search_incumbent_speedup"] = speedup
            finalizer = Finalizer(folder=self.b.run/"finalization", baseline=self.baseline[0],
                selected=selected, selected_schedule=schedule, selected_canonical=state.receipt["canonical"],
                search_seed=self.b.seed, search_incumbent_speedup=speedup,
                baseline_latency_ms=self.baseline[2]["latency_ms"], measurement=self.b.measure,
                timing_lock=lambda:timing_lock(self.lock))
            return finalizer.run()
        except Exception as error:
            result["error"] = str(error)
            _write(self.b.run/"finalization-failure.json",result)
            return result

    def _check_before_use(self, *receipts):
        checked = {}
        try:
            for receipt in receipts:
                self._audit_record(receipt,checked)
        except ValueError as error:
            raise ResourceStop(str(error)) from error

    def _stop_for_storage(self, folder, operation, error, details):
        receipt = folder/"resource-stop.json"
        try:
            self.write(receipt,dict(operation=operation,reason=str(error),details=details))
        except OSError as log_error:
            raise ResourceStop(f"native disk guard interrupted {operation}: {error}; could not write {receipt}: {log_error}") from error
        raise ResourceStop(f"native disk guard interrupted {operation}: {error}; evidence {receipt}") from error

    def _audit_record(self, receipt, checked):
        if not receipt:
            return
        root = self.b.run.resolve()
        baseline = root/"unscheduled/candidate.json"
        pairs = (("validation_ref","validation_sha256","validation.json"),
                 ("measurement_ref","paired_raw_sha256","times.jsonl"),
                 ("measurement_record_ref","measurement_record_sha256","measurement.json"))
        for ref, digest, filename in pairs:
            required = (ref == "validation_ref" and receipt.get("validation_status") is not None
                        or ref == "measurement_ref" and receipt.get("measurement_status") in ("CONFIRMED","UNCONFIRMED")
                        or ref == "measurement_record_ref" and receipt.get("measurement_status") is not None)
            if ref not in receipt and not required:
                continue
            path = Path(receipt.get(ref) or ".")
            resolved = path.resolve()
            if (not path.is_absolute() or not resolved.is_relative_to(root)
                    or not (resolved.name == filename or (resolved == baseline and ref != "measurement_ref"))):
                raise ValueError(f"native evidence reference outside expected run location: {path}")
            if resolved not in checked:
                try:
                    checked[resolved] = sha(resolved)
                except OSError as error:
                    raise ValueError(f"native evidence unavailable: {resolved}") from error
            if checked[resolved] != receipt.get(digest):
                raise ValueError(f"native evidence digest differs from checkpoint: {resolved}")

    def audit_evidence(self, controller):
        """Check physical receipts behind both cache levels and committed tree rewards."""
        cache = json.loads(controller.cache_path.read_bytes())["payload"]
        observed = {}
        refs = set()
        def check(receipt):
            if receipt:
                self._audit_record(receipt, observed)
                for ref in ("validation_ref","measurement_ref"):
                    if receipt.get(ref):
                        refs.add((receipt.get("measurement_key"),ref,receipt[ref]))
        for receipt in self.baseline[1:]:
            check(receipt)
        for records in (cache["validations"],cache["measurements"]):
            for key, (_, receipt) in records.items():
                if receipt.get("measurement_key") != key:
                    raise ValueError("native evidence key differs from cache")
                check(receipt)
        for row in controller.history:
            check(row.get("validation"))
            check(row.get("measurement"))
        for node in controller.tree.nodes.values():
            for ref in ("validation_ref","measurement_ref"):
                value = getattr(node,ref)
                if value and (node.measurement_key,ref,value) not in refs:
                    raise ValueError(f"tree references unverified native evidence: {value}")

@contextmanager
def open_native(args):
    """One dedicated, model-free Linux process per run, with all outputs below args.out/native."""
    if sys.platform != "linux":
        raise RuntimeError("native execution requires the provisioned Linux worker")
    size = str(getattr(args,"size","MEDIUM")).upper()
    if os.sched_getaffinity(0) != {1, 3, 5, 7}:
        raise RuntimeError("launch the driver with taskset -c 1,3,5,7")
    snapshot = Path(getattr(args,"snapshot",None) or REPO.parent/"feasibility-v1.1").resolve(strict=True)
    pilot = Path(getattr(args,"pilot",None) or REPO/"pilot-c9i-multiseed").resolve(strict=True)
    profile = pilot / "native-work/execution_profile.yaml"
    lock = pilot / "timing.lock"
    where = (Path(args.out).resolve() / "native").resolve()
    if any(where.is_relative_to(forbidden) for forbidden in (pilot, snapshot)):
        raise ValueError("native run output overlaps a frozen input directory")
    if not lock.is_file():
        raise FileNotFoundError("expected provisioned shared pilot timing lock: "+str(lock))
    required = [snapshot/"target_profile.yaml", snapshot/"compiler_flags_report.md", snapshot/"configs/config.yaml",
                snapshot/"reference/src/compilot_utils.py", snapshot/"P0.6-final/vg/coordinate_witness.cpp.in",
                snapshot/"P0.5/planner/protocol.py", pilot/"nativepilot.py"]
    for path in required:
        if not path.is_file():
            raise FileNotFoundError(f"missing provisioned native dependency: {path}")
    for relpath, expected_hash in PINNED_NATIVE_SOURCES.items():
        if sha(snapshot / relpath) != expected_hash:
            raise ValueError("native source differs from the frozen revision: " + relpath)
    case = provisioned_case(snapshot,pilot,args.kernel,size)
    where.mkdir(parents=True, exist_ok=True)
    run = where/"run"
    if args.resume and not (run/"root-state.json").is_file():
        raise ValueError("missing native resume baseline/root certificate")
    if not args.resume and run.exists():
        raise ValueError("native run exists; select resume or a fresh output")
    paths = [snapshot/"P0.6-final/vg", snapshot/"P0.5/evaluator", snapshot/"P0.5/planner",
             snapshot/"reference/src", snapshot/"observed", pilot/"native-work/pydeps", pilot/"deps"]
    with ExitStack() as stack:
        stack.enter_context(patch.object(sys, "dont_write_bytecode", True))
        stack.enter_context(patch.object(sys, "path", [*map(str, paths), *sys.path]))
        stack.enter_context(patch.dict(os.environ, dict(PYTHONDONTWRITEBYTECODE="1",
            USE_RESPONSE_LOOKUP="0",LOOKUP_DIR_SUFFIX="stage1d",
            OPENAI_API_KEY=os.environ.get("OPENAI_API_KEY") or "local-native-placeholder")))
        backend = importlib.import_module("backend")
        measure = importlib.import_module("measure")
        binding = importlib.import_module("binding")
        vg = snapshot/"P0.6-final/vg"
        for name, source in ((backend, paths[1]), (measure, paths[1]), (binding, vg),
                             (binding.coordinates, vg)):
            if Path(name.__file__).resolve().parent != source:
                raise RuntimeError("unexpected frozen module origin: "+str(name.__file__))
        if (measure.VERIFY.resolve() != (snapshot/"P0.5/verify")
                or backend.ROOT.resolve() != snapshot or measure.ROOT.resolve() != snapshot):
            raise ValueError("unexpected frozen evaluator root or verifier configuration")
        protocol_path = Path(sys.modules["protocol"].__file__)
        if sha(protocol_path) != sha(snapshot/"P0.5/planner/protocol.py"):
            raise ValueError("native and lexical protocol sources differ")
        verify_entry = isolate_verify_cache(measure.VERIFY, where) if case["heavy"] else measure.VERIFY
        pinned_env = SimpleNamespace(Measurement=measure.Measurement, VERIFY=verify_entry)
        native_cls, measurement_cls = _pilot_classes(pilot, backend, pinned_env)
        data = where / "evaluator"
        data.mkdir(exist_ok=True)
        for module, name, value in (
            (backend,"P05",where), (backend,"DATA",data), (measure,"DATA",data),
            (binding.coordinates,"CACHE",where/"witnesses"), (backend,"Measurement",measurement_cls),
            (backend,"timing_lock",lambda: timing_lock(lock))):
            stack.enter_context(patch.object(module,name,value))
        try:
            native = native_cls(args.kernel,args.seed,run,size=size,profile=profile)
        except measure.DiskGuard as error:
            receipt = where/"resource-stop.json"
            try:
                measure.write(receipt,dict(operation="setup",reason=str(error)))
            finally:
                raise ResourceStop(f"native setup disk guard: {error}; evidence location {receipt}") from error
        stack.callback(native.close)
        runtime = NativeRuntime(args,native,binding,snapshot,pilot,profile,lock,measure,case,verify_entry)
        runtime.backend_rejected = backend.Rejected
        yield runtime
