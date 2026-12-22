#include "api.hpp"
void Inbox::post(int id,int seq,int v) {
    std::lock_guard lock(guard);
    if(!pending.contains(id) || pending[id].first < seq)
        pending[id]={seq,v};
}
Row Inbox::drain() {
    std::lock_guard lock(guard);
    Row out;
    for(auto [id,p]:pending) out.insert(out.end(),{double(id),double(p.first),double(p.second)});
    pending.clear();
    return out;
}
