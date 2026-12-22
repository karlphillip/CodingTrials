#include "api.hpp"
Vec screen(const Eye& e,Vec origin,Vec offset){
    Vec p{};
    for(int i=0;i<3;++i)
        for(int k=0;k<3;++k)
            p[i]+=e.rows[i][k]*((origin[k]-e.position[k])+offset[k]);
    if(p[2]<e.nearZ) return {-1,-1,-1};
    return {e.cx+e.fx*p[0]/p[2],e.cy-e.fy*p[1]/p[2],p[2]};
}
