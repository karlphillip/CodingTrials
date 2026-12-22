#include "api.hpp"
int Arena::allocate(int id,int size,int alignment) {
    int start=(high+alignment-1)/alignment*alignment;
    if (size>limit-start) return -1;
    high=start+size;
    active[id]={start,size};
    return start;
}
int Arena::release(int id) {
    if (!active.contains(id)) return -1;
    auto b=active.at(id);
    active.erase(id);
    return b.start;
}
