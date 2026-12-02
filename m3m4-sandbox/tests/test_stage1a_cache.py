"""Run-cache receipts and physical accounting, with byte fixtures only."""
import hashlib
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from m3_search.keys import ArtifactCacheKey, KernelCodeKey, MeasurementCacheKey
from phase2_stage1a.cache import Build, BuildFailure, RunCache, Scope


class CacheTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "fixture"
        self.path.write_bytes(b"fixture")
        artifact = ArtifactCacheKey(hashlib.sha256(b"fixture").hexdigest())
        kernel = KernelCodeKey("main", "2"*64, "3"*64, "4"*64, "x86", "abi")
        self.key = MeasurementCacheKey(artifact, kernel, "w", "s", (5,), "io", "cc", "ll",
            "hal", "tir", ("-O2",), "tgt", "exec", 1, (0,), "protocol", "base", "verify")
        self.scope = Scope("run", 11, "op", "machine", self.key.execution_contract_fingerprint)
        self.cache = RunCache(self.scope)
        self.valid = dict(validation_status="VALID", validation_ref="verify.json")
        self.confirmed = dict(measurement_status="CONFIRMED", noise_flagged=False,
                              measurement_ref="times", paired_blocks=[[4, 3]]*3)
        self.noisy = dict(self.confirmed, measurement_status="UNCONFIRMED", noise_flagged=True)
        self.calls = dict(B=0, V=0, E=0)
        self.art = Build(self.path, self.key)

    def run_one(self, source, dsl, *, parent="root", validation=None, measurement=None):
        def build():
            self.calls["B"] += 1
            self.path.write_bytes(b"fixture")
            return self.art

        def verify(artifact):
            self.calls["V"] += 1
            return self.valid if validation is None else validation

        def measure(artifact, verified):
            self.calls["E"] += 1
            return self.confirmed if measurement is None else measurement

        return self.cache.attempt(source, parent, [dsl], build, verify, measure)

    def test_exact_and_alias_retain_current_parent_and_first_receipts(self):
        a = self.run_one("a", {"op":"tile", "n":4})
        b = self.run_one("b", {"n":4, "op":"tile"}, parent="b-parent")
        c = self.run_one("c", {"op":"tile", "n":8})
        self.assertEqual(b.parent, "b-parent")
        self.assertEqual(b.cache_source, dict(L1="a", L2="a", L3="a"))
        self.assertEqual(c.cache_source["L1"], None)
        self.assertEqual(c.cache_source["L3"], "a")
        self.assertEqual(a.ledger_delta, dict(B=1,V=1,E=1))
        self.assertEqual(b.ledger_delta, dict(B=0,V=0,E=0))
        self.assertEqual(c.ledger_delta, dict(B=1,V=0,E=0))
        self.assertEqual(self.calls, dict(B=2,V=1,E=1))
        b.measurement["paired_blocks"].clear()
        self.assertEqual(len(self.run_one("d", "alias").measurement["paired_blocks"]), 3)

    def test_missing_or_changed_artifact_forces_new_build(self):
        self.run_one("a", "x")
        self.path.unlink()
        self.assertEqual(self.run_one("b", "x").ledger_delta["B"], 1)
        self.path.write_bytes(b"corrupt")
        self.assertEqual(self.run_one("c", "x").ledger_delta["B"], 1)

    def test_bad_fresh_build_never_validates(self):
        self.path.write_bytes(b"bad")
        result = self.cache.attempt("a","root",["x"],lambda:self.art,None,None)
        self.assertEqual(result.ledger_delta, dict(B=1,V=0,E=0))
        self.assertEqual(self.run_one("b", "x").ledger_delta, dict(B=1,V=1,E=1))

    def test_single_retry_shared_across_nodes_and_no_cherry_picking(self):
        first = self.run_one("a", "x", measurement=self.noisy)
        retry = self.run_one("b", "y", measurement=self.noisy)
        c = self.run_one("c", "z")
        self.assertEqual(first.noisy_sources, ("a",))
        self.assertEqual(retry.noisy_sources, ("a", "b"))
        self.assertEqual(c.measurement_status, "UNCONFIRMED")
        self.assertIsNone(c.measurement)
        self.assertEqual(c.status, "NOISY_RETRY_EXHAUSTED")
        self.assertEqual(self.calls, dict(B=3,V=1,E=2))

    def test_baseline_noisy_then_confirmed(self):
        self.cache.seed("baseline", self.art, self.valid, self.noisy)
        a = self.run_one("a","x")
        b = self.run_one("b","y")
        self.assertEqual(a.ledger_delta, dict(B=1,V=0,E=1))
        self.assertEqual(b.cache_source["L3"], "a")
        self.assertEqual(b.ledger_delta, dict(B=1,V=0,E=0))

    def test_deterministic_and_transient_verification(self):
        bad = dict(validation_status="INVALID",deterministic=True,validation_ref="mismatch")
        self.run_one("a","x",validation={"validation_status":"TIMEOUT"})
        self.run_one("b","x",validation=bad)
        c = self.run_one("c","alias")
        self.assertEqual(c.validation,bad)
        self.assertIsNone(c.measurement)
        self.assertEqual(self.calls,dict(B=2,V=2,E=0))

    def test_same_dsl_in_other_run_requires_fresh_operations(self):
        self.run_one("a","x")
        for field, value in (("operator","other"),("seed",23),("machine","other"),
                             ("run","other")):
            self.cache = RunCache(replace(self.scope, **{field:value}))
            self.assertEqual(self.run_one(field,"x").ledger_delta,dict(B=1,V=1,E=1))

    def test_full_kernel_and_verification_contract_block_validation_hits(self):
        self.run_one("a","x")
        self.art = Build(self.path,replace(self.key,kernel=replace(self.key.kernel,symbol="other")))
        self.assertEqual(self.run_one("b","y").ledger_delta,dict(B=1,V=1,E=1))

    def test_mismatched_execution_fingerprint_rejected_before_verification(self):
        for field in ("measurement_protocol", "verification_contract", "io_contract"):
            self.art = Build(self.path,replace(self.key,**{field:"other"}))
            with self.assertRaisesRegex(ValueError,"contract"):
                self.run_one(field,field)
        self.assertEqual(self.calls,dict(B=3,V=0,E=0))
        with self.assertRaisesRegex(ValueError,"contract"):
            self.cache.seed("baseline", self.art, self.valid, self.confirmed)

    def test_bound_evidence_is_snapshot(self):
        self.art = Build(self.path,self.key,evidence={"bound":["tile"]})
        first = self.run_one("a","x")
        first.build.evidence["bound"].clear()
        self.art.evidence["bound"].clear()
        self.assertEqual(self.run_one("b","x").build.evidence,{"bound":["tile"]})

    def test_failed_bind_and_compile_not_cached(self):
        for status,charged in (("BIND_FAILED",False),("COMPILE_FAILED",True)):
            out = self.cache.attempt(status,"parent",["x"],lambda:BuildFailure(status,charged),None,None)
            self.assertEqual(out.ledger_delta,dict(B=int(charged),V=0,E=0))
        self.assertEqual(self.run_one("s","x").ledger_delta,dict(B=1,V=1,E=1))

    def test_concurrent_aliases_pay_one_verification_and_measurement(self):
        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(lambda i:self.run_one(str(i),"x"),range(8)))
        self.assertEqual(self.calls,dict(B=1,V=1,E=1))


    def test_failed_measurement_is_retryable_without_rebuild_or_revalidation(self):
        error = dict(measurement_status="TIMEOUT")
        self.run_one("a","x",measurement=error)
        self.assertEqual(self.run_one("b","x").ledger_delta, dict(B=0,V=0,E=1))
        self.assertEqual(self.run_one("c","x").cache_source["L3"],"b")

    def test_receipts_cannot_override_a_conflicting_verification_result(self):
        conflict = dict(self.confirmed,validation_status="INVALID")
        self.assertNotEqual(self.run_one("a","x",measurement=conflict).status,"CONFIRMED")
        self.assertEqual(self.run_one("b","x").ledger_delta["E"],1)

    def test_false_confirmation_with_incomplete_blocks_cannot_produce_confirmed_outcome(self):
        malformed = dict(self.confirmed,paired_blocks=[[1,2]])
        self.assertNotEqual(self.run_one("a","x",measurement=malformed).status,"CONFIRMED")
        self.assertEqual(self.run_one("b","x").ledger_delta["E"],1)

    def test_combined_validation_and_measurement_include_original_independent_proof(self):
        self.run_one("a","x",measurement=self.noisy)
        a = self.run_one("b","x")
        self.assertEqual(a.measurement["validation_ref"],self.valid["validation_ref"])
        self.assertEqual(self.run_one("c","x").cache_source["L3"],"b")

    def test_valid_without_reference_cannot_authorize_execution(self):
        result = self.run_one("a","x",validation={"validation_status":"VALID"})
        self.assertIsNone(result.measurement)
        self.assertNotEqual(result.status,"VALID")
        self.assertEqual(self.run_one("b","x").ledger_delta,dict(B=0,V=1,E=1))

    def test_noise_masked_as_confirmed_never_enters_confirmed_store(self):
        mistaken = dict(self.confirmed,noise_flagged=True)
        for source in ("a","b"):
            out = self.run_one(source,source,measurement=mistaken)
            self.assertNotEqual(out.status, "CONFIRMED")
        self.assertEqual(self.run_one("c","x").status,"NOISY_RETRY_EXHAUSTED")

    def test_resume_noise_caps_and_source_chain_including_exception(self):
        checkpoint = self.path.with_suffix(".json")
        self.cache = RunCache(self.scope,state_path=checkpoint)
        self.run_one("first","x",measurement=self.noisy)
        self.cache = RunCache(self.scope,state_path=checkpoint)
        def fail(*args):
            raise TimeoutError("worker stopped")
        with self.assertRaises(TimeoutError):
            self.cache.attempt("retry","node",["x"],None,None,fail)
        self.cache = RunCache(self.scope,state_path=checkpoint)
        out = self.run_one("third","x")
        self.assertIsNone(out.measurement)
        self.assertEqual(out.ledger_delta,dict(B=0,V=0,E=0))
        self.assertEqual(out.noisy_sources,("first","retry"))
        self.assertEqual(out.status,"NOISY_RETRY_EXHAUSTED")

    def test_resume_full_receipts_and_reject_corrupt_or_foreign_checkpoint(self):
        checkpoint = self.path.with_suffix(".json")
        self.cache = RunCache(self.scope,state_path=checkpoint)
        self.run_one("a","x")
        with self.assertRaises(ValueError):
            RunCache(replace(self.scope,seed=29),state_path=checkpoint)
        self.cache = RunCache(self.scope,state_path=checkpoint)
        self.assertEqual(self.run_one("b","x").cache_source,dict(L1="a",L2="a",L3="a"))
        checkpoint.write_bytes(b"incomplete")
        with self.assertRaises(ValueError):
            RunCache(self.scope,state_path=checkpoint)

    def test_measurement_receipt_with_wrong_provenance_cannot_authorize_reuse(self):
        for field in ("validation_ref","measurement_key","so_sha256"):
            measured = dict(self.confirmed,**{field:"wrong"})
            self.assertNotEqual(self.run_one(field,"x",measurement=measured).status,"CONFIRMED")
        self.assertEqual(self.run_one("good","x").ledger_delta["E"],1)

    def test_conflicting_validation_digest_never_authorizes_measurement(self):
        malformed = dict(self.valid,library_sha256="a"*64)
        out = self.run_one("a","x",validation=malformed)
        self.assertEqual(out.ledger_delta,dict(B=1,V=1,E=0))
        self.assertEqual(self.run_one("b","x").ledger_delta,dict(B=0,V=1,E=1))

    def test_verifier_cannot_replace_artifact_under_cached_identity(self):
        def bad_verify(build):
            build.path.write_bytes(b"replaced during verification")
            return self.valid
        out = self.cache.attempt("a","root",["x"],lambda:self.art,bad_verify,None)
        self.assertEqual(out.status,"ARTIFACT_UNAVAILABLE")
        self.assertEqual(out.ledger_delta,dict(B=1,V=1,E=0))
        self.assertEqual(self.run_one("b","x").ledger_delta,dict(B=1,V=1,E=1))

    def test_measurement_cannot_replace_artifact_under_cached_identity(self):
        def bad_measure(build, validation):
            build.path.write_bytes(b"replaced during measurement")
            return self.confirmed
        out = self.cache.attempt("a","root",["x"],lambda:self.art,lambda _:self.valid,bad_measure)
        self.assertEqual(out.status,"ARTIFACT_UNAVAILABLE")
        self.assertIsNone(out.measurement)
        self.assertEqual(self.run_one("b","x").ledger_delta,dict(B=1,V=0,E=1))

    def test_seed_replay_is_idempotent_but_rejects_conflicting_history(self):
        self.cache.seed("root", self.art, self.valid, self.noisy)
        self.cache.seed("root", self.art, self.valid, self.noisy)
        with self.assertRaises(ValueError):
            self.cache.seed("root", self.art, self.valid, self.confirmed)
        self.run_one("a", "x", measurement=self.noisy)
        self.assertEqual(self.run_one("b","x").noisy_sources,("root","a"))

    def test_two_live_instances_share_one_durable_retry(self):
        path = self.path.with_suffix(".json")
        self.cache = RunCache(self.scope,state_path=path)
        other = RunCache(self.scope,state_path=path)
        self.run_one("first","x",measurement=self.noisy)
        self.cache = other
        self.run_one("retry","y",measurement=self.noisy)
        self.assertEqual(self.run_one("stop","x").ledger_delta,dict(B=0,V=0,E=0))
