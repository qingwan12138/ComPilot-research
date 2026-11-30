#define _GNU_SOURCE
#include <sched.h>
#include <pthread.h>
#include <dlfcn.h>
#include <stdlib.h>
#include <stdio.h>
#include <unistd.h>
#include <stdatomic.h>
struct launch { void *(*fn)(void*); void *arg; int slot; };
static int ids[4]; static atomic_int counter;
static void pin(int slot){
 cpu_set_t s; CPU_ZERO(&s); CPU_SET(ids[slot],&s);
 if(sched_setaffinity(0,sizeof s,&s)||sched_getaffinity(0,sizeof s,&s)||CPU_COUNT(&s)!=1||!CPU_ISSET(ids[slot],&s)) _exit(112);
 
}
__attribute__((constructor)) static void init(void){
 if(sscanf(getenv("PIN_CPUS"),"%d,%d,%d,%d",ids,ids+1,ids+2,ids+3)!=4)_exit(111);
 pin(0);
}
static void *start(void *v){struct launch a=*(struct launch*)v; free(v);pin(a.slot);return a.fn(a.arg);}
int pthread_create(pthread_t*t,const pthread_attr_t*a,void*(*fn)(void*),void*arg){
 int (*real)(pthread_t*,const pthread_attr_t*,void*(*)(void*),void*)=dlsym(RTLD_NEXT,"pthread_create");
 int slot=atomic_fetch_add(&counter,1)+1;if(slot>3)_exit(113);
 struct launch *v=malloc(sizeof *v);*v=(struct launch){fn,arg,slot};
 pthread_attr_t copy; if(a) copy=*a; else pthread_attr_init(&copy);
 cpu_set_t s; CPU_ZERO(&s); CPU_SET(ids[slot],&s);
 if(a) return real(t,a,start,v);
 if(pthread_attr_setaffinity_np(&copy,sizeof s,&s))_exit(114);
 int rc=real(t,&copy,start,v); pthread_attr_destroy(&copy); return rc;
}
