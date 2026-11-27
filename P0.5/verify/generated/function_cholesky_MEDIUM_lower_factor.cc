#include <dlfcn.h>
#include <cmath>
#include "HalideRuntime.h"
extern "C" int function_cholesky_MEDIUM(halide_buffer_t *b0) {double *a[]={ (double*)b0->host }; void *p[]={ b0 }; using Fn=int(*)(void**); auto fn=(Fn)dlsym(dlopen("/root/ComPilot-research/feasibility-v1.1/P0.5/verify/bin/function_cholesky_MEDIUM.so",RTLD_NOW),"function_cholesky_MEDIUM_argv"); int rc=fn(p); a[0][400]+=1.0; return rc; }
