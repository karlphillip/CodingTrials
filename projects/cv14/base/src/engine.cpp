#include "api.hpp"
#include <cstddef>
Row align_depth(const Rig& r,const Row& data){
    if(r.w<1 || r.h<1 || r.pitch<r.w || static_cast<std::size_t>(r.h)>data.size()/r.pitch) return {};
    Row output(static_cast<std::size_t>(r.w)*r.h,-1);
    for(std::size_t id=0;id<output.size();++id) if(data[id]>0) output[id]=id;
    return output;
}
