#include "api.hpp"
Row solve(const Row& x) {
    std::vector<Vertex> p;
    for(int i=0;i<15;i+=5) p.push_back({x[i],x[i+1],x[i+2],x[i+3],x[i+4]});
    return clip(p);
}
