#include "types.hpp"
#include <iostream>
#include <iomanip>
int main() {
    std::size_t n;
    while (std::cin>>n) {
        Row in(n);
        for(auto& d:in) if(!(std::cin>>d)) return 3;
        const auto row=solve(in);
        std::cout << row.size() << std::setprecision(17);
        for(auto d:row) std::cout << ' ' << d;
        std::cout << '\n';
    }
}
