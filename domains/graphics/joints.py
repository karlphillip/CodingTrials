"""CG-032. Planar global IK with mechanical stops and an oriented tool."""

import math
from controller.challenge import project, variant


def oracle(row):
    # Minimize on the four closed edges of the joint rectangle, plus exact IK.
    # An interior extremum with nonzero residual requires a singular Jacobian.
    a, b, tool, lo, hi, low, high, last, prev = row[:9]
    out = []
    for i in range(9, len(row), 3):
        x, y, angle = row[i:i+3]
        x -= tool*math.cos(angle)
        y -= tool*math.sin(angle)
        points = [(q, e) for q in (lo, hi) for e in (low, high)]
        def angles(u, v, fallback):
            if math.hypot(u, v) < 1e-12:
                return [fallback]
            return [math.atan2(v, u)+k*math.tau for k in range(-2, 3)]
        for s in (lo, hi):
            for e in angles(x*math.cos(s)+y*math.sin(s)-a, y*math.cos(s)-x*math.sin(s), prev):
                if low <= e <= high:
                    points.append((s, e))
        root = math.acos(max(-1, min(1, (x*x+y*y-a*a-b*b)/(2*a*b))))
        for e in [low, high, 0, root, -root]:
            if low <= e <= high:
                u, v = a+b*math.cos(e), b*math.sin(e)
                for q in angles(x*u+y*v, y*u-x*v, last):
                    if lo <= q <= hi:
                        points.append((q, e))
        def error(q, e):
            return ((a*math.cos(q)+b*math.cos(q+e)-x)**2 +
                    (a*math.sin(q)+b*math.sin(q+e)-y)**2)
        best = min(error(*p) for p in points)
        valid = [(q, e) for q, e in points if error(q, e) <= best+1e-11]
        last, prev = min(valid, key=lambda p: ((p[0]-last)**2+(p[1]-prev)**2, *p))
        out.extend([last, prev, angle-last-prev])
    return out


def cases():
    for i in range(28):
        a, b, t = 2+i % 3, 1+(i % 5)/4, i/32
        lo, hi = [(-3.1, 3.1), (-.8, .5), (-2.4, .4), (.1, 2.3)][i % 4]
        low, high = [(-2.8, 2.8), (.2, 2.7), (-2.5, -.1), (-1.9, 1.7)][i % 4]
        row = [a, b, t, lo, hi, low, high, lo*.7+hi*.3, low*.9+high*.1]
        trajectory = [(4, .5), (1, 3), (-3, -2), (9, -1), (0, 0), (1, -2)]
        if i >= 18:
            trajectory += [(a+b, 0), (a+b-1e-4, -.001), (-7, 1e-5), (-7, -1e-5), (.1, .2)]
        for j, (x, y) in enumerate(trajectory):
            if i in (0, 8, 16):
                x, y = 8+j, j/8
            theta = (j-2)*.7
            row.extend([x+t*math.cos(theta), y+t*math.sin(theta), theta])
        yield row


SPEC = """
A camera gimbal has two planar links and a rotating tool. Make track(a) return globally
closest poses, including when a target is unreachable. The first 9 values are lengths
A, B, tool, shoulder limits lo, hi, elbow limits low, high, previous shoulder and elbow.
A,B in [1,5], tool in [0,1], lo..hi and low..high are closed subintervals of (-pi,pi).
Previous angles are valid. Each following triple is (targetX,targetY,absoluteToolAngle).
All angles are radians, positive counterclockwise from +X. Let u(q)=(cos(q),sin(q)).
The tip is A*u(s)+B*u(s+e)+tool*u(theta). The wrist is unconstrained and must produce
the specified absolute orientation theta. Return [s,e,theta-s-e] per frame, unwrapped.

Minimize squared tip distance over the entire joint rectangle. Among equally optimal
poses choose the smallest squared change in s,e from the previous pose (no wrapping),
then smaller s, then smaller e. Update the previous pose after every frame. For floating
comparisons treat objective differences <=1e-11 as ties among candidate minima. A zero
wrist target can leave a joint angle free. Keep its previous value when optimal.
Use bounded work per frame. A local solver or clamping the unconstrained solution can
miss a better pose on another boundary.
"""

HEADER = """#pragma once
#include "types.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>
#include <tuple>
inline Row track(const Row& r) {
    double a=r[0], b=r[1], lo=r[3], hi=r[4], low=r[5], high=r[6], s=r[7], e=r[8];
    Row results;
    for (std::size_t i=9; i<r.size(); i+=3) {
        double t=r[i+2], x=r[i]-r[2]*cos(t), y=r[i+1]-r[2]*sin(t);
        std::vector<std::tuple<double,double,double>> poses;
        auto put=[&](double q,double h) {
            q=std::clamp(q,lo,hi); h=std::clamp(h,low,high);
            double u=a*cos(q)+b*cos(q+h)-x, v=a*sin(q)+b*sin(q+h)-y;
            poses.emplace_back(u*u+v*v,q,h);
        };
        double root=acos(std::clamp((x*x+y*y-a*a-b*b)/(2*a*b),-1.,1.));
"""
INTERIOR = """        for(double h:{low,high,0.,root,-root}) {
            if (h<low || h>high) continue;
            double offset=atan2(b*sin(h),a+b*cos(h));
            for(int k=-1;k<=1;k++)
                put(hypot(x,y)<1e-12 ? s : atan2(y,x)-offset+2*k*std::numbers::pi,h);
        }
"""
EDGES = """        for(double q:{lo,hi}) {
            double u=x-a*cos(q), v=y-a*sin(q);
            for (int k=-1;k<=1;k++)
                put(q,hypot(u,v)<1e-12 ? e : atan2(v,u)-q+2*k*std::numbers::pi);
        }
"""
TAIL = """        auto best=std::get<0>(*std::min_element(poses.begin(),poses.end()));
        std::tuple<double,double,double> choice{1e100,0,0};
        for(auto [cost,q,h]:poses) {
            if(cost>best+1e-11) continue;
            double d=(q-s)*(q-s)+(h-e)*(h-e);
            choice=std::min(choice,std::tuple{d,q,h});
        }
        s=std::get<1>(choice); e=std::get<2>(choice);
        results.insert(results.end(),{s,e,t-s-e});
    }
    return results;
}
"""


def build():
    good = HEADER+INTERIOR+EDGES+TAIL
    other = HEADER + """
        for(double q:{lo,hi}) {
            double u=x*cos(q)+y*sin(q)-a, v=y*cos(q)-x*sin(q);
            put(q,low); put(q,high);
            put(q,hypot(u,v)<1e-12 ? e : atan2(v,u));
        }
        for(double h:{-root,root,0.,low,high}) {
            if(h<low || h>high) continue;
            double u=a+b*cos(h), v=b*sin(h);
            put(hypot(x,y)<1e-12 ? s : atan2(y*u-x*v,x*u+y*v),h);
        }
""" + TAIL
    starter = HEADER.split("        std::vector<std::tuple")[0] + """
        e=std::clamp(acos(std::clamp((x*x+y*y-a*a-b*b)/(2*a*b),-1.,1.)),low,high);
        s=std::clamp(atan2(y,x)-atan2(b*sin(e),a+b*cos(e)),lo,hi);
        results.insert(results.end(),{s,e,t-s-e});
    }
    return results;
}
"""
    return project("CG-032", "Track a camera through joint limits and singular poses",
                   SPEC, cases(), oracle, '#include "engine.hpp"\nRow solve(const Row& r){return track(r);}',
                   good, other, starter, {
                       "lost_branch": variant(good, ("0.,root,-root", "0.,root")),
                       "ignore_tool": variant(good, ("r[i]-r[2]*cos(t)", "r[i]")),
                       "reset_pose": variant(good, ("(q-s)*(q-s)+(h-e)*(h-e)",
                                                    "(q-r[7])*(q-r[7])+(h-r[8])*(h-r[8])")),
                   }, floating=True)
