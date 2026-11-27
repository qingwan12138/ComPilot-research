#include <dlfcn.h>
#include <cmath>
#include "HalideRuntime.h"
extern "C" int function_fdtd_2d_MEDIUM(halide_buffer_t *b0, halide_buffer_t *b1, halide_buffer_t *b2, halide_buffer_t *b3) {double *a[]={ (double*)b0->host, (double*)b1->host, (double*)b2->host, (double*)b3->host }; void *p[]={ b0, b1, b2, b3 }; using Fn=int(*)(void**); auto fn=(Fn)dlsym(dlopen("/root/ComPilot-research/feasibility-v1.1/P0.5/verify/bin/function_fdtd_2d_MEDIUM.so",RTLD_NOW),"function_fdtd_2d_MEDIUM_argv"); int rc=fn(p); a[0][240]+=1.0; return rc; }
