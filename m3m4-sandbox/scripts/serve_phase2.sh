#!/usr/bin/env bash
# On the provisioned inference host only. All writable service data belongs to Phase 2.
set -eu
work=${PHASE2_SERVICE_DIR:-/root/ComPilot-research/m3m4-sandbox/phase2-service}
venv=${VLLM_ENV:-/root/autodl-tmp/rc_repro/env/vllm128}
model=${QWEN_MODEL_DIR:-/root/autodl-tmp/ComPilot-research/models/c03e6d358207e414f1eca0bb1891e29f1db0e242}
window=${MAX_MODEL_LEN:-8192}
[[ "$window" =~ ^[1-9][0-9]*$ ]] || { echo "MAX_MODEL_LEN must be a positive integer" >&2; exit 2; }
mkdir -p "$work"
cd "$work"
export PATH="$venv/bin:/usr/local/cuda/bin:$PATH" CUDA_VISIBLE_DEVICES=0 OMP_NUM_THREADS=2
export VLLM_NO_USAGE_STATS=1 HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
for var in TMPDIR XDG_CACHE_HOME TORCH_HOME HF_HOME TRITON_CACHE_DIR VLLM_CACHE_ROOT NUMBA_CACHE_DIR MPLCONFIGDIR XDG_CONFIG_HOME HOME; do
  export "$var=$work/$var"
  mkdir -p "${!var}"
done
export VLLM_RPC_BASE_PATH="$work/ipc"
mkdir -p "$VLLM_RPC_BASE_PATH"
exec taskset -c "${INFERENCE_CPUSET:-10-15}" "$venv/bin/python" -B -m vllm.entrypoints.openai.api_server \
  --host 127.0.0.1 --port 17604 --model "$model" --served-model-name p0-qwen --dtype half \
  --max-model-len "$window" --max-num-seqs 8 --gpu-memory-utilization 0.87 --enforce-eager \
  --structured-outputs-config '{"backend":"xgrammar","disable_fallback":true}'
