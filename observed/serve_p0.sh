#!/bin/bash
set -eu
cd /root/ComPilot-research/feasibility-v1.1
m=/root/autodl-tmp/ComPilot-research/models/c03e6d358207e414f1eca0bb1891e29f1db0e242
test -s analyses/P0/model-revision.txt
p=/root/autodl-tmp/rc_repro/env/vllm128
export PATH="$p/bin:/usr/local/cuda/bin:$PATH" CUDA_VISIBLE_DEVICES=0 OMP_NUM_THREADS=2 VLLM_NO_USAGE_STATS=1 HF_HUB_OFFLINE=1
export XDG_CACHE_HOME=/root/autodl-tmp/ComPilot-research/feasibility-v1.1/cache
exec taskset -c 10-15 "$p/bin/python" -m vllm.entrypoints.openai.api_server --host 127.0.0.1 --port 17604 --model "$m" --served-model-name p0-qwen --dtype half --max-model-len 8192 --max-num-seqs 8 --gpu-memory-utilization 0.87 --enforce-eager
