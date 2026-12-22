#include "api.hpp"
#include <thread>
#include <algorithm>
Row solve(const Row& x) {
    int w=int(x[0]), h=int(x[1]), pitch=int(x[2]), n=int(x[3]);
    std::vector<uint8_t> buf(h*pitch);
    std::vector<Frame> queued;
    for (int k=0; k<n; ++k) {
        std::copy_n(x.begin()+4+k*h*pitch, h*pitch, buf.begin());
        queued.emplace_back(w,h,pitch,buf);
    }
    Row out;
    std::jthread consumer([&]{
        for (const auto& frame:queued) out.push_back(frame.checksum());
    });
    consumer.join();
    return out;
}
