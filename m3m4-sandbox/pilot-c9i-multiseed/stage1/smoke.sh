set -eu
cd /root/ComPilot-research/m3m4-sandbox/pilot-c9i-multiseed/stage1; source env.sh
mkdir -p gemm
cd gemm
n=function_gemm_MEDIUM
cp "$p0deps/polybench-tiramisu/linear-algebra/blas/gemm"/${n}_{generator.cpp,wrapper.h,init.h} .
g++ -std=c++17 -O3 -fno-rtti "${n}_generator.cpp" -ltiramisu -lHalide -lisl -o gen
./gen
sha256sum "$n.o" "$p0root/analyses/P0/native-current/gemm/$n.o"
cmp "$n.o" "$p0root/analyses/P0/native-current/gemm/$n.o"
g++ -shared "$n.o" -o baseline.so
sed '/C_init.then(C_out, i);/a\    C_init.tag_parallel_level(i); C_out.tag_parallel_level(i);' "${n}_generator.cpp" > parallel.cpp
g++ -std=c++17 -O3 -fno-rtti parallel.cpp -ltiramisu -lHalide -lisl -o gen-par
./gen-par
g++ -shared "$n.o" -o parallel.so
