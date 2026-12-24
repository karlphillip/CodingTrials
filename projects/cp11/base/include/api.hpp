#pragma once
#include "types.hpp"
#include <cstdint>
#include <span>

class Frame {
    int w, h, stride;
    std::span<const uint8_t> bytes;
public:
    Frame(int width, int height, int pitch, std::span<const uint8_t> data);
    int checksum() const;
};
