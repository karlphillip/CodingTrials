#include "api.hpp"
Row solve(const Row& x) {
    Rate rate{int(x[0]),int(x[1])};
    Row out;
    std::size_t pos=2;
    while(pos<x.size()) {
        auto count=std::size_t(x[pos++]);
        auto batch=rate.push(std::span{x}.subspan(pos,count));
        out.insert(out.end(),batch.begin(),batch.end());
        pos+=count;
        out.push_back(-99999);
    }
    return out;
}
