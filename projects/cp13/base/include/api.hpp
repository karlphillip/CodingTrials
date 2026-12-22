#pragma once
#include "types.hpp"
#include <map>
class Arena {
    int limit, high=0;
    struct Block { int start, length; };
    std::map<int, Block> active;
public:
    explicit Arena(int capacity):limit(capacity){}
    int allocate(int id,int size,int alignment);
    int release(int id);
};
