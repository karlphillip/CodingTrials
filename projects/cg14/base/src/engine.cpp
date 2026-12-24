#include "api.hpp"
Row clip(std::vector<Vertex> poly){
    Row out;
    for(auto [x,y,z,w,u]:poly){
        if(x < -w || x>w || y < -w || y>w || z<0 || z>w) return {};
        out.insert(out.end(),{x/w,y/w,z/w,1/w,u/w});
    }
    return out;
}
