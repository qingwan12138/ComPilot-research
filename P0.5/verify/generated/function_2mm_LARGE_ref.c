#include <stdlib.h>
#define main polybench_original_main
#include "/root/ComPilot-research/feasibility-v1.1/dependencies/polybench-c-4.2.1-beta/linear-algebra/kernels/2mm/2mm.c"
#undef main
int reference(void **p, int steps) {
void *tmp0=calloc(NI*NJ,sizeof(double)); if (!tmp0) return 1;
kernel_2mm(NI,NJ,NK,NL,1.5,1.2,tmp0,p[0],p[1],p[2],p[3]);
free(tmp0);
return 0;
}
