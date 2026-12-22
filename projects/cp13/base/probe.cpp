#include "api.hpp"
Row solve(const Row& x) {
    Arena a{int(x[0])};
    Row out;
    for (std::size_t i=1;i<x.size();i+=4)
        out.push_back(x[i]==1?a.allocate(int(x[i+1]),int(x[i+2]),int(x[i+3])):a.release(int(x[i+1])));
    return out;
}
