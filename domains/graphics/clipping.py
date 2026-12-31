from controller.collection_tasks import graphics


from fractions import Fraction


def cases():
    for k in range(28):
        z = -4 if k >= 4 and k % 3 == 0 else 1
        w = 1 if k < 4 else 1 + k % 4
        a = k + 3
        # Two CCW triangles in projected coordinates, sharing a diagonal.
        v = [[-1, -1, z, 1, a], [2 * w, -w, 1, w, a + 2], [2, 2, 1, 1, a + 5], [-1, 2, 1, 1, a + 8]]
        f = [[0, 1, 2], [0, 2, 3]]
        if k >= 4 and k % 2:
            f.reverse()
        if k >= 4 and k % 7 == 2:
            v[2][2] = -8
        if k >= 4 and k % 4 == 1:
            v[1][2] = 0  # Vary W without changing this vertex's projected depth.
        if k in (8, 14, 20):
            # Overlapping draws, including an equal-depth tie and a far-plane miss.
            f = [[0, 1, 2], [0, 1, 2]]
            v += [[x, y, (2 if k == 20 else 0 if k == 14 else z), w, val + 10] for x, y, z, w, val in v]
            f[1] = [4, 5, 6]
        yield [x for t in f for i in t for x in v[i]]


def oracle(row):
    tris = []
    for offset in (0, 15):
        tri = []
        for i in range(offset, offset + 15, 5):
            x, y, z, w, v = row[i : i + 5]
            tri.append(tuple(Fraction(k, w) for k in (x, y, z, 1, v)))
        tris.append(tri)
    out = []
    for y in (1, 3):
        for x in (1, 3):
            values = []
            for j, t in enumerate(tris):
                weights = []
                for a, b in zip(t, t[1:] + t[:1]):
                    dx = b[0] - a[0]
                    dy = b[1] - a[1]
                    e = dx * (Fraction(y, 4) - a[1]) - dy * (Fraction(x, 4) - a[0])
                    if e < 0 or e == 0 and not (dy > 0 or dy == 0 and dx < 0):
                        break
                    weights.append(e)
                if len(weights) < 3:
                    continue
                q = [sum(w * v[i] for w, v in zip(weights, t[-1:] + t[:-1])) for i in (2, 3, 4)]
                if 0 <= q[0] <= sum(weights):
                    values.append((q[0] / sum(weights), j + 1, q[2] / q[1]))
            out.extend(map(float, min(values, default=(-1, 0, 0))))
    return out


SPEC = """
Two projected CCW triangles, each with three [X,Y,Z,W,value] vertices (W>0).
Rasterize a unit viewport at the four sample locations with x,y in {1/4,3/4}
in ascending y then ascending x. Project XY by W. Clip depth to 0<=Z/W<=1
at the sample. On a directed edge accept equality only for dy>0 or
dy==0 and dx<0. Interpolate depth affinely in screen space, value with
perspective correction. Choose nearest depth, then smaller 1-based draw
index. Emit [depth,index,value] per sample or [-1,0,0] for no coverage.
"""
HEAD = """
    Row out;
    for(double y:{.25,.75})for(double x:{.25,.75}){
        double best=2,v=0;int id=0;
        for(int j=0;j<2;++j){
            double X[3],Y[3],D[3],F[3],W[3];
            for(int i=0;i<3;++i){
                int k=15*j+5*i;
                W[i]=1/r[k+3];X[i]=r[k]*W[i];Y[i]=r[k+1]*W[i];
                D[i]=r[k+2]*W[i];F[i]=r[k+4];
            }
"""
TAIL = """
        }
        out.insert(out.end(),{id?best:-1,double(id),v});
    }
    return out;
"""
REF = HEAD + """
            bool inside=true;
            double den=0,num=0,total=0,z=0;
            for(int i=0;i<3;++i){
                int a=(i+1)%3,b=(i+2)%3;
                double u=X[b]-X[a],t=Y[b]-Y[a],e=u*(y-Y[a])-t*(x-X[a]);
                if(e<0 || (e==0 && !(t>0||(t==0&&u<0))))inside=false;
                den+=e*W[i];num+=e*W[i]*F[i];z+=e*D[i];total+=e;
            }
            z/=total;
            if(inside&&z>=0&&z<=1&&z<best){best=z;id=j+1;v=num/den;}
""" + TAIL
ALT = HEAD + """
            double a=X[1]-X[0],b=X[2]-X[0],c=Y[1]-Y[0],d=Y[2]-Y[0],det=a*d-b*c;
            double s=((x-X[0])*d-(y-Y[0])*b)/det;
            double t=((y-Y[0])*a-(x-X[0])*c)/det;
            double l[3]={1-s-t,s,t};
            bool ok=true;
            for(int k=0;k<3;++k){
                int u=(k+1)%3,w=(k+2)%3;
                if(l[k]<-1e-12 || (std::abs(l[k])<1e-12 &&
                   !(Y[w]>Y[u]||(Y[w]==Y[u]&&X[w]<X[u]))))ok=false;
            }
            auto at=[&](double* q){return q[0]*l[0]+s*q[1]+t*q[2];};
            double depth=at(D);
            if(!ok||depth<0||depth>1||depth>=best)continue;
            best=depth;id=j+1;
            for(int i=0;i<3;++i)F[i]*=W[i];
            v=at(F)/at(W);
""" + TAIL


def build():
    return graphics(
        "CG-055",
        "Clipped multisample rasterization",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        """Row result;
       for(int sample=0;sample<4;++sample)
           result.insert(result.end(),{-1,0,0});
       return result;""",
        {
            "near": ("z>=0&&", ""),
            "attribute": ("v=num/den", "v=num/total"),
            "far": ("D[i]=r[k+2]*W[i]", "D[i]=r[k+2]"),
        },
        floating=True,
    )
