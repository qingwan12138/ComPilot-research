"""Qualified child self-credit, shared by live search and frozen-frontier replay."""
from m3_search.keys import MeasurementCacheKey
from m3_search.selector import paired_reward


def verified_keys(cache):
    keys = (MeasurementCacheKey.from_dict(row["key"]) for row in cache["verified"])
    return {key.digest: key for key in keys}


def credit_self(node, keys, contract, min_blocks):
    key = keys.get(node.measurement_key) if keys is not None else None
    if (node.parent_id is None or key is None or key.digest != node.measurement_key
            or key.artifact.digest != node.artifact_key
            or key.execution_contract_fingerprint != contract
            or node.execution_contract_fingerprint != contract):
        return
    receipt = {name: getattr(node, name) for name in (
        "validation_status", "measurement_status", "validation_ref", "measurement_ref",
        "noise_flagged", "paired_blocks")}
    reward = paired_reward(receipt, min_blocks)
    if reward is not None and reward == node.reward:
        node.Q_stats.setdefault(key.digest, reward)
