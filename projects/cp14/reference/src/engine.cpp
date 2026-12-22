#include "api.hpp"
#include <cmath>
Row Rate::push(std::span<const double> x) {
    Row out;
    for (double value:x) {
        while(next<=index*den){
            const auto back=index*den-next;
            auto weighted=back*previous+(den-back)*value;
            out.push_back(std::round(weighted/den));
            next+=num;
        }
        ++index;
        previous=value;
    }
    return out;
}
