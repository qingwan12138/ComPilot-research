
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

    std::string function_name = "function_2mm_MEDIUM_MsDFB";

    
    tiramisu::init("function_2mm_MEDIUM");

    // -------------------------------------------------------
    // Layer I
    // ------------------------------------------------------- 
     var i("i", 0, 180), j("j", 0, 220), k("k", 0, 210), l("l", 0, 190);

    //inputs
    input A("A", {i, k}, p_float64);
    input B("B", {k, l}, p_float64);
    input C("C", {l, j}, p_float64);
    input D("D", {i, j}, p_float64);
    input tmp("tmp", {i,l}, p_float64);
    
    //Computations
    computation tmp_init("tmp_init",{i,l}, 0.0);
    computation tmp_prod("tmp_prod",{i,l,k}, tmp(i,l) + A(i,k)*B(k,l)*1.5);

    computation D_beta("D_beta", {i,j}, D(i,j)*1.2);
    computation D_prod("D_prod", {i,j,l}, D(i,j)+tmp(i,l)*C(l,j));

    // -------------------------------------------------------
    // Layer II
    // -------------------------------------------------------
    tmp_init.then(tmp_prod,l)
            .then(D_beta, computation::root)
            .then(D_prod, j);
    
    // -------------------------------------------------------
    // Layer III
    // -------------------------------------------------------
    //Input Buffers
    buffer b_A("b_A", {180,210}, p_float64, a_input);
    buffer b_B("b_B", {210,190}, p_float64, a_input);
    buffer b_C("b_C", {190,220}, p_float64, a_input);
    buffer b_D("b_D", {180,220}, p_float64, a_output);
    buffer b_tmp("b_tmp", {180,190}, p_float64, a_temporary);

    //Store inputs
    A.store_in(&b_A);
    B.store_in(&b_B);
    C.store_in(&b_C);
    D.store_in(&b_D);
    tmp.store_in(&b_tmp);

    //Store computations
    tmp_init.store_in(&b_tmp);
    tmp_prod.store_in(&b_tmp, {i,l});
    D_beta.store_in(&b_D);
    D_prod.store_in(&b_D, {i,j});
   

    // -------------------------------------------------------
    // Code Generation
    // -------------------------------------------------------
    

    schedule_str_to_result_str(function_name, schedule_str, operation, {&b_A, &b_B, &b_C, &b_D});
    return 0;
}
