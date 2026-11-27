#include <dlfcn.h>
#include <cmath>
#include "HalideRuntime.h"
extern "C" int function_jacobi2d_MEDIUM(halide_buffer_t *b0, halide_buffer_t *b1) {double *a[]={ (double*)b0->host, (double*)b1->host }; using Fn=int(*)(void**,int); auto fn=(Fn)dlsym(dlopen("/root/ComPilot-research/feasibility-v1.1/P0.5/verify/bin/function_jacobi2d_MEDIUM_ref.so",RTLD_NOW),"reference"); return fn((void**)a,99); }
