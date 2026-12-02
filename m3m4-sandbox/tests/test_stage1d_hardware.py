"""Replacement c9i.2xlarge topology; keep the original four timing cores."""
import json
from pathlib import Path
import subprocess

import pytest

from phase2_g.stage1d_environment import check_hardware
from phase2_g.stage1d_manifest import make_manifest


def hardware_fixture():
    return dict(cpu_models=["Intel(R) Xeon(R) 6982P-C"], arch="x86_64",
                driver_affinity=[1, 3, 5, 7], online_cpus=list(range(8)),
                physical_cores={str(i): [0, i // 2] for i in range(8)},
                flags=["avx", "sse4_1"], l3_bytes=504 * 1024 * 1024,
                caches=[dict(cpu=i, level=level, type=kind, size=size, line_bytes=64,
                             shared=f"{i // 2 * 2}-{i // 2 * 2 + 1}" if level < 3 else "0-7")
                        for i in range(8) for level, kind, size in
                        ((1, "Data", "48K"), (1, "Instruction", "64K"),
                         (2, "Unified", "2048K"), (3, "Unified", "516096K"))])


def test_replacement_8_vcpu_topology_keeps_original_timing_smt_contract():
    result = check_hardware(hardware_fixture(), {})
    assert result["timing_cpus"] == [4, 2, 6, 0]
    assert result["control_cpus"] == [1, 3, 5, 7]
    assert result["primary_cpu"] == 4
    assert result["hardware_contract_change"]["previous_online_vcpus"] == 16
    assert result["hardware_contract_change"]["current_online_vcpus"] == 8
    assert result["hardware_contract_change"]["previous_physical_cores"] == 8
    assert result["hardware_contract_change"]["current_physical_cores"] == 4


@pytest.mark.parametrize("change", ["old16", "core_count", "smt", "affinity", "l3", "cache", "line", "missing_cache"])
def test_topology_cache_and_affinity_mismatch_still_fail_closed(change):
    actual = hardware_fixture()
    if change == "old16":
        actual["online_cpus"] = list(range(16))
    elif change == "core_count":
        actual["physical_cores"]["7"] = [0, 8]
    elif change == "smt":
        actual["physical_cores"]["1"] = [0, 1]
    elif change == "affinity":
        actual["driver_affinity"] = [0, 2, 4, 6]
    elif change == "l3":
        actual["l3_bytes"] = 60 * 1024 * 1024
    elif change == "cache":
        actual["caches"][0]["size"] = "32K"
    elif change == "line":
        actual["caches"][0]["line_bytes"] = 128
    else:
        actual["caches"].pop()
    with pytest.raises(ValueError):
        check_hardware(actual, {})


def test_hardware_manifest_update_preserves_every_run_and_budget():
    repo = Path(__file__).resolve().parents[2]
    previous = json.loads(subprocess.check_output([
        "git", "show", "ddc23c38a0361536f1dea7031ca693a91bd1d2c9:m3m4-sandbox/stage2a_manifest.frozen.json"], cwd=repo))
    current = make_manifest()
    contract = current["expected_hardware"]
    assert contract["online_vcpus"] == 8 and contract["physical_cores"] == 4
    assert contract["nominal_memory_gib"] == 16
    assert contract["approved_instance_id"] == "i-bp1bcmvhtl3o3o39rrao"
    assert contract["threads_per_core"] == 2 and contract["cache_line_bytes"] == 64
    assert contract["timing_cpus"] == [4, 2, 6, 0] and contract["control_cpus"] == [1, 3, 5, 7]
    assert current["hardware_contract_change"]["previous_manifest_sha256"] == previous["sha256"]
    assert current["runs"] == previous["runs"]
    for key in previous.keys() - {"sha256", "version", "expected_hardware", "hardware_contract_change"}:
        assert current[key] == previous[key]
