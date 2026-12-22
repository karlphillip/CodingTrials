#include "api.hpp"
Row solve(const Row& x){
    auto vec=[&](std::size_t i)->Vec{return {x[i],x[i+1],x[i+2]};};
    Eye e{vec(0),{vec(3),vec(6),vec(9)},x[12],x[13],x[14],x[15],x[16]};
    Row out;
    for(std::size_t i=17;i<x.size();i+=6){
        auto v=screen(e,vec(i),vec(i+3));
        out.insert(out.end(),v.begin(),v.end());
    }
    return out;
}
