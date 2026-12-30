#include "api.hpp"
#include <cstddef>
Frame::Frame(int width, int height, int pitch, std::span<const uint8_t> data) {
    if (width<1 || width>16 || height<1 || height>16 || pitch<width || pitch>20) return;
    const auto rows=static_cast<std::size_t>(height);
    if (rows>data.size()/pitch) return;
    bytes.reserve(rows*width);
    for (std::size_t row=0; row<rows; ++row) {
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
