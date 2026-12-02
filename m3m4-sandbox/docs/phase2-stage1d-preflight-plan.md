# Stage 1D 开机前工程保障实施计划

用户已批准路线 2 架构及以下六项工程改动。本计划只补齐保障，不新增研究模块。基线为 `252f1bc257887d830b6af35b02341bd1a5156df9`，在 `phase2/stage1b-g-v1` 本地提交。禁止云端开机、实际模型请求、运行 Stage 1D 原生实验或 Stage 2A；冻结代码、提示词、历史归档只读。

## 1. 状态命名及认证成本

- [x] 在 `phase2_g/state.py`、`controller.py`、`transition.py` 使用 run 唯一 `@S<number>` 角色前缀；checkpoint 显式保存双向映射及 next allocator。仅完整认证提交分配编号，批内临时状态不分配编号，恢复检查一致性。
- [x] 先测试兄弟跨分支拒绝、失败批次映射不变、`~2/~3` 解析与重放、恢复后连续分配，再实现。
- [x] 在 FrozenBinder 原生调用边界及 G3 调用处分别记 `g3_binder_calls`、`native_legality_calls`、`native_prefix_replay_steps`、`state_cert_seconds`，由 round 账本累计，缓存命中为零物理成本。runner 记 `process_wall_seconds`，各字段与 atomic action 独立。

## 2. A+ 公平性及协议

- [x] 查冻结 A 的 `scope_prompt` 来源与 active 更新语义；在 `runner.py` / `messages.py` / `native_runner.py` 保留静态初始 scope 段，显式消息断言；active 只在 VALID 后更新，或记录冻结行为证据。
- [x] manifest / 协议显式记录 `initial_analysis_requests=0`、全部 30 HTTP 用于优化，三臂一致。

## 3. Finalizer

- [x] 新增 `phase2_g/finalizer.py`，统一锁定调度与完整 ELF SHA-256，独立数值验对，冻结确认档位交错配对，未调度基线自身确认；输出 search 与 final 两个 speedup 字段。
- [x] 使用 native runtime 的独立验证与确认适配器，runner 正常终止调用，分段暂停不调用；测试损坏/缺失 ELF、无效验证、噪声及不完整证据 fail closed。

## 4. Stage 1D 验收及 Stage 2A 清单

- [x] 新增三段验收入口与模块，0 段环境/硬件/库/模型/Tokenizer/绑核/磁盘/flock/噪声，1 段固定原生动作及回滚/缓存/恢复，2 段六条最多 6 POST 真实 smoke 与 Finalizer。
- [x] `stage1d-gate.json` 必须包括全部 10 项硬闸门及证据，缺失/FAIL/UNKNOWN 非零退出；分段结果仅在同环境同代码指纹下合并；不会调用 Stage 2A。
- [x] 新增 `stage2a_manifest.frozen.json`，固定 2 workloads × 5 seeds × 3 arms 的配对随机顺序，T=30，总上限 900；闸门或硬件异常立即停止，发布后不可静默重生成。
- [x] Mock 测试覆盖三段调度、每一闸门失败及缺失、预算、恢复、manifest 唯一性与可重复性。

## 5. 全量回归及交付

- [x] 核对并复现历史测试的本地失败原因；修复本地兼容性/夹具问题，不改冻结研究逻辑；原始问题记录与最终全量结果分开保存。
- [x] 运行 `python -m pytest tests -q` 和新增专项；保留原始输出，独立代码评审后修正发现。
- [x] 更新 `reports/phase2-stage1d-preflight-ready.md`，明确本地 Mock 通过与待真机验证的边界。
- [x] 检查 frozen/history diff 为空，`git diff --check`，显式暂存允许文件，本地提交；核对提交和工作区，提醒用户自行推送 GitHub。
