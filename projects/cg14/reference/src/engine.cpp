#include "api.hpp"
Row clip(std::vector<Vertex> poly){
    for(int plane=0;plane<6 && !poly.empty();++plane){
        auto dist=[plane](const Vertex& v){
            if(plane==4) return v[2];
            return v[3]+(plane%2?-1:1)*v[plane/2];
        };
        std::vector<Vertex> next;
        Vertex a=poly.back();
        for(const auto& b:poly){
            double s=dist(a),t=dist(b);
            if((s<0 && t>0)||(s>0 && t<0)){
                Vertex q{};
                for(int j=0;j<5;++j) q[j]=a[j]+s/(s-t)*(b[j]-a[j]);
                next.push_back(q);
            }
            if(t>=0) next.push_back(b);
            a=b;
        }
        poly.swap(next);
    }
    Row out;
    for(auto [x,y,z,w,u]:poly) out.insert(out.end(),{x/w,y/w,z/w,1/w,u/w});
    return out;
}
