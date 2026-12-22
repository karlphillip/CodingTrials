#pragma once
#include "types.hpp"
#include <map>
#include <mutex>
#include <utility>
class Inbox {
    std::mutex guard;
    std::map<int,std::pair<int,int>> pending;
public:
    void post(int stream,int sequence,int value);
    Row drain();
};
