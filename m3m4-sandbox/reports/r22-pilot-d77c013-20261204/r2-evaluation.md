# R2 统一评价汇总

证据模式：**real**；状态：COMPLETE。
性能来自独立 Finalizer；@30 为冻结双上限终点。三种子仅报告中位数和 Best-of-3。

| 臂 | 算子 | 中位数 @30 | Best-of-3@30 | 已确认/预注册 |
|---|---|---:|---:|---:|
| A | gemm | 1.30985 | 1.32434 | 3/3 |
| A | 3mm | 3.61706 | 3.61749 | 3/3 |
| A | 跨算子几何均值 | 2.17665 | 2.18878 | — |
| B | gemm | 2.64931 | 2.8566 | 3/3 |
| B | 3mm | 3.60233 | 3.60494 | 3/3 |
| B | 跨算子几何均值 | 3.08929 | 3.20903 | — |
| C | gemm | 1.33714 | 1.68114 | 3/3 |
| C | 3mm | 3.54755 | 3.6233 | 3/3 |
| C | 跨算子几何均值 | 2.17797 | 2.46805 | — |
| D | gemm | 2.58312 | 2.6184 | 3/3 |
| D | 3mm | 3.61518 | 3.62565 | 3/3 |
| D | 跨算子几何均值 | 3.05589 | 3.08113 | — |

| 相对提升 | 中位数口径 | Best-of-3口径 |
|---|---:|---:|
| C/B | 0.705007 | 0.769094 |
| C/A | 1.00061 | 1.12759 |
| C/D | 0.712713 | 0.801019 |

## 实际搜索开销（失败/重复均包含）

| 臂 | 尝试/去重调度/HTTP | Token | G3/原生调用/前缀步数 | B/V/E | 认证秒/搜索墙钟秒 |
|---|---|---:|---|---|---|
| A | 89/UNKNOWN/103 | 264505 | 0/1878/173 | 31/23/28 | 190.637/437.427 |
| B | 76/UNKNOWN/113 | 322680 | 51/1815/220 | 33/33/33 | 51.747/235.229 |
| C | 83/UNKNOWN/104 | 300614 | 63/1924/229 | 41/41/41 | 56.0761/239.041 |
| D | 24/24/0 | 0 | 24/390/45 | 24/24/24 | 9.70634/45.6323 |

## 辅助诊断

| 臂 | 原生合法率（已检查） | 认证率（全部候选） | 原生合法性未知数 |
|---|---:|---:|---:|
| A | 0.928571 | 0.58427 | 33 |
| B | 0.875 | 0.460526 | 36 |
| C | 0.857143 | 0.506024 | 34 |
| D | 1 | 1 | 0 |

## 历史最大值（辅助，非同机可比结论）

未提供历史参照；不推测。

预算曲线在 JSON 中分列 `distinct_schedules`、`http_requests`；另列收费轴 `candidate_attempts`。
D 的 HTTP 曲线为 null。每条曲线包含 0–30 点、实际观测/终止后保持标记；中断未知尾部为 null。
曲线只使用当时搜索 CONFIRMED+VALID 的结果，不使用未来终验数据。缺失终验不补成 1×，不剔除失败 seed。
本报告不生成置信区间或显著性结论；D 的三个 seed 是确定性策略的测量重复。

## Smoke UNKNOWN + 补充功能验收 PASS（组合放行审计）

```json
{
  "admission": "original_UNKNOWN_plus_functional_PASS",
  "normalized_sha256": "944fc4981d6e64096e5eb590f8728d29da9e3ad9312890926a82221632ab14bd",
  "original_status": "UNKNOWN",
  "pilot_commit": "d77c013f4d8e69b1530ba4f210f6eb16a3cc57be",
  "smoke_commit": "3663bcd92400a893566cbe38c33d6c5ffaae8941",
  "smoke_gate_sha256": "aabfeb43d7cafde201573594830df52a2daaa6ed9eba592ad3fc630801824206",
  "supplement": {
    "commit": "d77c013f4d8e69b1530ba4f210f6eb16a3cc57be",
    "path": "supplement-gate.json",
    "sha256": "7915605fcbd14940f206170df1618b6a42125ad96f70f3af4c1fa86328c07e26",
    "status": "PASS"
  },
  "waived_coverage_fields": [
    "native_coverage",
    "p_expansion_coverage"
  ],
  "waiver_reason": "Human authorized R2.2 after original Smoke UNKNOWN plus d77c013 GEMM A/C zero-HTTP native functional PASS; original evidence retained."
}
```
