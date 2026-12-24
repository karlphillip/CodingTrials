#include "api.hpp"
Row solve(const Row& v){
    Rig r{int(v[0]),int(v[1]),int(v[2]),v[3],v[4],v[5],v[6],v[7],v[8],v[9]};
    return align_depth(r,Row(v.begin()+10,v.end()));
}
