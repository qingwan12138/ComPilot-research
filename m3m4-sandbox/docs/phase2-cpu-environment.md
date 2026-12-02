# 新 CPU 一键恢复环境

部署入口：`scripts/restore_cpu_environment.sh`；实际工具 `scripts/cpu_environment_bundle.py` 只依赖 Python 标准库。适用范围固定为 **Ubuntu 22.04 / x86_64 / root**。冻结计时器与配置包含绝对路径，因此恢复到原路径，不做路径替换，也不重新编译冻结库。

它复用一次打包的 Python 3.12 基础环境与 env312、TiraLib/Tiramisu/Halide 依赖、原生头文件/库、冻结验对入口、绑核库和 CPU Tokenizer。逐文件哈希与软链接目标一起记录，依赖包版本记录在清单里。不会复制 SSH 凭据、GPU 权重或新鲜模型回执，也不会调用模型、启动 Stage 1D/Stage 2A。

## 先在已配置源 CPU 打包一次

**不要在测速期间打包。** 选择新文件名，旧包永不覆盖：

```bash
python3 scripts/cpu_environment_bundle.py pack \
  --out /root/compilot-env-20261202.tar.gz \
  --source-gate /root/compilot-stage1d-2d7f835/acceptance/stage1d-gate.json
```

输出 `.tar.gz` 和 `.tar.gz.json`；最后一行 JSON 给出两者 SHA-256。把工具、压缩包、清单以及**另行保存的清单 SHA-256**备份到长期保留的 4090/存储卷。不要只放在抢占式 CPU 系统盘。

`--source-gate` 如实记录源机验收状态；省略时为 `UNKNOWN`。本次已知源机噪声闸门失败，因此包即使完整也必须保留 `source_native_acceptance=FAIL`，不得称作原生验收通过的黄金环境。

如果只想检查是否缺文件及估算体积，用 `--inventory-only`；这个操作仍会遍历与哈希文件，不应与测速同时进行。所选目录或任一必要软链接目标缺失时会立即失败，而不是漏项打包。

源机冻结 Debian sysroot 中有六个既存悬空链接（三个历史 changelog 和 libgmp/libgmpxx/libsqlite3 开发链接）。工具对这六个确切路径保留原有链接及目标缺失状态，并在报告显式列出；不补造库文件。其他缺失目标仍失败。已有绝对 libz 链接依赖系统 zlib，记录目标文件 SHA-256，由精确系统包提供并复核，不覆盖 `/lib`。

## 后续新机一条命令恢复

本次实包源目录为 `/root/compilot-cpu-deploy-20261202/`；GPU 长期保存目标为 `/root/autodl-tmp/compilot-cpu-environments/20261202-b5a29ae/`。将两个工具文件、环境包和清单复制到新机同名源目录，准备好 `python3` 后，运行以下固定摘要命令：

```bash
bash /root/compilot-cpu-deploy-20261202/restore_cpu_environment.sh \
  /root/compilot-cpu-deploy-20261202/compilot-env-20261202.tar.gz \
  --manifest-sha256 d39a752778a40a8e3c32fc605eb9be8e8982fb6c74dad433c61dee8063f27a08 \
  --install-system-packages \
  --report /root/cpu-environment-check-001.json
```

上述摘要只对应本次环境包，重新打包后必须使用新的可信清单摘要。`--install-system-packages` 授权按清单的精确 apt 版本安装系统依赖；不写此参数时，缺少/版本不同的系统包只报告并停止。apt 仓库不再供应指定版本时停止，**不静默换新版或自动降级**。需要长期脱离 apt 仓库供应时，应另外保留阿里云系统镜像；本工具尚不包含 apt `.deb` 离线仓库。

恢复顺序为：OS/架构 → 可信清单 SHA-256 → 整包与逐文件 SHA-256 → 全部目标冲突检查 → 磁盘余量（有效载荷加 4 GiB）→ 精确系统包 → 文件恢复 → 完整环境自检。首次大包传输仍受网络影响；后续不再重新解决 Python 依赖或编译冻结原生库。

恢复到已有相同文件时只验证并跳过；已有不同内容则在复制前失败，并保留原目录。不会删除历史实验、冻结目录或旧归档。重复运行要使用新的报告文件名。若部署中断留下不完整新文件，后续会报冲突，不自动删除现场；在全新机器重试，或先人工确认中断生成的路径再清理。

## 仅检查现有 CPU

```bash
python3 /root/compilot-cpu-deploy-20261202/cpu_environment_bundle.py check \
  --manifest /root/compilot-cpu-deploy-20261202/compilot-env-20261202.tar.gz.json \
  --manifest-sha256 d39a752778a40a8e3c32fc605eb9be8e8982fb6c74dad433c61dee8063f27a08 \
  --report /root/cpu-environment-check-002.json
```

一次列出所有检查结果：系统包版本、全部文件和软链接、Python 包清单、所有已知必需导入（包括之前遗漏的 sympy/pyelftools/capstone）、离线 Tokenizer/chat template、计时器/绑核库动态链接、C++17 编译执行。任何检查失败均退出非零并写 `FAIL` 报告。

**环境自检 PASS 只表示依赖恢复完成。** 新机仍必须核对代码 HEAD、硬件拓扑、实际 Target、新鲜 GPU 回执，并运行真实 Stage 1D 的独立 flock、原生认证、数值验对和噪声门控。环境报告始终含 `stage1d_status=NOT_RUN`、`eligible_for_stage2a=false`；不会复用旧机噪声/硬件通过结论。代码仓库同步和 GPU 服务/隧道仍由主实验流程按批准的提交管理，环境包不覆盖它们。

## 实现验证范围

自动测试覆盖字节保真恢复、重复运行、冲突原样保留、清单/压缩包篡改、缺输入、空间不足、路径穿越、链接逃逸、tar hardlink、父链接穿越和报告保留。Windows 上使用临时微型文件树；Linux 上另做真实软链接与执行权限恢复验证。完整新机恢复尚需一次真正的干净 Ubuntu 22.04 实例验收，不把本地夹具测试冒充新机实测。

2026-12-02 实际核查：本地 **20 项测试通过**；c9i 临时目录的相对目录链接、绝对文件链接、0755 执行权限、重复恢复实测通过。已制作完整环境包，包含 **25,409 项 / 1,786,321,764 字节未压缩内容**与 21 个精确系统包版本；压缩包大小 **658,064,880 字节**。

- 压缩包 SHA-256：`03502a2bb1cd02a1307ca93144f9c5866868c30049a81ad61c9f8acaa34c5871`。
- 清单文件 SHA-256：`d39a752778a40a8e3c32fc605eb9be8e8982fb6c74dad433c61dee8063f27a08`。
- 源机完整环境检查 `/root/compilot-cpu-deploy-20261202/source-check.json` 为 **PASS**，8 项检查全部通过；`source_native_acceptance=FAIL`、`stage1d_status=NOT_RUN`、`eligible_for_stage2a=false`。

**尚未验证全新 CPU 上 apt 安装与整包恢复。** 本次 PASS 证明实包对应的源环境依赖与文件一致，不表示新机已恢复成功，也不改变源机噪声闸门失败结论。释放旧 CPU 前，仍应确认 GPU 上的备份传输已完成且压缩包与清单摘要一致。
# 2026-12-03 本地备份补记

正式 Stage 2A 完成后，封存环境包已完整下载到 `C:/Users/2025111355/Downloads/ComPilot-CPU-Environment-20261202/compilot-env-20261202.tar.gz`（658,064,880 字节），实际 SHA-256 为 `03502a2bb1cd02a1307ca93144f9c5866868c30049a81ad61c9f8acaa34c5871`。同目录 JSON 清单 SHA-256 为 `d39a752778a40a8e3c32fc605eb9be8e8982fb6c74dad433c61dee8063f27a08`。释放云实例后可从这份本地备份向下一台已核验 GPU 节点同步；恢复仍须使用同一清单并重新进行目标机硬件/噪声验收。
