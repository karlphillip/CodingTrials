#include "api.hpp"
#include <cmath>
#include <limits>
Row align_depth(const Rig& r,const Row& data){
    Row output(r.w*r.h,-1), nearest(output.size(),std::numeric_limits<double>::infinity());
    for(int y=0;y<r.h;++y) for(int x=0;x<r.w;++x){
        double raw=data[y*r.pitch+x], z=raw+r.tz;
        if(raw<=0 || z<=0) continue;
        int u=int(std::floor(((x-r.cx)*raw+r.fx*r.tx)/z+r.cx+0.5));
        int v=int(std::floor(((y-r.cy)*raw+r.fy*r.ty)/z+r.cy+0.5));
        if(u<0 || v<0 || u>=r.w || v>=r.h) continue;
        int p=v*r.w+u;
        if(z<nearest[p]){
            nearest[p]=z;
            output[p]=y*r.w+x;
        }
    }
    return output;
}
