"""Resolve clipped overlapping material intervals with deterministic compositing."""
from random import Random

from controller.challenge import project, variant


def cases():
    for k in range(28):
        rng = Random(701+k)
        row = [4+k, rng.randrange(256)]
        for j in range(1+k):
            x = rng.randrange(-4, row[0]+2)
            row += [x, x+rng.randrange(1, 13), rng.randrange(5), rng.randrange(256),
                    rng.choice([0, 64, 128, 192, 255]), int(j % 6 == 3)]
        if k == 7:
            row = [9, 60, 2, 6, 1, 21, 100, 0, 7, 9, 2, 55, 0, 0]
        if k >= 18:
            scale = 20000000
            row[0] *= scale
            for i in range(2, len(row), 6):
                row[i] *= scale
                row[i+1] *= scale
        yield row


def oracle(r):
    spans = list(zip(*[iter(r[2:])]*6))
    result = [0]*len(spans)
    color, last, runs = r[1], -1, 0
    edges = sorted({0, r[0]} | {x for s in spans for x in s[:2] if 0 < x < r[0]})
    for z, stop in reversed(list(zip(edges, edges[1:]))):
        valid = [(s[2], -i) for i, s in enumerate(spans) if s[0] <= z < s[1]]
        index = -max(valid)[1] if valid else -1
        if index >= 0 and spans[index][-1]:
            index = -1
        if index >= 0:
            _, _, _, c, alpha, _ = spans[index]
            for _ in range(stop-z):
                new = (c*alpha+color*(255-alpha)+127)//255
                if color == new:
                    break
                color = new
            result[index] += stop-z
            runs += int(index != last)
        last = index
    return [color, runs, *result]


HEADER = """#pragma once
#include "types.hpp"
#include <algorithm>
#include <cmath>
#include <set>
#include <tuple>
"""
REFERENCE = HEADER + """
inline Row castRay(const Row& r) {
    int n=r[0], color=r[1], previous=-1;
    Row result(2+(r.size()-2)/6);
    for(int top=n;top>0;) {
        int z=top-1, low=0;
        for(int i=2;i<int(r.size());i+=6)
            for(int j:{i,i+1}) if(r[j]<top) low=std::max(low,int(r[j]));
        int length=top-low;
        top=low;
        int id=-1;
        for(int i=2;i<int(r.size());i+=6) {
            if(r[i]<=z && z<r[i+1] && (id<0 || r[i+2]>r[id+2])) id=i;
        }
        if(id>=0 && r[id+5]) id=-1;
        if(id>=0) {
            int a=r[id+4];
            for(int j=0;j<length;j++) {
                int next=(color*(255-a)+int(r[id+3])*a+127)/255;
                if(next==color) break;
                color=next;
            }
            result[2+(id-2)/6]+=length;
            if(id!=previous) result[1]++;
        }
        previous=id;
    }
    result[0]=color;
    return result;
}
"""
OTHER = HEADER + """
inline Row castRay(const Row& r) {
    using Event=std::tuple<int,int,int>;
    std::vector<Event> events;
    for(int i=2;i<int(r.size());i+=6) {
        int a=std::max(0,int(r[i])), b=std::min(int(r[0]),int(r[i+1]));
        if(a<b) {
            events.emplace_back(-b,1,i);
            events.emplace_back(-a,0,i);
        }
    }
    std::sort(events.begin(),events.end());
    std::set<std::pair<int,int>> active;
    int x=r[0], last=-1, c=r[1];
    Row out(2+(r.size()-2)/6);
    for(auto [at,on,i]:events) {
        if(x>-at) {
            int j=active.empty() ? -1 : active.begin()->second;
            if(j>=0 && r[j+5]) j=-1;
            if(j>=0) {
                if(j!=last) out[1]++;
                out[2+(j-2)/6]+=x+at;
                for(int k=0;k<std::min(256,x+at);k++)
                    c+=int(std::floor(((r[j+3]-c)*r[j+4]+127)/255));
            }
            last=j; x=-at;
        }
        std::pair<int,int> key{-int(r[i+2]),i};
        if(on) active.insert(key); else active.erase(key);
    }
    out[0]=c;
    return out;
}
"""
START = HEADER + """
inline Row castRay(const Row& r) {
    Row out(2+(r.size()-2)/6);
    out[0]=r[1];
    for(int i=2;i<int(r.size());i+=6) {
        int count=std::min(r[0],r[i+1])-std::max(0.,r[i]);
        if(r[i+5] || count<=0) continue;
        out[2+(i-2)/6]=count;
        ++out[1];
        count=std::min(count,256);
        while(count--) out[0]=int(out[0]*(255-r[i+4])+r[i+3]*r[i+4]+127)/255;
    }
    return out;
}
"""


def build():
    edits = {"priority": ("r[i+2]>r[id+2]", "r[i+2]>=r[id+2]"),
             "rounding": ("+127", ""), "mask": ("if(id>=0 && r[id+5])", "if(false)")}
    return project("CG-046", "Composite a priority volume with subtractive masks", """
    Implement castRay(Row) for [depth,background] then up to 32 intervals
    [start,end,priority,gray,alpha,mask]. All are integers. At each integer
    sample z in [0,depth) consider start <= z < end. Highest priority wins,
    resolving ties by earliest input interval. A winning mask makes this
    sample empty even over lower materials. Traverse from depth-1 down to 0
    starting with the background. At each nonempty sample update the gray
    value to floor((gray*alpha+old*(255-alpha)+127)/255). Count maximal
    contiguous nonempty runs of the same winning interval ID, separated
    even by a single empty sample. Transparent winners count too. Return
    [finalGray,runCount] followed by the number of nonempty samples won by
    each interval in input order. Depth 1..1,000,000,000,
    endpoints -1,000,000,000..1,000,000,000, start<end. Work and memory should
    depend on interval count and gray precision, not depth. Inputs have
    priority 0..4, mask 0 or 1, colors and alpha 0..255.
    """, cases(), oracle, '#include "engine.hpp"\nRow solve(const Row& r){return castRay(r);}',
        REFERENCE, OTHER, START, {k: variant(REFERENCE, edit) for k, edit in edits.items()})
