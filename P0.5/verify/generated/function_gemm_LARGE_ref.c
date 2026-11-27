#include <stdlib.h>
#define main polybench_original_main
#include "/root/ComPilot-research/feasibility-v1.1/dependencies/polybench-c-4.2.1-beta/linear-algebra/blas/gemm/gemm.c"
#undef main
int reference(void **p, int steps) {
kernel_gemm(NI,NJ,NK,1.5,1.2,p[2],p[0],p[1]);
return 0;
}
