# R3 原生入口最小接线修复

授权：aa6583a 首轮原生执行发生入口错误后，用户明确要求“修”。原首轮现场已独立封存，
不得覆盖；修复后使用新提交与新输出目录，从完整预检开始执行。

1. R3.0B 的 native_args 将 budget_limit=0 传入冻结 NativeRuntime.Config，而冻结
   Config 要求正数。R3.0C 同样有这个潜在问题。两入口采用已实跑 Stage 2B.1/R1 的
   `budget_limit=1` 原生适配占位惯例。这不是 LLM 请求额度；没有创建 Controller 或
   HTTP 客户端，R3.0B 的 40 槽/32 唯一候选、R3.0C 的固定探测上限均不改变。
2. R3.0C resource() 原先拒绝跨 snapshot 根目录的所有软链接，但封存环境的
   verify/bin 正是指向固定 autodl-tmp 目录的软链接。现在只允许已评审 aa6583a
   资源清单中 VERIFIED 的 49 个 bin 成员；逐项校验准确物理路径与 SHA-256。
   清单从不可变 Git blob 读取，并核对其环境包 SHA。任意其他路径、哈希变化仍拒绝。
3. R3.0C 自查白名单仅增加本次获准修改的 R3.0B 入口和对应测试。冻结 G/R2/P v2、
   Controller、Prompt、参数策略、R3.0B 五 cohort 规格及历史归档不改。

新增 4 项回归测试先复现失败，再通过：B/C 原生 options 能构造冻结 Config，
外部目标必须精确匹配封存路径和字节，允许列表限定为原已评审的 49 个二进制。
两个入口专项共 41 项通过；全量与隔离检查结果见同名 JSON。

原 aa6583a 的失败记录位于报告分支 reports/r3-0bc-native-aa6583a，
不能拿首轮噪声记录替代修复后新尝试的完整预检。没有更换或修改环境包、库与原生执行器。
