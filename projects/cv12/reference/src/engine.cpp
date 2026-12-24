#include "api.hpp"
#include <algorithm>
std::vector<Box> restore(Mapping m,const std::vector<Box>& input) {
    auto unpad=[](double v,int canvas,int resized,int orig){
        double q=(v-(canvas-resized)/2)*orig/resized;
        return std::clamp(q,0.0,double(orig));
    };
    auto x=[&](double v){return unpad(v,m.canvas.w,m.resized.w,m.original.w);};
    auto y=[&](double v){return unpad(v,m.canvas.h,m.resized.h,m.original.h);};
    std::vector<Box> out;
    for(auto b:input){
        Box a{b.label,x(b.x0),y(b.y0),x(b.x1),y(b.y1)};
        if(a.x0<a.x1 && a.y0<a.y1) out.push_back(a);
    }
    return out;
}
