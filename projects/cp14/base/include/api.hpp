#pragma once
#include "types.hpp"
#include <span>
class Rate {
    int num, den;
public:
    Rate(int n,int d): num(n),den(d) {}
    Row push(std::span<const double> samples);
};
