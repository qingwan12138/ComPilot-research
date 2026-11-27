/* Separate input audit of the original executable, never used for timings.
 * Recognize the four PolyBench 4096-aligned allocation sizes. Snapshot A,B,C,D
 * on entry to the kernel timer and D on exit, before wrapper frees any array.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/time.h>
static void *arrays[4];
static unsigned seen[4];
static const size_t sizes[4] = {180*210*8,210*190*8,190*220*8,180*220*8};
static int (*allocate)(void **, size_t, size_t);
static int (*clock_fn)(struct timeval *, void *);
static int calls;
int posix_memalign(void **ptr,size_t alignment,size_t size) {
    if (!allocate) allocate=dlsym(RTLD_NEXT,"posix_memalign");
    int rc=allocate(ptr,alignment,size);
    if (!rc && alignment==4096) for (int i=0;i<4;i++) if (sizes[i]==size) {
        arrays[i]=*ptr;
        seen[i]++;
    }
    return rc;
}
int gettimeofday(struct timeval *tv, void *tz) {
    if (!clock_fn) clock_fn=dlsym(RTLD_NEXT,"gettimeofday");
    calls++;
    if (calls<=2) {
        const char *p=getenv(calls==1 ? "INPUT_TRACE" : "OUTPUT_TRACE");
        FILE *f=fopen(p,"wb");
        if (!f) abort();
        for(int i=(calls==1 ? 0 : 3);i<4;i++) {
            if (seen[i]!=1 || !arrays[i] || fwrite(arrays[i],1,sizes[i],f)!=sizes[i]) abort();
        }
        if (fclose(f)) abort();
    }
    return clock_fn(tv,tz);
}

