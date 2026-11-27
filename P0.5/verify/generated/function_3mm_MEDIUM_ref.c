#include <stdlib.h>
#define main polybench_original_main
#include "/root/ComPilot-research/feasibility-v1.1/dependencies/polybench-c-4.2.1-beta/linear-algebra/kernels/3mm/3mm.c"
#undef main
int reference(void **p, int steps) {
void *tmp0=calloc(NI*NJ,sizeof(double)); if (!tmp0) return 1;
void *tmp1=calloc(NJ*NL,sizeof(double)); if (!tmp1) return 1;
kernel_3mm(NI,NJ,NK,NL,NM,tmp0,p[0],p[1],tmp1,p[2],p[3],p[4]);
free(tmp0);
free(tmp1);
return 0;
}
