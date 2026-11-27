p0root=/root/ComPilot-research/feasibility-v1.1
p0deps="$p0root/dependencies"
export TIRAMISU_ROOT="$p0deps/tiramisu-ef8659c6dbd7b31e7d93e06df2a83d2b4bf31478"
export TPB_INCLUDES="$TIRAMISU_ROOT/include:$p0deps/halide14/include:$p0deps/apt/sysroot/usr/include:$p0deps/install-current/include:$p0deps/TiraLibCpp/include:$TIRAMISU_ROOT/benchmarks"
export TPB_LIBS="$p0deps/tbuild-current:$p0deps/halide14/lib:$p0deps/apt/sysroot/usr/lib/x86_64-linux-gnu:$p0deps/install-current/lib:$p0deps/cppbuild-current/src"
export CPATH="$TPB_INCLUDES" LIBRARY_PATH="$TPB_LIBS" LD_LIBRARY_PATH="$TPB_LIBS"
export OMP_NUM_THREADS=4 HL_NUM_THREADS=4 OMP_PROC_BIND=close OMP_PLACES=cores
