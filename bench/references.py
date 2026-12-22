"""Trusted C++20 fixtures. These never enter the endpoint request."""
CPP = {
"cp01": """#include <vector>
std::vector<int> unwrap(std::vector<int> ticks) {
    std::vector<int> out;
    int prev=0, total=0;
    for(int t: ticks) {
        int delta=t-prev;
        if(!out.empty()) {
            if(delta >= 32768) delta-=65536;
            if(delta < -32768) delta+=65536;
        }
        total+=delta;
        out.push_back(total);
        prev=t;
    }
    return out;
}""",
"cp02": """#include <vector>
#include <deque>
std::vector<int> ring(int capacity, std::vector<int> ops) {
    std::deque<int> q;
    std::vector<int> a;
    for(int x:ops) {
        if(x==-2) a.push_back(q.size());
        else if(x==-1) {
            a.push_back(q.empty() ? -1 : q.front());
            if(!q.empty()) q.pop_front();
        } else if(capacity) {
            if(int(q.size())==capacity) q.pop_front(); // evict
            q.push_back(x);
        }
    }
    return a;
}""",
"cp03": """#include <vector>
std::vector<int> sums16(int w, int h, int stride, std::vector<int> buf) {
    std::vector<int> out(h);
    for(int y=0;y<h;++y) for(int x=0;x<w;++x) {
        int j=y*stride+2*x;
        out[y]+=buf[j]+(buf[j+1]<<8);
    }
    return out;
}""",
"cp04": """#include <vector>
#include <algorithm>
std::vector<int> cache_misses(int capacity, std::vector<int> keys) {
    std::vector<int> q, out;
    for(int i=0;i<int(keys.size());++i) {
        auto it=std::find(q.begin(),q.end(),keys[i]);
        if(it==q.end()) out.push_back(i);
        else q.erase(it);
        q.push_back(keys[i]);
        if(int(q.size())>capacity) q.erase(q.begin());
    }
    return out;
}""",
"cp05": """#include <vector>
#include <tuple>
#include <algorithm>
std::vector<int> schedule(std::vector<int> jobs) {
    const int n=jobs.size()/3;
    int t=0;
    std::vector<int> done(n,-1);
    auto key=[&](int i){ return std::tuple(jobs[3*i+2],jobs[3*i],i); };
    for(int j=0;j<n;++j) {
        int next=1000000, k=-1;
        for(int i=0;i<n;++i) if(done[i]<0) next=std::min(next,jobs[3*i]);
        t=std::max(t,next);
        for(int i=0;i<n;++i)
            if(done[i]<0 && jobs[3*i]<=t && (k<0 || key(i)<key(k))) k=i;
        done[k]=(t+=jobs[3*k+1]);
    }
    return done;
}""",
"cp06": """#include <vector>
#include <deque>
std::vector<int> peak_index(std::vector<int> values, int width) {
    std::vector<int> out;
    std::deque<int> q;
    for(int i=0;i<int(values.size());++i) {
        while(!q.empty() && q.front()<=i-width) q.pop_front();
        while(!q.empty() && values[q.back()] <= values[i]) q.pop_back();
        q.push_back(i);
        if(i+1>=width) out.push_back(q.front());
    }
    return out;
}""",
"cv04": """#include <vector>
std::vector<double> project(std::vector<double> points, std::vector<double> camera) {
    auto& c=camera;
    std::vector<double> out;
    for(unsigned i=0;i<points.size();i+=3) {
        double z=points[i+2];
        if(z<=0) {out.insert(out.end(),{-1,-1}); continue;}
        double x=points[i]/z,y=points[i+1]/z,r=x*x+y*y,f=1+c[4]*r+c[5]*r*r;
        out.push_back(c[0]*(x*f+2*c[6]*x*y+c[7]*(r+2*x*x))+c[2]);
        out.push_back(c[1]*(y*f+c[6]*(r+2*y*y)+2*c[7]*x*y)+c[3]);
    }
    return out;
}""",
"cv05": """#include <vector>
std::vector<int> sobel(int w, int h, std::vector<int> image) {
    auto reflect=[](int a,int n) {
        if(n==1) return 0;
        if (a<0) return 1;
        return a==n ? n-2 : a;
    };
    std::vector<int> out;
    for(int y=0;y<h;++y) for(int x=0;x<w;++x) {
        int dx=0,dy=0;
        for(int j=-1;j<=1;++j) for(int i=-1;i<=1;++i) {
            int v=image[reflect(y+j,h)*w+reflect(x+i,w)];
            dx+=i*(j ? 1:2)*v;
            dy+=j*(i ? 1:2)*v;
        }
        out.push_back(dx);
        out.push_back(dy);
    }
    return out;
}""",
"cv06": """#include <vector>
#include <cstdlib>
std::vector<int> stereo(int w, int h, std::vector<int> left, std::vector<int> right, int limit) {
    std::vector<int> out(w*h,-1);
    for(int y=1;y<h-1;++y) for(int x=1;x<w-1;++x) {
        int best=3000;
        for(int d=0;d<=limit && x-d>=1;++d) {
            int cost=0;
            for(int j=y-1;j<=y+1;++j) for(int i=x-1;i<=x+1;++i)
                cost+=std::abs(left[j*w+i]-right[j*w+i-d]);
            if(cost < best) {best=cost; out[y*w+x]=d;}
        }
    }
    return out;
}""",
"cg04": """#include <vector>
#include <limits>
#include <algorithm>
std::vector<double> ray_box(std::vector<double> box, std::vector<double> rays) {
    std::vector<double> out;
    for(unsigned i=0;i<rays.size();i+=6) {
        double lo=0,hi=std::numeric_limits<double>::infinity();
        for(int j=0;j<3;++j) {
            double o=rays[i+j], d=rays[i+j+3];
            if(d==0) {
                if(o<box[j] || o>box[j+3]) hi=-1;
            } else {
                double a=(box[j]-o)/d,b=(box[j+3]-o)/d;
                if(d<0) std::swap(a,b);
                lo=std::max(lo,a); hi=std::min(hi,b);
            }
        }
        if(lo<=hi) out.insert(out.end(),{lo,hi});
        else out.insert(out.end(),{-1,-1});
    }
    return out;
}""",
"cg05": """#include <vector>
std::vector<double> perspective(std::vector<double> vertices, std::vector<double> weights) {
    std::vector<double> out;
    for(unsigned i=0;i<weights.size();i+=3) {
        double u=0,v=0,w=0;
        for(int j=0;j<3;++j) {
            double f=weights[i+j]/vertices[3*j];
            u+=f*vertices[3*j+1]; v+=f*vertices[3*j+2]; w+=f;
        }
        out.insert(out.end(),{u/w,v/w});
    }
    return out;
}""",
"cg06": """#include <vector>
#include <limits>
std::vector<int> zbuffer(int w, int h, std::vector<int> triangles) {
    std::vector<int> out(w*h,-1);
    std::vector<double> best(w*h,std::numeric_limits<double>::infinity());
    for(unsigned k=0;k<triangles.size();k+=9) {
        auto t=triangles.data()+k;
        auto edge=[&](int i,int j,double x,double y){
            return (t[3*j]-t[3*i])*(y-t[3*i+1])-(t[3*j+1]-t[3*i+1])*(x-t[3*i]);
        };
        double area=edge(0,1,t[6],t[7]);
        if(area==0) continue;
        for(int p=0;p<w*h;++p) {
            double x=p%w+0.5,y=p/w+0.5;
            double a=edge(1,2,x,y),b=edge(2,0,x,y),c=edge(0,1,x,y);
            if(a*area<0 || b*area<0 || c*area<0) continue;
            double depth=(a*t[2]+b*t[5]+c*t[8])/area;
            if(depth < best[p]) {best[p]=depth; out[p]=k/9;}
        }
    }
    return out;
}"""
}
