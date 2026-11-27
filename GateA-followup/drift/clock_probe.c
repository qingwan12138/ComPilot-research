/* Diagnostics only. Each original 2mm wrapper calls gettimeofday at the two
 * timer boundaries. Keep expensive procfs/sysfs reads outside the interval.
 * Endpoint measurements are snapshots; counts refer to the calling thread.
 */
#define _GNU_SOURCE
#include <ctype.h>
#include <dlfcn.h>
#include <dirent.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/time.h>
#include <time.h>

struct sample {
    int cpu, threads, affinity_mask;
    long mhz_khz, migrations, node0, node1;
    long long thread_ns;
    struct rusage usage;
};

static int count_threads(void) {
    DIR *d = opendir("/proc/self/task");
    if (!d) return -1;
    int n = 0;
    struct dirent *entry;
    while ((entry = readdir(d))) if (isdigit(entry->d_name[0])) n++;
    closedir(d);
    return n;
}

static void snapshot(struct sample *s) {
    s->threads = count_threads();
    cpu_set_t mask;
    CPU_ZERO(&mask);
    s->affinity_mask = 0;
    if (sched_getaffinity(0,sizeof(mask),&mask)==0) {
        for (int i=0;i<CPU_SETSIZE;i++) if (CPU_ISSET(i,&mask)) {
            if (i>=4) { s->affinity_mask=-1; break; }
            s->affinity_mask |= 1<<i;
        }
    } else s->affinity_mask=-1;
    char line[4096], path[256];
    FILE *f = fopen("/proc/self/sched", "r");
    s->migrations = -1;
    if (f) {
        while (fgets(line, sizeof(line), f))
            if (!strncmp(line, "se.nr_migrations ", 17))
                s->migrations = strtol(strchr(line, ':')+1, 0, 10);
        fclose(f);
    }
    s->node0 = s->node1 = 0;
    f = fopen("/proc/self/numa_maps", "r");
    if (!f) s->node0 = s->node1 = -1;
    else {
        while (fgets(line, sizeof(line), f)) {
            if (!strstr(line, " anon=") || strstr(line," file=")) continue;
            const char *v = strstr(line, " N0=");
            if (v) s->node0 += strtol(v+4, 0, 10);
            v = strstr(line, " N1=");
            if (v) s->node1 += strtol(v+4, 0, 10);
        }
        fclose(f);
    }
    s->cpu = sched_getcpu();
    snprintf(path, sizeof(path), "/sys/devices/system/cpu/cpu%d/cpufreq/scaling_cur_freq", s->cpu);
    f = fopen(path, "r");
    s->mhz_khz = -1;
    if (f) { if (fscanf(f, "%ld", &s->mhz_khz)!=1) s->mhz_khz=-1; fclose(f); }
}

static int (*real_clock)(struct timeval *, void *);
static struct sample first;
static int calls;
static void light(struct sample *s) {
    struct timespec t;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t);
    s->thread_ns=(long long)t.tv_sec*1000000000LL+t.tv_nsec;
    getrusage(RUSAGE_THREAD,&s->usage);
}

int gettimeofday(struct timeval *tv, void *tz) {
    if (!real_clock) real_clock = dlsym(RTLD_NEXT,"gettimeofday");
    calls++;
    if (calls==1) {
        snapshot(&first);
        first.cpu=sched_getcpu();
        light(&first);
        return real_clock(tv,tz);
    }
    int rc = real_clock(tv,tz);
    if (calls==2) {
        struct sample last={0};
        int end_cpu=sched_getcpu();
        light(&last);
        snapshot(&last);
        fprintf(stderr,"PROBE %d %d %d %d %d %d %ld %ld %ld %ld %ld %ld %ld %ld %lld %ld %ld\n",
                first.cpu,end_cpu,first.affinity_mask,last.affinity_mask,first.threads,last.threads,first.migrations,last.migrations,
                first.node0,first.node1,last.node0,last.node1,first.mhz_khz,last.mhz_khz,
                last.thread_ns-first.thread_ns,last.usage.ru_nvcsw-first.usage.ru_nvcsw,
                last.usage.ru_nivcsw-first.usage.ru_nivcsw);
    }
    return rc;
}

