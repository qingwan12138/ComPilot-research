#include "Halide.h"
#include "function_2mm_MEDIUM_q1ek4_wrapper.h"
#include "tiramisu/utils.h"
#include <iostream>
#include <time.h>
#include <fstream>
#include <chrono>

using namespace std::chrono;
using namespace std;

int main(int, char **argv){


    double *c_b_A = (double*)malloc(210*180* sizeof(double));
    parallel_init_buffer(c_b_A, 210*180, (double)7);
    Halide::Buffer<double> b_A(c_b_A, 210,180);
    
    double *c_b_B = (double*)malloc(190*210* sizeof(double));
    parallel_init_buffer(c_b_B, 190*210, (double)10);
    Halide::Buffer<double> b_B(c_b_B, 190,210);
    
    double *c_b_C = (double*)malloc(220*190* sizeof(double));
    parallel_init_buffer(c_b_C, 220*190, (double)9);
    Halide::Buffer<double> b_C(c_b_C, 220,190);
    
    double *c_b_D = (double*)malloc(220*180* sizeof(double));
    parallel_init_buffer(c_b_D, 220*180, (double)5);
    Halide::Buffer<double> b_D(c_b_D, 220,180);
    

    // halide_set_num_threads(48); 

    TuneParams params = get_tune_params();
    setup_signal_handler();

    bool use_budget = (params.time_budget_ms > 0);
    int limit = 0;

    // Determine loop iteration limit.
    // If budget is unset, run exactly min_runs.
    // If budget is set, run up to max_runs, but correct for cases where max_runs < min_runs.
    if (!use_budget) {
        limit = params.min_runs;
    } else {
        limit = std::max(params.min_runs, params.max_runs);
    }

    double duration;
    auto total_start = std::chrono::high_resolution_clock::now();
    
    for (int i = 0; i < limit; ++i) {
        
        bool timer_active = false;

        // Initiate timeout logic only if the mandatory minimum runs are satisfied.
        if (use_budget && i >= params.min_runs) {
            
            auto now = std::chrono::high_resolution_clock::now();
            double total_elapsed_ms = std::chrono::duration_cast<std::chrono::nanoseconds>(now - total_start).count() / 1000000.0;
            double remaining_ms = params.time_budget_ms - total_elapsed_ms;

            // Abort if budget is exhausted between runs.
            if (remaining_ms <= 0.0) {
                break; 
            }
            
            // Ensure timer value is non-zero to prevent inadvertent disablement.
            if (remaining_ms < 0.001) remaining_ms = 0.001;
            
            set_execution_timer(remaining_ms);
            timer_active = true;
        }

        auto begin = std::chrono::high_resolution_clock::now();
        function_2mm_MEDIUM(b_A.raw_buffer(),b_B.raw_buffer(),b_C.raw_buffer(),b_D.raw_buffer());
        auto end = std::chrono::high_resolution_clock::now();

        // Disarm timer immediately post-execution to protect I/O operations.
        if (timer_active) {
            clear_execution_timer();
        }

        duration = std::chrono::duration_cast<std::chrono::nanoseconds>(end-begin).count() / (double)1000000;
        std::cout << duration << " " << std::flush;
    }

    std::cout << std::endl;
    return 0;
}