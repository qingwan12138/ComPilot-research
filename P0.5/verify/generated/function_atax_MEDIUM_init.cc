#include "polybench.h"
#include "polybench.c"
#include "/root/ComPilot-research/feasibility-v1.1/dependencies/polybench-tiramisu/linear-algebra/kernels/atax/function_atax_MEDIUM_init.h"
extern "C" void initialize(double **p) { tiralib_polybench_init_arrays(p[0], p[1], p[2]); }
