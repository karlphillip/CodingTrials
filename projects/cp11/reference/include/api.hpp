#pragma once
#include "types.hpp"
#include <cstdint>
#include <span>

class Frame {
    std::vector<uint8_t> bytes;
public:
    Frame(int width, int height, int pitch, std::span<const uint8_t> data);
    int checksum() const;
};
