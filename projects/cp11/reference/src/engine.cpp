#include "api.hpp"
Frame::Frame(int width, int height, int pitch, std::span<const uint8_t> data) {
    bytes.reserve(width*height);
    for (int row=0; row<height; ++row) {
        auto first=data.begin()+row*pitch;
        bytes.insert(bytes.end(),first,first+width);
    }
}
int Frame::checksum() const {
    int acc=0;
    for (std::size_t i=0;i<bytes.size();++i)
        acc+=static_cast<int>(i+1)*bytes[i];
    return acc;
}
