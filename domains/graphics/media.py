from controller.collection_tasks import graphics


from math import exp
from random import Random


def cases():
    for k in range(28):
        rng = Random(892 + k)
        scale = 1 if k < 4 or k % 7 == 0 else 1 + k % 3
        yield [
            k + 1,
            scale,
            -1 if k >= 4 and k % 2 else 1,
            0 if k < 4 or k % 7 == 0 else k % 4,
            *[
                v
                for i in range(1 if k % 7 == 0 else 2 + k % 6)
                for v in (rng.randint(0, 8), rng.randrange(1, 6), rng.randint(1, 8), rng.randint(1, 20))
            ],
        ]


def oracle(row):
    offset, scale, d, cut = row[:4]
    groups = list(zip(*[iter(row[4:])] * 4))
    t = 1.0
    out = 0.0
    for j in range(13):
        i = j if d > 0 else 12 - j
        for start, count, mu, color in reversed(groups):
            if start <= i < start + count:
                length = max(0, (j + 1) * scale - max(j * scale, cut))
                decay = exp(-length * mu / 10)
                out += t * (1 - decay) * color
                t *= decay
                break
    return [out + t * offset, t]


SPEC = """
Integrate a ray through 13 cells, front to back. Row [background,
worldCellLength,sign,nearDistance, then tuples (first,count,density,color)].
Cells are numbered 0..12, traversal starts at 0 for +1 and 12 for -1.
Each run occupies [first,first+count) in local indexing. Last covering run
wins. Skip the first nearDistance WORLD units, including partial cells.
Empty spans transmit fully. For remaining length L the transmission is
exp(-density*L/10). Add color times absorbed throughput. Return final radiance
including transmitted background, then transmission. Use double precision.
"""
REF = """
    double T=1,C=0;
    for(int j=0;j<13;++j){
        int i=r[2]>0?j:12-j;
        double len=std::clamp((j+1)*r[1]-r[3],0.,r[1]);
        for(int p=int(r.size())-4;p>=4;p-=4){
            if(i<r[p] || i>=r[p]+r[p+1])continue;
            double a=std::exp(-len*r[p+2]/10);
            C+=T*(1-a)*r[p+3];T*=a;break;
        }
    }
    return {C+T*r[0],T};
"""
ALT = """
    double mu[13]{},color[13]{};
    for(size_t p=4;p<r.size();p+=4)for(int j=r[p];j<r[p]+r[p+1];++j){
        int i=r[2]<0?12-j:j;
        mu[i]=r[p+2]/10;color[i]=r[p+3];
    }
    double v=r[0],tau=0;
    for(int i=12;i>=0;--i){
        double dt=mu[i]*std::max(0.,(i+1)*r[1]-std::max(r[3],i*r[1]));
        tau+=dt;v=color[i]+(v-color[i])*std::exp(-dt);
    }
    return {v,std::exp(-tau)};
"""
START = REF.replace("double len=std::clamp((j+1)*r[1]-r[3],0.,r[1]);", "double len=1;").replace(
    "p=int(r.size())-4;p>=4;p-=4", "p=4;p<int(r.size());p+=4"
)


def build():
    return graphics(
        "CG-059",
        "Sparse volume integration",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "scale": ("-len*r[p+2]", "-len/r[1]*r[p+2]"),
            "near": ("r[1]-r[3]", "r[1]"),
            "direction": ("r[2]>0?j:12-j", "j"),
        },
        floating=True,
    )
