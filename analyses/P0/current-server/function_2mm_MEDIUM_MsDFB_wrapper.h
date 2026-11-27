#include <tiramisu/utils.h>
#include <sys/time.h>
#include <unistd.h>
#include <signal.h>
#include <cstdlib>
#include <algorithm>
#include <vector>
#include <string>
#include <limits>
#include <iostream>

#define NB_THREAD_INIT 48

struct args {
    double *buf;
    unsigned long long int part_start;
    unsigned long long int part_end;
    double value;
};

// Configuration parameters for execution scheduling
struct TuneParams {
    int min_runs;
    int max_runs;
    double time_budget_ms; // -1.0 indicates no budget constraint
};

void *init_part(void *params)
{
   double *buffer = ((struct args*) params)->buf;
   unsigned long long int start = ((struct args*) params)->part_start;
   unsigned long long int end = ((struct args*) params)->part_end;
   double val = ((struct args*) params)->value;
   for (unsigned long long int k = start; k < end; k++){
       buffer[k]=val;
   }
   pthread_exit(NULL);
}

void parallel_init_buffer(double* buf, unsigned long long int size, double value){
    pthread_t threads[NB_THREAD_INIT];
    struct args params[NB_THREAD_INIT];
    for (int i = 0; i < NB_THREAD_INIT; i++) {
        unsigned long long int start = i*size/NB_THREAD_INIT;
        unsigned long long int end = std::min((i+1)*size/NB_THREAD_INIT, size);
        params[i] = (struct args){buf, start, end, value};
        pthread_create(&threads[i], NULL, init_part, (void*)&(params[i]));
    }
    for (int i = 0; i < NB_THREAD_INIT; i++)
        pthread_join(threads[i], NULL);
    return;
}

#ifdef __cplusplus
extern "C" {
#endif
int function_2mm_MEDIUM(halide_buffer_t *b_A,halide_buffer_t *b_B,halide_buffer_t *b_C,halide_buffer_t *b_D);
#ifdef __cplusplus
}  // extern "C"
#endif

// Parses environment variables to configure tuning parameters
TuneParams get_tune_params() {
    TuneParams params;

    // Parse MIN_RUNS. Defaults to 0 if undefined.
    const char* min_runs_env = std::getenv("MIN_RUNS");
    params.min_runs = (min_runs_env != nullptr) ? std::stoi(min_runs_env) : 0;

    // Parse TIME_BUDGET. Defaults to -1.0 (infinite) if undefined.
    const char* budget_env = std::getenv("TIME_BUDGET");
    if (budget_env != nullptr) {
        params.time_budget_ms = std::stof(budget_env);
    } else {
        params.time_budget_ms = -1.0; 
    }

    // Parse MAX_RUNS. Defaults to INT_MAX if undefined or "inf".
    const char* max_runs_env = std::getenv("MAX_RUNS");
    if (max_runs_env != nullptr && std::string(max_runs_env) != "inf") {
        params.max_runs = std::stoi(max_runs_env);
    } else {
        params.max_runs = std::numeric_limits<int>::max();
    }
    
    return params;
}

// Handler for SIGALRM.
// Invokes _exit() to immediately terminate the process when the time budget is exceeded.
// Partial results have already been flushed to stdout.
void timer_handler(int signum) {
    _exit(0); 
}

// Configures the SIGALRM handler.
void setup_signal_handler() {
    struct sigaction sa;
    sa.sa_handler = timer_handler;
    sigemptyset(&sa.sa_mask);
    sa.sa_flags = 0;
    sigaction(SIGALRM, &sa, NULL);
}

// Arms the OS timer for the specified duration (milliseconds).
void set_execution_timer(double time_left_ms) {
    if (time_left_ms <= 0) return;

    struct itimerval timer;
    long seconds = (long)(time_left_ms / 1000.0);
    long useconds = (long)((time_left_ms - (seconds * 1000.0)) * 1000.0);

    timer.it_value.tv_sec = seconds;
    timer.it_value.tv_usec = useconds;
    
    // Non-repeating timer
    timer.it_interval.tv_sec = 0;
    timer.it_interval.tv_usec = 0;

    setitimer(ITIMER_REAL, &timer, NULL);
}

// Disarms the OS timer to prevent interruption during non-execution phases.
void clear_execution_timer() {
    struct itimerval timer;
    timer.it_value.tv_sec = 0;
    timer.it_value.tv_usec = 0;
    timer.it_interval.tv_sec = 0;
    timer.it_interval.tv_usec = 0;
    setitimer(ITIMER_REAL, &timer, NULL);
}
