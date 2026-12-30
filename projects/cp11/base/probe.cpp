#include "api.hpp"
#include <thread>
#include <algorithm>
#include <cstddef>
Row solve(const Row& x) {
    if (x.size()<4) return {};
    int w=int(x[0]), h=int(x[1]), pitch=int(x[2]), n=int(x[3]);
    if (w<1 || w>16 || h<1 || h>16 || pitch<w || pitch>20 || n<0) return {};
    const auto frame_size=static_cast<std::size_t>(h)*pitch;
    if (static_cast<std::size_t>(n)>(x.size()-4)/frame_size) return {};
    std::vector<uint8_t> buf(frame_size);
    auto source=x.begin()+4;
    std::vector<Frame> queued;
    for (int k=0; k<n; ++k) {
        std::copy_n(source, frame_size, buf.begin());
        source+=frame_size;
        queued.emplace_back(w,h,pitch,buf);
    }
    Row out;
    std::jthread consumer([&]{
        for (const auto& frame:queued) out.push_back(frame.checksum());
    });
    consumer.join();
    return out;
}
