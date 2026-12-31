from controller.collection_tasks import graphics


from itertools import product


def cases():
    for k in range(28):
        mode = k % 7
        tree = []
        for i, p in enumerate([-1, 0, 1, 1, 3, 0]):
            tree.extend(
                [
                    p,
                    -1 if k >= 4 and k % 7 and (i + k) % 2 else 1,
                    (i - k) % 5 - 2 if k >= 4 and k % 7 else 0,
                    k - i,
                    i,
                    2 * i,
                ]
            )
        edits = [[], [1, 5], [2, 0, 3, -1], [4, 2], [5, 4, 1, 5], [3, -2, 4, 0], [1, -2, 2, 5]][mode]
        if k in (8, 15, 22):
            # A sheared leaf under parents with zero shear isolates the box extent.
            tree[2::6] = [0, 0, 3, 0, 0, 0]
        yield tree + edits


def oracle(row):
    nodes = [row[i : i + 6] for i in range(0, 36, 6)]

    def point(i, x, y, z):
        while i != -1:
            i, s, h, u, v, w = nodes[i]
            x, y, z = s * x + u, y + v, z + h * x + w
        return x, y, z

    parent = [n[0] for n in nodes]
    for i, p in zip(row[36::2], row[37::2]):
        parent[i] = p

    def chain(i):
        path = []
        while i != -1:
            if i in path or parent[i] == -2:
                return []
            path.append(i)
            i = parent[i]
        return path

    ok = all(p == -2 or chain(i) for i, p in enumerate(parent))
    if not ok:
        parent = [n[0] for n in nodes]
    ans = [int(ok)]
    for i, p in enumerate(parent):
        ans.append(p)
        if p == -2:
            continue

        def local(t):
            x, y, z = point(i, t, 0, 0)
            a, b, c = point(p, 0, 0, 0)
            d, e, f = point(p, 1, 0, 0)
            u = (x - a) * (d - a)
            return u, y - b, z - c - u * (f - c)

        u, v, w = local(0)
        x, y, z = local(1)
        corners = [point(j, *c) for j in range(6) if i in chain(j) for c in product((-1, 1), repeat=3)]
        ans.extend([x - u, z - w, u, v, w])
        ans.extend(op(axis) for op in (min, max) for axis in zip(*corners))
    return ans


SPEC = """
Six nodes, each [parent,s,h,u,v,w] maps (x,y,z) to (s*x+u,y+v,z+h*x+w)
in parent coordinates. s is ±1. -1 denotes world. Remaining pairs [id,parent]
are simultaneous reparents, or deletion for parent -2. Each id occurs at most
once in the edit list. Preserve every surviving world transform. Reject the
whole batch on any cycle or surviving link to a deleted node.
Emit a success bit, then for every node by index emit its final parent,
and unless deleted also its new local s,h,u,v,w and world-space subtree
bounds [minX,minY,minZ,maxX,maxY,maxZ]. Each node owns a local [-1,1]^3 box.
On rejection emit the original graph and its bounds.
"""
COMMON = """
    struct T{double s=1,h=0,x=0,y=0,z=0;};
    auto mul=[](T a,T b){return T{a.s*b.s,a.h*b.s+b.h,a.x+a.s*b.x,a.y+b.y,a.z+b.z+a.h*b.x};};
    T w[6];int p[6];
    for(int i=0;i<6;++i){
        p[i]=r[i*6];
        for(int j=i;j>=0;j=int(r[j*6])){
            int a=6*j;
            w[i]=mul({r[a+1],r[a+2],r[a+3],r[a+4],r[a+5]},w[i]);
        }
    }
    for(size_t j=36;j<r.size();j+=2)p[int(r[j])]=r[j+1];
"""
REF = COMMON + """
    bool ok=true;
    for(int i=0;i<6;++i)if(p[i]!=-2){
        int seen=0;
        for(int j=i;j>=0;j=p[j]){
            if((seen>>j&1)||p[j]==-2){ok=false;break;}
            seen|=1<<j;
        }
    }
    if(!ok)for(int i=0;i<6;++i)p[i]=r[i*6];
    Row out{double(ok)};
    for(int i=0;i<6;++i){
        out.push_back(p[i]);if(p[i]==-2)continue;
        T a=p[i]<0?T{}:w[p[i]],b=w[i];
        double s=a.s*b.s,x=(b.x-a.x)*a.s;
        out.insert(out.end(),{s,b.h-a.h*s,x,b.y-a.y,b.z-a.z-a.h*x});
        for(int sign:{-1,1})for(int d=0;d<3;++d){
            double best=-1e30;
            for(int j=0;j<6;++j)if(p[j]!=-2){
                int k=j;while(k!=-1 && k!=i)k=p[k];
                if(k<0)continue;
                T t=w[j];
                best=std::max(best,sign*(d==0?t.x:d==1?t.y:t.z)+1+(d==2?std::abs(t.h):0));
            }
            out.push_back(sign*best);
        }
    }
    return out;
"""
ALT = COMMON + """
    int done=0;
    for(int t=0;t<6;++t)for(int i=0;i<6;++i)
        if(p[i]==-1||(p[i]>=0&&(done>>p[i]&1)))done|=1<<i;
    bool ok=true;
    for(int i=0;i<6;++i)if(p[i]!=-2&&!(done>>i&1))ok=false;
    if(!ok)for(int i=0;i<6;++i)p[i]=r[6*i];
    double bounds[6][6];
    for(auto& row:bounds)std::fill(row,row+6,-1e30);
    for(int i=0;i<6;++i)if(p[i]!=-2)for(int j=i;j>=0;j=p[j])
      for(int x:{-1,1})for(int y:{-1,1})for(int z:{-1,1}){
          T pt=mul(w[i],{1,0,double(x),double(y),double(z)});
          int d=0;
          for(double a:{-pt.x,-pt.y,-pt.z,pt.x,pt.y,pt.z}){
              bounds[j][d]=std::max(bounds[j][d],a);++d;
          }
      }
    Row out{double(ok)};
    for(int i=0;i<6;++i){
        out.push_back(p[i]);if(p[i]==-2)continue;
        T a=p[i]<0?T{}:w[p[i]];
        T t=mul({a.s,-a.s*a.h,-a.s*a.x,-a.y,a.s*a.h*a.x-a.z},w[i]);
        out.insert(out.end(),{t.s,t.h,t.x,t.y,t.z});
        for(int j=0;j<6;++j)out.push_back(bounds[i][j]*(j<3?-1:1));
    }
    return out;
"""
START = """
    // Baseline keeps original transforms and bounds after every edit.
    Row out{1};
    for(int i=0;i<6;++i){
        out.insert(out.end(),r.begin()+6*i,r.begin()+6*i+6);
        for(int sign:{-1,1})for(int d=0;d<3;++d){
            double best=-1e30;
            for(int j=0;j<6;++j){
                int parent=j;
                while(parent>=0&&parent!=i)parent=r[6*parent];
                if(parent<0)continue;
                double center=0;
                for(int u=j;u>=0;u=r[u*6])center+=r[6*u+3+d];
                best=std::max(best,sign*center+1);
            }
            out.push_back(best*sign);
        }
    }
    return out;
"""


def build():
    return graphics(
        "CG-053",
        "Atomic scene graph edits",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "shear": ("b.h-a.h*s", "b.h"),
            "reflection": ("a.s*b.s,x=", "b.s,x="),
            "extent": ("d==2?std::abs(t.h):0", "0"),
        },
    )
