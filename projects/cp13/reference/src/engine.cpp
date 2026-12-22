#include "api.hpp"
#include <algorithm>
int Arena::allocate(int id,int size,int alignment) {
    if(active.contains(id)) return -1;
    std::vector<Block> used;
    for(auto& [key, b]:active) used.push_back(b);
    std::sort(used.begin(),used.end(),[](auto a,auto b){return a.start<b.start;});
    int cursor=0;
    for(auto b:used){
        if(size<=b.start-cursor) break;
        cursor=(b.start+b.length+alignment-1)/alignment*alignment;
    }
    if(size>limit-cursor) return -1;
    active.emplace(id,Block{cursor,size});
    return cursor;
}
int Arena::release(int id) {
    auto it=active.find(id);
    if(it==active.end()) return -1;
    int pos=it->second.start;
    active.erase(it);
    return pos;
}
