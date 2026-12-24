#pragma once
#include "types.hpp"
#include <span>
class Rate {
    int num, den;
    long long next=0,index=0;
    double previous=0;
public:
    Rate(int n,int d): num(n),den(d) {}
    Row push(std::span<const double> samples);
};
