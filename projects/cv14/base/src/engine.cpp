#include "api.hpp"
Row align_depth(const Rig& r,const Row& data){
    Row output(r.w*r.h,-1);
    for(int id=0;id<r.w*r.h;++id) if(data[id]>0) output[id]=id;
    return output;
}
