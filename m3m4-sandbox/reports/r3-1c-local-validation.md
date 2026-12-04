# R3.1C.1 最小 ROOT 访问元数据接线补丁

基于 724a260 的方案 B：新增只读 RootAccess，复用 R3.0C structure；仅接线 ROOT，不改 P v2、状态阈值、基础 Prompt 或 Sentinel 配置。18 项新测试；全部 R3 回归 291 passed / 1 skipped，重点接线测试 85 passed；隔离检查与 R2.2 1928/1928 归档完整性 PASS。
本轮仅本地离线。所有模拟轨迹是 Mock/file-backed doubles，不是原生性能证据；未连接云机、调用模型或执行原生编译/测速。

## 本地门控

| 门控 | 实现与验证范围 |
|---|---|
| C1 | 每次请求基于当前认证 State 重建 CSE；所有在线状态 native NOT_PROBED / tested=0；静态 G2 条件独立复算。 |
| C2 | wire state_version 使用 serial；完整 program/state/certificate 身份绑定历史证据；同树 Parallelize 不继承 ROOT 探测。 |
| C3 | B/C 共用 Session 与 Foundations；最终 wire 再净化；关闭 CSE 保留原请求格式。 |
| C4 | baseline 实际 1T/primary 与 candidate 实际 1T或4T 分离；configured_threads 与允许亲和集合另按冻结契约核验。 |
| C5 | verifier seed/input_mode 锁定；完整 cohort_outcomes 保留中间 UNCONFIRMED；正常噪声不终止或推进。 |
| C6 | POST/candidate/编译预登记，V/E 在原生调用前登记；JSONL flush+fsync；异常保留既有成本。 |
| C7 | PASS；真实 tokenizer 计数，逐项核验输入 + 512 ≤ 8192。 |
| C10 | 默认只打印计划；执行须 Linux、干净提交、新目录/模型回执与预检；Sentinel 后人工验收，禁止自动续跑。 |

## 真实模型 tokenizer 统计

模型 `Qwen/Qwen2.5-Coder-7B-Instruct`；revision `c03e6d358207e414f1eca0bb1891e29f1db0e242`。本地模式严格 local_files_only，四文件指纹见 JSON。完整请求采用冻结 make_messages 与真实 program.json；仅经授权预先下载四个 tokenizer 文件，计数阶段完全离线，不加载权重或执行推理。

| 算子 | 基础请求 | CSE 增量 | 完整首轮 | Compact | 模拟1/3/5轮增长 | 预留512后最小余量 | 状态 |
|---|---:|---:|---:|---:|---|---:|---|
| gemm | 2088 | 1170 | 3258 | 1161 | 3317/3457/3597 | 4083 | PASS |
| 3mm | 2849 | 1834 | 4683 | 1825 | 4742/4882/5022 | 2658 | PASS |
| atax | 2196 | 1238 | 3434 | 1229 | 3493/3633/3773 | 3907 | PASS |
| covariance | 2842 | 1896 | 4738 | 1887 | 4797/4937/5077 | 2603 | PASS |
| jacobi-2d | 2274 | 1309 | 3583 | 1300 | 3642/3782/3922 | 3758 | PASS |
| fdtd-2d | 2651 | 1677 | 4328 | 1668 | 4387/4527/4667 | 3013 | PASS |
| seidel-2d | 2076 | 1110 | 3186 | 1101 | 3245/3385/3525 | 4155 | PASS |
| cholesky | 2318 | 1406 | 3724 | 1397 | 3783/3923/4063 | 3617 | PASS |

800–1500 仍为 Compact 软目标，不截断。表中 CSE 增量是开启/关闭完整请求之差，Compact 列是独立规范 JSON 的 tokenizer 编码长度，两者口径不同。余量按首轮及模拟1/3/5轮最大输入再预留512计算；只保证表列场景，不保证任意真实后续轨迹。模拟仍使用 ROOT 树，只增长反馈与保留状态，未伪称真实变换后请求。线上每次实际发送前继续执行8192窗口硬检查。
真实 tokenizer 实现与包版本：`Qwen2TokenizerFast`，`{"jinja2": "3.1.6", "tokenizers": "0.22.2", "transformers": "4.57.6"}`。本次复用此前已核验的 tokenizer.json、tokenizer_config.json、vocab.json、merges.txt 缓存，均位于仓库外；逐文件下载源、大小与实算 SHA-256 见 JSON files_verified。无权重下载、无模型运行时。

## 动态多步接线示例（Mock）

`S0(depth0) → 同父 Tile2D 四候选 S1/S2/S3/S4 → S2(depth1)胜出 → Interchange S5(depth2) → Parallelize S6 后探索深度耗尽回退 S2 → 显式选择 S5 + Reverse → S7(depth3)`。
每轮协议编号分别为 0、2、5、2、7；不把深度 1/2/3 写入 wire。测试核验同父隔离、退款为零、incumbent 门限与保留状态重选。所有模拟时间仅服务状态机测试，不是实验结果。
动态 CSE 使用当前 State 的树/owner/alias/bound。静态结构通过不等于原生合法；未匹配完整证书的访问元数据保持 UNKNOWN。Compact 展示参数状态数量、访问表达式（只有存在绑定证据时）与 L0/L1 条件；完整目标保留 Detailed。

## 在线访问元数据接线核查

补丁结论：在线 NativeBackend 从当前 run 的 program.json、ROOT 证书与原生来源回执捕获只读快照，校验实际源文件 SHA-256、完整执行程序身份、ROOT 证书及 live annotations/ids/renamed_loops/nest/tree。直接复用 R3.0C structure 提取访问字段，不调用任何原生探测。身份不一致则记录 UNKNOWN 诊断并拒绝注入。
Session 在完全匹配的 ROOT 注入 access-only record；Compact 与 Detailed 均来自同一 CSE。非 ROOT（含同树 Parallelize）保持 UNKNOWN，不误称新循环坐标映射。依赖仍 UNKNOWN、原生可行性仍 NOT_PROBED/tested=0；CSE 关闭不触发此记录注入。下表为补丁后重新生成，原始 program.json 注释文本仍保留于基础请求。

## 分批执行方案（本轮未执行）

冻结新 seed=101，MEDIUM，单模型 p0-qwen；继承 R2 8192 上下文、512 输出预算、temperature=1、top_p=1。每算子 6 HTTP / 12 candidate，任一耗尽停止。
Sentinel：gemm + covariance，24 candidates / 12 HTTP；人工确认后 remaining：其余6开发算子，72 / 36；总上限96 / 48。无留出集。
默认离线：`python -B m3m4-sandbox/scripts/run_r3_1c.py --stage sentinel`。
未来上机命令（须另行批准）：
```sh
taskset -c 1,3,5,7 python -B m3m4-sandbox/scripts/run_r3_1c.py --stage sentinel --execute --out <fresh-external-dir> --snapshot <frozen-snapshot> --pilot <frozen-pilot> --tokenizer <verified-local-tokenizer> --gpu-receipt <fresh-receipt> --receipt-nonce <fresh-nonce> --reference-environment <accepted-environment>
# 人工审核 Sentinel PASS 后，使用全新目录并添加：
# --stage remaining --sentinel-reviewed --sentinel-gate <sentinel-dir>/r3-1c-gate.json
```
预检复用冻结 GEMM/3mm 1T/4T 噪声控制，计划300次计时，包括 Sentinel 前的 3mm 环境控制。它不是第二批在线 run，不发 LLM、不耗在线候选预算。PREFLIGHT_STARTED 先落盘，物理成本独立保留于原始噪声回执，缺失成本标 UNKNOWN。
任何预检、证据或 Finalizer 失败立即停止并保留产物；无选择性重跑，覆盖不足 UNKNOWN 也不自动推进。原生入口尚未实机验收，须 Review 后进行 Sentinel。

## R3.2 公平性登记

当前在线一律 NOT_PROBED，不注入历史原生预探测；正式 B/C 消融前仍须冻结历史预探测成本归属，或保持零额外预探测口径。

## 冻结与回归

此前 R3.1C.1 全量本地 pytest：1031 passed / 5 skipped / 190 subtests；本次 tokenizer 收尾仅复跑受影响测试，67 passed（含新增6项窗口边界测试），未声称重跑全量。隔离检查、R3.0A 1928/1928文件回归、R3.1A 8开发算子回归及历史 e217780 的 R3.1B --check 均 PASS。
冻结 R2、P v2、状态阈值与基础 Prompt 对 e217780 零差异。原 R3.1B 报告保持不动，其逐字节回归在 e217780 独立 checkout 执行；本阶段使用本脚本 --check。
归档 SHA-256 `a347cd08063575cc4ef1d665617ab693b68ff591c3608856626e55977a761aaf` 读前/读后匹配。仅解析开发集48个指定成员；路径与逐成员摘要见 JSON。全量历史 pytest 仍按既有授权运行。

## ROOT Compact 访问片段（补丁后，同源 Detailed 可查）

### gemm
```json
{
  "access": {
    "dependence_status": "ACCESS_METADATA_ONLY",
    "proven_dependences": "UNKNOWN",
    "expressions": [
      {
        "computation": "C_init",
        "write": "{ C_init[i, j] -> b_C[i' = i, j' = j] }",
        "reads": [
          "C(i, j)"
        ],
        "reduction": false
      },
      {
        "computation": "C_out",
        "write": "{ C_out[i, k, j] -> b_C[i, j] }",
        "reads": [
          "C(i, j)",
          "A(i, k)",
          "B(k, j)"
        ],
        "reduction": true
      }
    ],
    "detail_query": "access/<computation_id>; expressions are metadata, never a dependence proof"
  },
  "receivers": {
    "columns": [
      "receiver_id",
      "computation_id",
      "read_buffers",
      "write_buffer",
      "reduction",
      "pieces",
      "uncertainty"
    ],
    "rows": [
      [
        "comp00",
        "C_init",
        [
          2
        ],
        2,
        false,
        "UNKNOWN",
        "UNKNOWN"
      ],
      [
        "comp01",
        "C_out",
        [
          2,
          0,
          1
        ],
        2,
        true,
        "UNKNOWN",
        "UNKNOWN"
      ]
    ]
  }
}
```

### covariance
```json
{
  "access": {
    "dependence_status": "ACCESS_METADATA_ONLY",
    "proven_dependences": "UNKNOWN",
    "expressions": [
      {
        "computation": "mean_div",
        "write": "{ mean_div[j] -> b_mean[j] }",
        "reads": [
          "mean(j)"
        ],
        "reduction": false
      },
      {
        "computation": "mean_init",
        "write": "{ mean_init[j] -> b_mean[j' = j] }",
        "reads": [],
        "reduction": false
      },
      {
        "computation": "mean_sum",
        "write": "{ mean_sum[j, l] -> b_mean[j] }",
        "reads": [
          "mean(j)",
          "data(l, j)"
        ],
        "reduction": true
      },
      {
        "computation": "data_sub",
        "write": "{ data_sub[l, j] -> b_data[l' = l, j' = j] }",
        "reads": [
          "data(l, j)",
          "mean(j)"
        ],
        "reduction": false
      },
      {
        "computation": "cov_div",
        "write": "{ cov_div[i, j] -> b_cov[i, j] }",
        "reads": [
          "cov(i, j)"
        ],
        "reduction": false
      },
      {
        "computation": "cov_init",
        "write": "{ cov_init[i, j] -> b_cov[i' = i, j' = j] }",
        "reads": [],
        "reduction": false
      },
      {
        "computation": "cov_sym",
        "write": "{ cov_sym[i, j] -> b_cov[j, i] }",
        "reads": [
          "cov(i, j)"
        ],
        "reduction": false
      },
      {
        "computation": "cov_prod",
        "write": "{ cov_prod[i, j, k] -> b_cov[i, j] }",
        "reads": [
          "cov(i, j)",
          "data(k, i)",
          "data(k, j)"
        ],
        "reduction": true
      }
    ],
    "detail_query": "access/<computation_id>; expressions are metadata, never a dependence proof"
  },
  "receivers": {
    "columns": [
      "receiver_id",
      "computation_id",
      "read_buffers",
      "write_buffer",
      "reduction",
      "pieces",
      "uncertainty"
    ],
    "rows": [
      [
        "comp00",
        "mean_div",
        [
          1
        ],
        1,
        false,
        "UNKNOWN",
        "UNKNOWN"
      ],
      [
        "comp00",
        "mean_init",
        [],
        1,
        false,
        "UNKNOWN",
        "UNKNOWN"
      ],
      [
        "comp01",
        "mean_sum",
        [
          1,
          0
        ],
        1,
        true,
        "UNKNOWN",
        "UNKNOWN"
      ],
      [
        "comp02",
        "data_sub",
        [
          0,
          1
        ],
        0,
        false,
        "UNKNOWN",
        "UNKNOWN"
      ],
      [
        "comp03",
        "cov_div",
        [
          2
        ],
        2,
        false,
        "UNKNOWN",
        "UNKNOWN"
      ],
      [
        "comp03",
        "cov_init",
        [],
        2,
        false,
        "UNKNOWN",
        "UNKNOWN"
      ],
      [
        "comp03",
        "cov_sym",
        [
          2
        ],
        2,
        false,
        "UNKNOWN",
        "UNKNOWN"
      ],
      [
        "comp04",
        "cov_prod",
        [
          2,
          0,
          0
        ],
        2,
        true,
        "UNKNOWN",
        "UNKNOWN"
      ]
    ]
  }
}
```
