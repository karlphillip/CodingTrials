#include "api.hpp"
#include <thread>
#include <barrier>
Row solve(const Row& x) {
    Inbox box;
    Row out;
    int start=1;
    for(int round=0;round<int(x[0]);++round){
        int n=int(x[start++]);
        std::barrier ready(2);
        auto send=[&](int side){
            ready.arrive_and_wait();
            for(int i=side;i<n;i+=2){
                int j=start+3*i;
                box.post(int(x[j]),int(x[j+1]),int(x[j+2]));
            }
        };
        std::jthread a(send,0),b(send,1);
        a.join(); b.join();
        start+=3*n;
        auto batch=box.drain();
        out.insert(out.end(),batch.begin(),batch.end());
        out.push_back(-1);
    }
    return out;
}
