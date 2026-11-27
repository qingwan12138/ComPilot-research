#include <stdlib.h>
#define main polybench_original_main
#include "/root/ComPilot-research/feasibility-v1.1/dependencies/polybench-c-4.2.1-beta/linear-algebra/kernels/mvt/mvt.c"
#undef main
int reference(void **p, int steps) {
kernel_mvt(N,p[3],p[4],p[1],p[2],p[0]);
return 0;
}
