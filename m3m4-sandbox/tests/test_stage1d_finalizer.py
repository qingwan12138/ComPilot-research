"""Offline tests of the production finalizer; no compiler, model or host timing."""
from contextlib import nullcontext
import ast
import hashlib
import json
from pathlib import Path
import random
import statistics
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from m3_search.keys import ArtifactCacheKey, KernelCodeKey, MeasurementCacheKey
from phase2_stage1a.cache import Build


class FinalizerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.base = self.product("base", False)
        self.winner = self.product("winner", True)
        self.measure = Mock()
        self.measure.verify.side_effect = lambda path, parallel, seed: dict(
            status="VALID", library_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), seed=seed)
        self.measure.paired.side_effect = self.paired
        self.latency = 4.0

    def product(self, name, parallel):
        path = self.root/name
        path.write_bytes(b"\x7fELF" + name.encode())
        artifact = ArtifactCacheKey(hashlib.sha256(path.read_bytes()).hexdigest())
        kernel = KernelCodeKey("fixture", "1"*64, "2"*64, "3"*64, "x86", "abi")
        key = MeasurementCacheKey(artifact, kernel, "kernel-MEDIUM", "source", (2,), "io",
            "compiler", "llvm", "halide", "tir", ("flags",), "target", "exec", 4, (4,2,6,0),
            "timer", "base", "verify")
        return Build(path, key, dict(parallel=parallel))

    def paired(self, folder, base, candidate, tag, confirm_ms=None):
        same = base[1] == candidate[1]
        tier, count = ("slow", 5) if confirm_ms > 1000 else (("short", 11) if confirm_ms < 100 else ("middle", 7))
        b, c = self.latency, self.latency if same else self.latency/1.5
        rows = []
        for block in range(count+1):
            arms = ["baseline", "candidate"] if block % 2 else ["candidate", "baseline"]
            for pos, arm in enumerate(arms, 1):
                rows.append(dict(phase="measured" if block else "warmup", block=block,
                    position=pos, arm=arm, ms=b if arm=="baseline" else c,
                    sha256=base[1] if arm=="baseline" else candidate[1]))
        raw = folder/"times.jsonl"
        raw.write_text("".join(json.dumps(row)+"\n" for row in rows))
        return dict(blocks=count, raw_ms=[c]*count, baseline_raw_ms=[b]*count,
            latency_ms=c, baseline_median_ms=b, normalized_latency=c/b, paired_speedup=b/c,
            median_paired_speedup=b/c, scaled_MAD=0.0, tier=tier, tier_reference_ms=confirm_ms,
            terminal_reason="same_binary_after_minimum_blocks" if same else "outside_prespecified_noise_band",
            raw_file=str(raw), warmups_per_arm=1)

    def finalizer(self, **kwargs):
        from phase2_g.finalizer import Finalizer
        settings = dict(folder=self.root/"finalization", baseline=self.base, selected=self.winner,
            selected_schedule=["comp00.Parallelize(L0)"], selected_canonical="P(0)", search_seed=23,
            search_incumbent_speedup=2.0, baseline_latency_ms=self.latency,
            measurement=self.measure, timing_lock=lambda:nullcontext())
        settings.update(kwargs)
        return Finalizer(**settings)

    def test_independent_confirmation_separates_search_and_final_metrics(self):
        result = self.finalizer().run()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["search_incumbent_speedup"], 2.0)
        self.assertEqual(result["final_confirmed_speedup"], 1.5)
        self.assertEqual(result["independent_validation_seed"], 47023)
        self.assertEqual([c.args[2] for c in self.measure.verify.call_args_list], [47023, 47023])
        self.assertEqual([c.kwargs["confirm_ms"] for c in self.measure.paired.call_args_list], [4.0,4.0])
        self.assertEqual([c.args[3] for c in self.measure.paired.call_args_list], ["confirmation/baseline", "confirmation"])
        self.assertEqual(result["baseline_confirmation"]["measurement_status"], "CONFIRMED")
        self.assertEqual(result["selected_sha256"], self.winner.key.artifact.so_sha256)
        self.assertEqual(json.loads((self.root/"finalization/selection.json").read_text())["selected_schedule"], ["comp00.Parallelize(L0)"])

    def test_baseline_selected_requires_independent_confirmation_and_reports_identity(self):
        result = self.finalizer(selected=self.base, selected_schedule=[], selected_canonical="",
                                search_incumbent_speedup=1.0).run()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["final_confirmed_speedup"], 1.0)
        self.assertTrue(result["no_improvement"])
        self.assertEqual(self.measure.verify.call_count, 2)
        self.assertEqual(self.measure.paired.call_count, 2)

    def test_missing_or_changed_artifact_prevents_any_native_calls(self):
        self.winner.path.write_bytes(b"corrupt")
        result = self.finalizer().run()
        self.assertEqual(result["status"], "FAIL")
        self.assertIsNone(result["final_confirmed_speedup"])
        self.measure.verify.assert_not_called()
        self.measure.paired.assert_not_called()

    def test_post_confirmation_artifact_tamper_fails_closed(self):
        def paired(*args, **kwargs):
            result = self.paired(*args, **kwargs)
            if args[3] == "confirmation":
                self.winner.path.write_bytes(b"changed during timing")
            return result
        self.measure.paired.side_effect = paired
        result = self.finalizer().run()
        self.assertEqual(result["status"], "FAIL")
        self.assertIsNone(result["final_confirmed_speedup"])

    def test_non_elf_product_is_not_a_final_native_artifact(self):
        from dataclasses import replace
        self.winner.path.write_bytes(b"not an ELF")
        winner = Build(self.winner.path, replace(self.winner.key,
            artifact=ArtifactCacheKey(hashlib.sha256(self.winner.path.read_bytes()).hexdigest())),
            self.winner.evidence)
        result = self.finalizer(selected=winner).run()
        self.assertEqual(result["status"], "FAIL")
        self.measure.verify.assert_not_called()

    def test_invalid_or_wrong_seed_verification_cannot_be_confirmed(self):
        for record in (dict(status="INVALID"), dict(status="UNKNOWN"),
                       dict(status="VALID", seed=23, library_sha256=self.base.key.artifact.so_sha256)):
            with self.subTest(record=record):
                self.measure.verify.side_effect = None
                self.measure.verify.return_value = record
                result = self.finalizer(folder=self.root/str(len(list(self.root.iterdir())))).run()
                self.assertEqual(result["status"], "FAIL")
                self.assertIsNone(result["final_confirmed_speedup"])
        self.measure.paired.assert_not_called()

    def test_search_timing_profile_is_rejected_as_final_evidence(self):
        def paired(*args, **kwargs):
            result = self.paired(*args, **kwargs)
            result.update(tier="search", terminal_reason="fixed_search_median_of_3")
            return result
        self.measure.paired.side_effect = paired
        result = self.finalizer().run()
        self.assertEqual(result["status"], "FAIL")
        self.assertIsNone(result["final_confirmed_speedup"])

    def test_missing_raw_pair_or_wrong_binary_digest_fails_closed(self):
        for change in ("missing", "wrong_digest"):
            def paired(*args, **kwargs):
                result = self.paired(*args, **kwargs)
                raw = Path(result["raw_file"])
                rows = [json.loads(line) for line in raw.read_text().splitlines()]
                if change == "missing": rows.pop()
                else: rows[-1]["sha256"] = "0"*64
                raw.write_text("".join(json.dumps(row)+"\n" for row in rows))
                return result
            self.measure.paired.side_effect = paired
            result = self.finalizer(folder=self.root/change).run()
            self.assertEqual(result["status"], "FAIL")
            self.assertIsNone(result["final_confirmed_speedup"])

    def test_noisy_candidate_does_not_inherit_search_confirmation(self):
        self.measure.paired.side_effect = self.frozen_paired(speedup=1.0)
        result = self.finalizer().run()
        self.assertEqual(result["status"], "FAIL")
        self.assertIsNone(result["final_confirmed_speedup"])
        self.assertIn("noise band",result["error"])

    def frozen_paired(self, speedup=1.5):
        """Run actual frozen pairing/policy code, replacing only native timer reads."""
        from phase2_g.native_runner import REPO
        source = REPO.parent/"P0.5/evaluator/measure.py"
        tree = ast.parse(source.read_bytes())
        tree.body = [node for node in tree.body if isinstance(node,(ast.ClassDef,ast.FunctionDef))
                     and node.name in ("Measurement","policy","summarize")]
        namespace = dict(random=random,statistics=statistics,json=json,guard=lambda:None)
        exec(compile(tree,str(source),"exec"),namespace)
        measurement = namespace["Measurement"].__new__(namespace["Measurement"])
        measurement.seed = 23
        def read(arm,item,phase,block,pos):
            same = item[1] == self.base.key.artifact.so_sha256
            value = self.latency if arm == "baseline" or same else self.latency/speedup
            return dict(phase=phase,block=block,position=pos,arm=arm,ms=value,sha256=item[1])
        measurement.read = read
        return measurement.paired

    def test_real_frozen_paired_policy_is_accepted_without_search_profile_reuse(self):
        self.measure.paired.side_effect = self.frozen_paired()
        result = self.finalizer().run()
        self.assertEqual(result["status"],"PASS")
        self.assertEqual(result["final_confirmed_speedup"],1.5)

    def test_native_runtime_restores_selected_cache_elf_then_runs_real_finalizer(self):
        from phase2_g.native_runner import NativeRuntime
        from phase2_stage1a.cache import RunCache, Scope
        target = self.root/self.winner.key.artifact.so_sha256
        self.winner.path.rename(target)
        self.winner = Build(target,self.winner.key,self.winner.evidence)
        scope = Scope("run",23,"kernel","machine",self.winner.key.execution_contract_fingerprint)
        cache_path = self.root/"run-cache.json"
        cache = RunCache(scope,state_path=cache_path)
        schedule = ["comp00.Parallelize(L0)"]
        validated = dict(validation_status="VALID",validation_ref="search-validation",
                         measurement_key=self.winner.key.digest)
        measured = dict(validation_status="VALID",validation_ref="search-validation",
            measurement_status="CONFIRMED",measurement_ref="search-timing",noise_flagged=False,
            measurement_key=self.winner.key.digest,paired_blocks=[[4,2]]*3)
        cache.attempt("winner","root",schedule,lambda:self.winner,lambda build:validated,
                      lambda build,verified:measured)
        runtime = NativeRuntime.__new__(NativeRuntime)
        runtime.b = SimpleNamespace(run=self.root,artifact_dir=self.root,seed=23,measure=self.measure)
        runtime.scope = scope
        runtime.baseline = self.base,{},dict(latency_ms=self.latency)
        runtime.lock = self.root/"timing.lock"
        runtime.audit_evidence = Mock()
        state = SimpleNamespace(prefix=tuple(schedule),receipt=dict(canonical="P(0)"))
        node = SimpleNamespace(active_schedule=schedule,measurement_key=self.winner.key.digest)
        controller = SimpleNamespace(root="root",incumbent="winner",states={"winner":state},
            tree=SimpleNamespace(nodes={"winner":node}),cache_path=cache_path)
        with patch("phase2_g.native_runner.timing_lock",return_value=nullcontext()):
            result = runtime.finalize(controller)
        self.assertEqual(result["status"],"PASS",result)
        self.assertEqual(result["search_incumbent_speedup"],2.0)
        self.assertEqual(result["final_confirmed_speedup"],1.5)
        self.assertEqual(result["selected_schedule"],schedule)
        self.winner.path.unlink()
        with patch("phase2_g.native_runner.timing_lock",return_value=nullcontext()):
            failed = runtime.finalize(controller)
        self.assertEqual(failed["status"],"FAIL")
        self.assertIsNone(failed["final_confirmed_speedup"])
        self.assertEqual(self.measure.verify.call_count,2)

    def test_selection_record_tamper_during_confirmation_fails_closed(self):
        def paired(*args, **kwargs):
            result = self.paired(*args, **kwargs)
            (self.root/"finalization/selection.json").write_text("{}")
            return result
        self.measure.paired.side_effect = paired
        result = self.finalizer().run()
        self.assertEqual(result["status"],"FAIL")
        self.assertIsNone(result["final_confirmed_speedup"])

    def test_prior_baseline_evidence_tamper_before_final_publish_fails_closed(self):
        def paired(*args, **kwargs):
            result = self.paired(*args, **kwargs)
            if args[3] == "confirmation":
                (self.root/"finalization/baseline/times.jsonl").write_text("{}\n")
            return result
        self.measure.paired.side_effect = paired
        result = self.finalizer().run()
        self.assertEqual(result["status"],"FAIL")
        self.assertIsNone(result["final_confirmed_speedup"])

    def test_missing_artifact_is_not_rebuilt_by_finalizer(self):
        self.winner.path.unlink()
        result = self.finalizer().run()
        self.assertEqual(result["status"],"FAIL")
        self.measure.verify.assert_not_called()
        self.measure.paired.assert_not_called()

    def test_interrupted_confirmation_does_not_gain_a_fresh_timing_attempt(self):
        first = self.finalizer().run()
        (self.root/"finalization/result.json").unlink()
        second = self.finalizer().run()
        self.assertEqual(first["status"],"PASS")
        self.assertEqual(second["status"],"FAIL")
        self.assertIn("manual reconciliation",second["error"])
        self.assertEqual(self.measure.paired.call_count,2)

    def test_resuming_final_result_checks_evidence_without_measuring_again(self):
        first = self.finalizer().run()
        second = self.finalizer().run()
        self.assertEqual(second, first)
        self.assertEqual(self.measure.paired.call_count, 2)
        Path(first["selected_confirmation"]["measurement_ref"]).write_bytes(b"tampered")
        final = self.finalizer().run()
        self.assertEqual(final["status"], "FAIL")
        self.assertIsNone(final["final_confirmed_speedup"])

    def test_confirmation_uses_frozen_latency_tiers(self):
        for latency, tier, count in [(4.,"short",11), (100.,"middle",7), (1001.,"slow",5)]:
            self.latency = latency
            result = self.finalizer(folder=self.root/tier).run()
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["selected_confirmation"]["tier"], tier)
            self.assertEqual(result["selected_confirmation"]["blocks"], count)


if __name__ == "__main__":
    unittest.main()
