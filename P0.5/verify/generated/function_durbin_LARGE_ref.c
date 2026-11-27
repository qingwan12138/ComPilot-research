#include <stdlib.h>
#define main polybench_original_main
#include "/root/ComPilot-research/feasibility-v1.1/dependencies/polybench-c-4.2.1-beta/linear-algebra/solvers/durbin/durbin.c"
#undef main
int reference(void **p, int steps) {
kernel_durbin(N,p[0],p[1]);
return 0;
}
