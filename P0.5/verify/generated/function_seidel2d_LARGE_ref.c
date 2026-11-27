#include <stdlib.h>
#define main polybench_original_main
#include "/root/ComPilot-research/feasibility-v1.1/dependencies/polybench-c-4.2.1-beta/stencils/seidel-2d/seidel-2d.c"
#undef main
int reference(void **p, int steps) {
kernel_seidel_2d(steps,N,p[0]);
return 0;
}
