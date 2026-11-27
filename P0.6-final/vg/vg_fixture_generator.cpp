#include <tiramisu/tiramisu.h>
using namespace tiramisu;

// Two equal-sized, independent 3-D nests. Extents alone cannot distinguish axes.
int main(int argc, char **argv)
{
    tiramisu::init("vg_fixture");
    var i("i",0,24), j("j",0,24), k("k",0,24);
    input X("X",{i,j,k},p_float64);
    computation first("first",{i,j,k},X(i,j,k)+1.0);
    computation second("second",{i,j,k},X(i,j,k)*2.0);
    first.then(second,computation::root);
    buffer b_X("b_X", {24,24,24}, p_float64, a_input);
    buffer b_first("b_first", {24,24,24}, p_float64, a_output);
    buffer b_second("b_second", {24,24,24}, p_float64, a_output);
    X.store_in(&b_X);
    first.store_in(&b_first);
    second.store_in(&b_second);
    tiramisu::codegen({&b_X, &b_first, &b_second}, "vg_fixture.o");
    return 0;
}
