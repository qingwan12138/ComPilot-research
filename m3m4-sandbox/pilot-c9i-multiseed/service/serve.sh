#!/bin/bash
set -eu
p=/root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed
cd "$p/service"
v=/root/autodl-tmp/rc_repro/env/vllm128
m=/root/autodl-tmp/ComPilot-research/models/c03e6d358207e414f1eca0bb1891e29f1db0e242
export PATH="$v/bin:/usr/local/cuda/bin:$PATH" CUDA_VISIBLE_DEVICES=0 OMP_NUM_THREADS=2 VLLM_NO_USAGE_STATS=1 HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
for var in TMPDIR XDG_CACHE_HOME TORCH_HOME HF_HOME TRITON_CACHE_DIR VLLM_CACHE_ROOT VLLM_RPC_BASE_PATH NUMBA_CACHE_DIR CUDA_CACHE_PATH MPLCONFIGDIR XDG_CONFIG_HOME HOME; do export "$var=$p/service/$var"; mkdir -p "${!var}"; done
# vLLM IPC sockets have a bounded Unix path length.
export VLLM_RPC_BASE_PATH="$p/ipc"
mkdir -p "$VLLM_RPC_BASE_PATH"
exec taskset -c 10-15 "$v/bin/python" -B -m vllm.entrypoints.openai.api_server --host 127.0.0.1 --port 17604 --model "$m" --served-model-name p0-qwen --dtype half --max-model-len 8192 --max-num-seqs 8 --gpu-memory-utilization 0.87 --enforce-eager --structured-outputs-config '{"backend":"xgrammar","disable_fallback":true}'
