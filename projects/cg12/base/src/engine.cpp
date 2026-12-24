#include "api.hpp"
Vec screen(const Eye& e,Vec origin,Vec offset){
    Vec p{};
    for(int i=0;i<3;i++)
        p[i]=float(origin[i]+offset[i])-float(e.position[i]);
    if(p[2]<=e.nearZ) return {-1,-1,-1};
    return {e.cx+e.fx*p[0]/p[2],e.cy-e.fy*p[1]/p[2],p[2]};
}
