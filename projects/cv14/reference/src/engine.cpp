#include "api.hpp"
#include <cmath>
#include <cstddef>
#include <limits>
Row align_depth(const Rig& r,const Row& data){
    if(r.w<1 || r.h<1 || r.pitch<r.w || static_cast<std::size_t>(r.h)>data.size()/r.pitch) return {};
    const auto width=static_cast<std::size_t>(r.w);
    Row output(width*r.h,-1), nearest(output.size(),std::numeric_limits<double>::infinity());
    for(int y=0;y<r.h;++y) for(int x=0;x<r.w;++x){
        const auto row=static_cast<std::size_t>(y);
        double raw=data[row*r.pitch+x], z=raw+r.tz;
        if(raw<=0 || z<=0) continue;
        int u=int(std::floor(((x-r.cx)*raw+r.fx*r.tx)/z+r.cx+0.5));
        int v=int(std::floor(((y-r.cy)*raw+r.fy*r.ty)/z+r.cy+0.5));
        if(u<0 || v<0 || u>=r.w || v>=r.h) continue;
        const auto p=v*width+u;
        if(z<nearest[p]){
            nearest[p]=z;
            output[p]=row*width+x;
        }
    }
    return output;
}
