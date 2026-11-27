set -eu
source observed/current_env.sh
for k in gemm 2mm jacobi2d cholesky; do (
set -eux; n=function_${k}_MEDIUM; d="$p0root/analyses/P0/native-current/$k"; mkdir -p "$d"; src=$(find "$p0deps/polybench-tiramisu" -name "${n}_generator.cpp"); cd "$d"; cp "$(dirname "$src")"/"${n}_"* ./
taskset -c 4-7 g++ -std=c++17 -O3 -fno-rtti "${n}_generator.cpp" -ltiramisu -lHalide -lisl -o gen
taskset -c 4-7 ./gen; sha256sum "$n.o" > unobserved.sha256
LD_PRELOAD="$p0root/observed/halide_trace.so" taskset -c 4-7 ./gen; sha256sum -c unobserved.sha256
taskset -c 4-7 g++ -std=c++17 -O3 -fno-rtti -I"$p0deps/polybench-tiramisu/utilities" "${n}_wrapper.cpp" "$n.o" -ltiramisu -lHalide -lpthread -ldl -lm -o native_run
g++ -shared "$n.o" -o kern.so
OPENBLAS_NUM_THREADS=1 taskset -c 0-3 python "$p0root/observed/verify_object.py" "$k" kern.so 191 > verify.json
) > "analyses/P0/native-current/$k-build.log" 2>&1 || { tail -6 "analyses/P0/native-current/$k-build.log"; exit 1; }; done
