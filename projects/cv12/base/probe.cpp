#include "api.hpp"
Row solve(const Row& x) {
    Mapping m{{int(x[0]),int(x[1])},{int(x[2]),int(x[3])},{int(x[4]),int(x[5])}};
    std::vector<Box> boxes;
    for(std::size_t i=6;i<x.size();i+=5)
        boxes.push_back({int(x[i]),x[i+1],x[i+2],x[i+3],x[i+4]});
    Row out;
    for(Box b:restore(m,boxes)) out.insert(out.end(),{double(b.label),b.x0,b.y0,b.x1,b.y1});
    return out;
}
