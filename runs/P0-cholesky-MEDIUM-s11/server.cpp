
#include <tiramisu/tiramisu.h>
#include <TiraLibCPP/actions.h>
#include <TiraLibCPP/utils.h>

using namespace tiramisu;

int main(int argc, char *argv[])
{
    // check the number of arguemnts is 2 or 3
    assert(argc == 1 || argc == 2 || argc == 3 && "Invalid number of arguments");
    // get the operation to perform
    Operation operation = Operation::legality;

    if (argc >= 2)
    {
        operation = get_operation_from_string(argv[1]);
    }
    // get the schedule string if provided
    std::string schedule_str = "";
    if (argc == 3)
        schedule_str = argv[2];

    std::string function_name = "function_cholesky_MEDIUM_QABV1";

    
    tiramisu::init("function_cholesky_MEDIUM");

    // -------------------------------------------------------
    // Layer I
    // ------------------------------------------------------- 

    //Iteration variables    
    var i("i"), j("j"), k("k"), l("l"), m("m");
    

    //inputs
    input A("A", {i, i}, p_float64);


    //Computations
    computation A_sub("{A_sub[i,j,k]: 0<=i<400 and 0<=j<i and 0<=k<j}", expr(), true, p_float64, global::get_implicit_function());
    A_sub.set_expression(A(i,j) - A(i,k)*A(j,k));
    computation A_div("{A_div[i,j]: 0<=i<400 and 0<=j<i}", expr(), true, p_float64, global::get_implicit_function());
    A_div.set_expression(A(i,j)/A(j,j));
    computation A_diag("{A_diag[i,k]: 0<=i<400 and 0<=k<i}", expr(), true, p_float64, global::get_implicit_function());
    A_diag.set_expression(A(i,i) - A(i,k)*A(i,k));
    computation A_out("{A_out[i]: 0<=i<400}", expr(), true, p_float64, global::get_implicit_function());
    A_out.set_expression(expr(o_sqrt, A(i,i)));

    
    // -------------------------------------------------------
    // Layer II
    // -------------------------------------------------------
    A_sub.then(A_div,j)
         .then(A_diag, i)
         .then(A_out, i);

    // -------------------------------------------------------
    // Layer III
    // -------------------------------------------------------
    //Input Buffers
    buffer b_A("b_A", {400,400}, p_float64, a_output);    

    //Store inputs
    A.store_in(&b_A);    

    //Store computations
    A_sub.store_in(&b_A, {i,j});
    A_div.store_in(&b_A);
    A_diag.store_in(&b_A, {i,i});
    A_out.store_in(&b_A,{i,i});

    // -------------------------------------------------------
    // Code Generation
    // -------------------------------------------------------
    

    schedule_str_to_result_str(function_name, schedule_str, operation, {&b_A});
    return 0;
}
