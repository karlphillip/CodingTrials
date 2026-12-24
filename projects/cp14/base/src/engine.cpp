#include "api.hpp"
#include <cmath>
Row Rate::push(std::span<const double> x) {
    Row out;
    for(double t=0;t<=double(x.size())-1;t+=double(num)/den){
        auto a=std::size_t(t);
        auto b=(a+1<x.size())?a+1:a;
        out.push_back(std::round(x[a]+(t-double(a))*(x[b]-x[a])));
    }
    return out;
}
