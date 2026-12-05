# R3.2 非零原点 Unroll 余数操作数最小修订

## 根因与证据

基于失败报告 `efc1b32`；原生执行代码 `e6d415a`。只读包 SHA-256：
`17514fed8eb87dacee88e1b51f0fd6ae4e8997987b2f90d98ad979193724e158`。
原始路径 `seidel-2d/case-1/certification.json`，提取的完整 compiler_receipt 与
`seidel-2d/factory.json` 一并保存为测试夹具 `test_r3_unroll_native_efc1b32.json`，含来源文件哈希。

工厂确为 `r3.2-unroll-origin-v2`，ROOT 空调度构建记录存在，原坐标模块哈希为
`f3506d89cd70d4445a4a94d5b1693310b16203b9471792f3a5b5928ff7cfb1aa`。
`compiler_receipt.steps[0].unroll_coordinate_origins.comp_A_out` 登记 `level=1, lower=1`，
来源 `certified_previous_schedule_map`，与 ROOT 原生 map 一致：

```text
{ comp_A_out[t4, t5, t6] -> [t = t4, i = t5, j = t6] : 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 }
```

因此不是调用旧零下界模块，也不是下界提取错误。`calls[1].legality=true`，被拒层级是坐标等价证明。

| 项目 | 原生/预期坐标 |
|---|---|
| 原见证 | `[x0, floor((x1-(1))/2), (x1-(1) mod 2), x2]` |
| 本次修订 | `[x0, floor((x1-(1))/2), ((x1-(1)) mod 2), x2]` |
| 实际原生输出 | `[t4,t22,t24,t6]`，`-2+t5 <= 2*t22 < t5`，`(1+t5+t24) mod 2=0`，`0<=t24<=1` |

完整原生 map：

```text
{ comp_A_out[t4, t5, t6] -> [t = t4, t22, t24, j = t6] : (1 + t5 + t24) mod 2 = 0 and 0 <= t4 <= 99 and 0 < t5 <= 398 and 0 < t6 <= 398 and -2 + t5 <= 2t22 < t5 and 0 <= t24 <= 1 }
```

偏差在第 3 输出维（0-based 2，inner）：减法整体未加括号，`mod` 的操作数落在常量 `(1)`，
形成 `x1 - (1 mod 2)`，而非 `(x1-1) mod 2`。最小反例 `t5=3`：
实际输出 `[t4,1,0,t6]`，旧表达式得到 `[t4,1,2,t6]`；外层商以及 t/j 坐标没有该偏差。
新表达式对全部 398 个 i 值满足原生唯一商区间、余数范围及同余条件；t/j 原样保留。

验证边界：本机无 libisl/islpy；未安装联网依赖、未编译/运行原生见证程序。
新增测试用受限 AST 运算优先级求值和封存映射的整数约束进行有限域回归，
**不是 libisl 解析器复验，也不是新的 CERTIFIED/VALID 回执**。括号修复消除生成表达式的操作数歧义；
其实际 libisl 接受及原生完整闭环仍需下一次明确授权的 CPU 功能验收。

## 最小 diff 与安全边界

仅改 `vg_unroll_v2/coordinates.py::coordinate_change` 的 inner 字符串生成：
仅当 `op == Unroll` 且已证明下界非零，给整个减法操作数增加括号。
零下界 Unroll、Tile2D/Tile3D/Skew/Interchange/Reverse 输出逐字不变。
`unroll_origin`、`binding.py`、`split_proof.py`、原生 legality、`coordinates.prove`、
full/tail 覆盖/互斥/分片等价证明均零修改。没有算子名特判，没有尝试不同偏移。

版本仍为 `r3.2-unroll-origin-v2`；补丁修订由完整文件 SHA-256 与配置 SHA-256 区分：

- 坐标源码：`91931a2502741b30c6227ccfd3359d1b00f567a19a6a3a22611d8c9b54aedbe3`
- 原有效配置：`c796bc64574771dedd93df5c1a260dcf6839f770842a0022b42944311b1c5455`
- 新有效配置：`4336650b29e8062aceb8a66b2467594101f891a0ba4fa66bae36c560cfc096fc`

配置复算仅 certification 的文件/清单哈希与 source_fingerprints 改变；算子、顺序、seeds、预算、
Prompt、P v2、状态阈值、测量协议与 Finalizer 不变。旧 FAIL 证据不被升级，也不能作为新配置 PASS 准入。

## 离线验收

- 新增 18 项回归，修复前 13 failed / 5 passed；修复后与原相关测试合计 **52 passed**。
- 全量 `m3m4-sandbox/tests`：**1169 passed、5 skipped、190 subtests passed**（154.74 秒）。
- 覆盖真实 efc1b32 映射、正/负/零下界、f=2/16/64/199、错误偏移、原生 legality=false、
  full/tail 覆盖互斥与错误证明拒收、工厂隔离与指纹篡改拒绝。
- 原测试只检查字符串/数学 divmod，未对生成的余数表达式求值，故未捕获此次操作数括号缺失。
- `check_r3_isolation.py`、冻结 R2 checker、`run_r3_2a.py --check` PASS。
- 6 个历史完整包哈希、此次失败包哈希及 124/124 封存文件哈希/大小复算不变。
- 首次专项测试遇 Windows 默认 pytest 临时目录权限错误；改用仓库外新临时目录后 52/52 通过，未修改产品代码规避。

本轮 0 云机连接、0 LLM、0 原生编译/测速；仅提交推送代码与本地报告，等待 Review。
