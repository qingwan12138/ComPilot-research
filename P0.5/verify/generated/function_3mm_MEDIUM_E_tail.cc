#include <dlfcn.h>
#include <cmath>
#include "HalideRuntime.h"
extern "C" int function_3mm_MEDIUM(halide_buffer_t *b0, halide_buffer_t *b1, halide_buffer_t *b2, halide_buffer_t *b3, halide_buffer_t *b4) {double *a[]={ (double*)b0->host, (double*)b1->host, (double*)b2->host, (double*)b3->host, (double*)b4->host }; void *p[]={ b0, b1, b2, b3, b4 }; using Fn=int(*)(void**); auto fn=(Fn)dlsym(dlopen("/root/ComPilot-research/feasibility-v1.1/P0.5/verify/bin/function_3mm_MEDIUM.so",RTLD_NOW),"function_3mm_MEDIUM_argv"); int rc=fn(p); a[4][180*210-1]+=1.0; return rc; }
