set -eu
source observed/current_env.sh
for k in gemm 2mm jacobi2d cholesky; do
 out="$p0root/analyses/P0/native-current/$k"; work="/root/autodl-tmp/ComPilot-research/feasibility-v1.1/vector-remarks/$k"; mkdir -p "$work"
 (cd "$work"; HL_LLVM_ARGS="-pass-remarks=vector -pass-remarks-missed=vector -pass-remarks-analysis=vector" taskset -c 8 "$out/gen" >generator.stdout 2>"$out/vector-remarks.log"; sha256sum -c "$out/unobserved.sha256" >"$out/remarks-object-check.txt")
done
