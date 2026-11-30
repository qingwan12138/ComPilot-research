"""Identity and editing invariants across every measurement-contract field."""
import hashlib
import json
from dataclasses import asdict, replace

import pytest

from m3_search.cache import ArtifactMemo
from m3_search.diff_step import diff_step
from m3_search.keys import ArtifactCacheKey, BoundAction, KernelCodeKey, MeasurementCacheKey, make_skeleton


def contract() -> MeasurementCacheKey:
    return MeasurementCacheKey(ArtifactCacheKey("1"*64), KernelCodeKey("main", "2"*64, "3"*64, "4"*64, "EM_X86_64", "sysv"),
                               "program", "source", (8, 9), "io", "compiler", "llvm", "halide", "tiralib",
                               ("-O3",), "target", "execution", 2, (3, 5), "protocol", "baseline", "verification")


def test_wire_schema_versions():
    measurement = contract()
    skeleton = make_skeleton("w", "src", (1,), ("C",), ("i",), ())
    for key, version in [(skeleton, "v1.0"), (measurement.kernel, "v0.9"),
                         (measurement.artifact, "v0.9"), (measurement, "v0.9")]:
        wire = json.dumps([type(key).__name__, version, asdict(key)],
                          sort_keys=True, separators=(",", ":")).encode()
        assert key.digest == hashlib.sha256(wire).hexdigest()


@pytest.mark.parametrize("field,changed", [
    ("artifact", ArtifactCacheKey("5"*64)), ("kernel", replace(contract().kernel, scope_sha256="6"*64)),
    ("workload","x"), ("source","x"), ("shape",(9,8)), ("io_contract","x"), ("compiler","x"),
    ("llvm","x"), ("halide","x"), ("tiralib","x"), ("compile_options",("-O2",)), ("target_profile","x"),
    ("execution_profile","x"), ("threads",1), ("cpu_affinity",(3,4)), ("measurement_protocol","x"),
    ("paired_baseline","x"), ("verification_contract","x"),
])
def test_every_contract_field_blocks_reuse(field: str, changed: object) -> None:
    key = contract()
    data = dict(validation_status="VALID",measurement_status="CONFIRMED",validation_ref="v",
                measurement_ref="m",noise_flagged=False,paired_blocks=[[9,8]]*3)
    memo = ArtifactMemo()
    memo.remember(key, "result-7", data)
    memo = ArtifactMemo.from_dict(memo.to_dict())
    assert memo.lookup(key).source == "result-7"
    assert memo.lookup(replace(key, **{field:changed})) is None


def test_unconfirmed_missing_or_invalid_receipts_do_not_cache() -> None:
    memo = ArtifactMemo()
    key = contract()
    assert MeasurementCacheKey.from_dict(asdict(key)) == key
    data = dict(validation_status="VALID",measurement_status="CONFIRMED",validation_ref="v",
                measurement_ref="m",noise_flagged=False,paired_blocks=[[2,1]]*3)
    for patch in ({"measurement_status":"UNCONFIRMED"},{"validation_ref":""},{"paired_blocks":[[0,1]]}):
        with pytest.raises(ValueError):
            memo.remember(key,"a",dict(data, **patch))
    assert memo.lookup(key) is None


def test_conservative_skeletons_and_parameters() -> None:
    def key(*actions: BoundAction):
        return make_skeleton("w","source",(8,9),("a","b"),("i","j"),actions)
    a=BoundAction("Parallelize",("a","b"),("i",),"outer")
    r=BoundAction("Reverse",("a","b"),("j",),"outer")
    tile=BoundAction("Tile2D",("a",),("i","j"),"inner",(8,16))
    skew=BoundAction("Skew",("a",),("i","j"),"inner",(1,2))
    assert key(a,a) == key(a)
    assert key(a,replace(a,computations=("b","a"))) != key(a)
    fuse = BoundAction("Fuse", ("a","b"), ("i",), "outer")
    assert key(fuse) != key(replace(fuse, computations=("b","a")))
    assert key(a,r,a) != key(a,r)
    assert key(a,replace(a,scope="other")) != key(a)
    assert key(tile) == key(replace(tile,params=(4,8)))
    assert key(skew) != key(replace(skew,params=(2,1)))
    with pytest.raises(ValueError):
        key(replace(skew,params=()))
    with pytest.raises(ValueError):
        replace(a,iterators=("L0",))


@pytest.mark.parametrize("parent,new,kind", [
    ([],["c.Reverse(L0)"],"ADD"),
    (["c.Reverse(L0)"],[],"DELETE"),
    (["c.Tile2D(L0,L1,8,8)"],["c.Tile2D(L0,L1,4,16)"],"PARAMETERS"),
    (["c.Tile2D(L0,L1,8,8)"],["c.Tile2D(L1,L2,8,8)"],"REPLACE"),
    (["c.Reverse(L0)"],["c.Reverse( L0 )"],"NO_CHANGE"),
    (["c.Reverse(L0)","c.Unroll(L1,2)"],["c.Unroll(L1,2)","c.Reverse(L0)"],"NON_SINGLE_STEP_PROPOSAL"),
])
def test_full_schedule_edits(parent: list[str], new: list[str], kind: str) -> None:
    assert diff_step(parent,new).kind == kind


def test_kernel_only_reuse_projects_intrinsic_facts() -> None:
    memo = ArtifactMemo()
    key = contract()
    memo.static_put(key.kernel, {"YMM": 3, "YMM_DELTA": 99, "SO_SHA256": "0"*64,
                                 "validation_status": "VALID", "paired_speedup": 8})
    assert memo.static_get(key.kernel) == {"YMM": 3}
    assert memo.lookup(key) is None


def test_static_cache_separates_symbols_within_an_elf_and_drops_unscoped_legacy():
    from m3_search.cache import ArtifactMemo, ArtifactSymbolKey
    memo = ArtifactMemo()
    left, right = [ArtifactSymbolKey("a" * 64, symbol) for symbol in ("compute", "reduce")]
    memo.static_put(left, {"YMM": 2})
    assert memo.static_get(right) is None
    memo.static_put(right, {"YMM": 7})
    saved = memo.to_dict()
    saved["static"].append({"key": {"so_sha256": "a" * 64}, "evidence": {"YMM": 15}})
    restored = ArtifactMemo.from_dict(saved)
    assert restored.static_get(left) == {"YMM": 2}
    assert restored.static_get(right) == {"YMM": 7}
    assert len(restored.to_dict()["static"]) == 2
