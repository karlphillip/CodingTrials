#include "api.hpp"
Frame::Frame(int width, int height, int pitch, std::span<const uint8_t> data)
    : w(width), h(height), stride(pitch), bytes(data) {}

int Frame::checksum() const {
    int value=0;
    for (int y=0;y<h;++y)
        for (int x=0;x<w;++x) value += bytes[y*stride+x]*(y*w+x+1);
    return value;
}
