#include <stdlib.h>
#define main polybench_original_main
#include "/root/ComPilot-research/feasibility-v1.1/dependencies/polybench-c-4.2.1-beta/stencils/fdtd-2d/fdtd-2d.c"
#undef main
int reference(void **p, int steps) {
kernel_fdtd_2d(steps,NX,NY,p[0],p[1],p[2],p[3]);
return 0;
}
