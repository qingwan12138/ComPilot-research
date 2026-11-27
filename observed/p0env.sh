export PYTHONDONTWRITEBYTECODE=1
source /root/ComPilot-research/feasibility-v1.1/observed/current_env.sh
export PYTHONPATH="$p0deps/TiraLib:$p0root/reference/src:$p0root/observed"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 TIRALIB_DIR="$p0root/configs" USE_RESPONSE_LOOKUP=0
export OPENAI_API_KEY=local-placeholder BASE_URL=http://127.0.0.1:17604/v1 LLM_ID=p0-qwen LOOKUP_DIR_SUFFIX=p0
export P0_PY=/root/autodl-tmp/rc_repro/env/vllm128/bin/python
