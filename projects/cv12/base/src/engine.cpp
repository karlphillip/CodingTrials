#include "api.hpp"
std::vector<Box> restore(Mapping m,const std::vector<Box>& input) {
    auto boxes=input;
    double scale=double(m.original.w)/m.resized.w;
    for(auto& b:boxes){
        b.x0*=scale; b.x1*=scale;
        b.y0*=scale; b.y1*=scale;
    }
    return boxes;
}
