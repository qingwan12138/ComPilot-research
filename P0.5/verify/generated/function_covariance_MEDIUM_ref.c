#include <stdlib.h>
#define main polybench_original_main
#include "/root/ComPilot-research/feasibility-v1.1/dependencies/polybench-c-4.2.1-beta/datamining/covariance/covariance.c"
#undef main
int reference(void **p, int steps) {
void *tmp0=calloc(M,sizeof(double)); if (!tmp0) return 1;
kernel_covariance(M,N,(double)N,p[0],p[1],tmp0);
free(tmp0);
return 0;
}
