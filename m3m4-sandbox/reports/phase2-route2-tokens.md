# Route 2 完整请求 Token 核验

每格为完整 ChatML 输入计数。箭头左侧为 c5e7d10 的实际控制器请求加完整 B″，右侧为当前入口。两版均含同一原生程序描述，包括 annotated nest、计算 ID 和重命名循环。模型窗口为 8,192，另预留 512 输出。

| 归档状态 | A+ | A+G 旧 → 新 | D+G 旧 → 新 |
|---|---:|---:|---:|
| gemm-MEDIUM-s53-A/p027，前 0 步 | 1,315 | 2,575 → 1,668 | 2,343 → 1,583 |
| 3mm-MEDIUM-s11-D/p015，前 0 步 | 1,708 | 6,104 → 2,476 | 5,848 → 2,383 |
| 3mm-MEDIUM-s11-D/p015，前 3 步 | 2,030 | 11,435 → 3,526 | 11,173 → 3,433 |
| fdtd-2d-MEDIUM-s11-D/p022，前 0 步 | 1,641 | 4,243 → 2,232 | 4,011 → 2,147 |
| 3mm-MEDIUM-s11-E/p004，前 6 步 | 2,169 | 14,513 → 3,865 | 14,257 → 3,776 |

五个状态、三组入口共 15 个完整请求。最大输入加预留输出为 4,377，距 8,192 上限尚余 3,815。

旧版没有 Stage 1D 发送器。比较端重载旧版 State 与 GroundedController.request()，用完整 B″ 和紧凑 JSON 封装。新版走 WindowedPost.prepare()，使用运行时的 make_messages() 生成实际待发送消息。A+ 使用当前 CompleteController.request()。各状态使用相同的真实所有权树、认证前缀与计时依据。

夹具按指定父节点重建控制器选择。初态只有 unscheduled，非根状态展示最近一次已认证结果和同一 run、相同 canonical 的原始配对计时；比较的 incumbent 在该受控上下文中为最快的已确认节点。夹具未重演完整搜索历史。旧版既有数字未含程序描述，此表按完整消息重新计数。

逐条比对 Phase 1 的 1,350 个实际 POST 的 prompt_tokens 均相同。重放使用本地 Qwen 的 NFC、Unicode 预切分、ByteLevel BPE 及非思考模式 ChatML。本轮产生的新 POST、编译和测速均为零。

## 三次分块后的实际模型输入节选

3mm-MEDIUM-s11-D/p015 的 A+G 用户消息，第 35 行起连续 18 行。

```text
{
"state_id":"state-b812142524089f64317b70ddeb0d8e8f264b16d0da567d71c11c588e04bcc8dc",
"state_version":3,
"parent_state_id":"state-7b03e168071dc1fe4cf50a9ceac00d7b803e2aa3167255c248680fc0f03f75db",
"active_prefix":["comp01.Tile2D(L1,L2,32,32)","comp03.Tile2D(L1,L2,32,32)","comp05.Tile2D(L1,L2,32,32)"],
"program":"30cf745b849e1157b85dc465c4767dfeffa2e278af78ee1b300ca4954f0400c5",
"SCOPE_GROUPS":[
{"kind":"shared","members":["AB","AB_init"],"roles":[
{"id":"@XD73s5Yko3o-","receiver":"comp00","computation":"AB_init","level":0,"role":"i","bounds":[0,180],"schedule_level":0},
{"id":"@3WEnSNJg_0oN","receiver":"comp00","computation":"AB_init","level":1,"role":"l.outer","bounds":[0,6],"schedule_level":1},
{"id":"@7hNvzJVKTl4X","receiver":"comp00","computation":"AB_init","level":2,"role":"k.outer.guard0","bounds":[0,7],"schedule_level":2},
{"id":"@0pq_Tyc1rIE5","receiver":"comp00","computation":"AB_init","level":3,"role":"l.inner","bounds":[0,"min(31, -32 * c3 + 189)"],"schedule_level":3},
{"id":"@ZB01AitSg0IH","receiver":"comp01","computation":"AB","level":0,"role":"i","bounds":[0,180],"schedule_level":0},
{"id":"@9To3iAC9rxsA","receiver":"comp01","computation":"AB","level":1,"role":"l.outer","bounds":[0,6],"schedule_level":1},
{"id":"@9nBbKwIq8Ttq","receiver":"comp01","computation":"AB","level":2,"role":"k.outer","bounds":[0,7],"schedule_level":2},
{"id":"@XWs9-pv5QFNO","receiver":"comp01","computation":"AB","level":3,"role":"l.inner","bounds":[0,"min(31, -32 * c3 + 189)"],"schedule_level":3}]},
{"kind":"private","members":["AB"],"roles":[
{"id":"@Gdc_Mb7_DQw1","receiver":"comp01","computation":"AB","level":4,"role":"k.inner","bounds":[0,"min(31, -32 * c5 + 199)"],"schedule_level":4}]},
```


在沙盒根目录复算，令 TOKENIZER 指向本地 model_latency_1epoch/tokenizer.json。

`python -B scripts/verify_route2_tokens.py --tokenizer TOKENIZER`
