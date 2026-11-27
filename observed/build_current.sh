set -euxo pipefail
p=$PWD; d=$p/dependencies
src=$(find "$d" -maxdepth 1 -type d -name 'tiramisu-ef*')
h="$d/halide14"; mkdir -p "$h"
isl="$d/apt/sysroot/usr"; L="$isl/lib/x86_64-linux-gnu"
export CPATH="$isl/include:$isl/include/x86_64-linux-gnu:$h/include"
export LIBRARY_PATH="$L:$h/lib"
export LD_LIBRARY_PATH="$L:$h/lib"
cmake -S "$src" -B "$d/tbuild-current" -DUSE_AUTO_SCHEDULER=ON -DWITH_TESTS=OFF -DWITH_BENCHMAKRS=OFF -DWITH_TUTORIALS=OFF -DWITH_PYTHON_BINDINGS=OFF -DISL_INCLUDE_DIRECTORY="$isl/include" -DISL_LIB_DIRECTORY="$L" -DCMAKE_PREFIX_PATH="$h" -DCMAKE_INSTALL_PREFIX="$d/install-current" -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
taskset -c 4-15 cmake --build "$d/tbuild-current" --target tiramisu_auto_scheduler -j8
cmake --install "$d/tbuild-current"
export CPATH="$CPATH:$src/include:$d/install-current/include"
export LIBRARY_PATH="$LIBRARY_PATH:$d/tbuild-current:$d/install-current/lib:$h/lib64"
cmake -S "$d/TiraLibCpp" -B "$d/cppbuild-current" -DTIRAMISU_INSTALL="$d/install-current" -DCMAKE_INSTALL_PREFIX="$d/install-current" -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
taskset -c 4-15 cmake --build "$d/cppbuild-current" -j4
cmake --install "$d/cppbuild-current"
