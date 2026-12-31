"""One pool slot, multiple generations, weak readers and a move-only frame."""
from controller.challenge import project, variant


def cases():
    for k in range(28):
        n = 2 + k % 5
        # Several traces have no early recycle. Others retain two generations.
        yield [n, k % n, (k + 1) % n, k + 17, int(k % 4 != 0),
               int(k % 3 == 2), int(k % 5 >= 2), int(k % 2 == 1)]


def oracle(row):
    _, i, j, tag, replace, fail, test_stale, expire = row
    return [1, tag + i, tag + j, 1, 1, 1, 1, 1, tag + 100 * replace + i,
            1, 1, 1, 1, 1, tag + j, 0, replace + 1, fail]


SPEC = """
Implement Pool in engine.hpp. A move-only Frame owns a pitched sensor row.
publish(Frame by value) replaces the current frame and returns a strictly
increasing positive unsigned generation (first is 1, increment by one).
An invalid frame (valid=false) must throw std::invalid_argument, destroy
that input and preserve both the current frame and next generation.
view(generation,index) returns std::shared_ptr<const int> aliasing the actual
pixel, sharing one ownership group across that generation. Return empty
for a stale generation, a retired frame or any out-of-range index.
retire(generation) returns true and drops the pool's ownership only for
the current generation, exactly once. Existing views remain readable
after replacement, retirement and pool destruction. Release the original
Frame exactly when the last owner goes away. No pixel copies or extra
strong references. The pool starts empty and need not be thread safe.
The consumer traces alias identity, retained pixels, errors and destructions.
"""

HEADER = """#pragma once
#include "types.hpp"
#include <memory>
#include <stdexcept>
struct Frame {
    int width;
    bool valid;
    std::unique_ptr<int[]> data;
    int* drops;
    Frame(int w, int tag, bool ok, int& count)
        :width(w), valid(ok), data(new int[2*w]), drops(&count) {
        for(int i=0;i<w;++i){ data[2*i]=tag+i; data[2*i+1]=-1; }
    }
    Frame(Frame&&) noexcept = default;
    Frame(const Frame&)=delete;
    ~Frame(){ if(data) ++*drops; }
};
"""

CONSUMER = """#include "engine.hpp"
#include <type_traits>
using View=std::shared_ptr<const int>;
static_assert(std::is_same_v<decltype(std::declval<Pool&>().view(1,0)), View>);
Row solve(const Row& r){
    int n=r[0], i=r[1], j=r[2], tag=r[3], released=0, rejected=0;
    Row out;
    auto emit=[&](int x){out.push_back(x);};
    View a,b,current;
    std::weak_ptr<const int> observer;
    {
        Pool p;
        Frame f(n,tag,true,released);
        int* original=f.data.get();
        unsigned g=p.publish(std::move(f));
        a=p.view(g,i); b=p.view(g,j);
        observer=b;
        emit(g==1 && a.get()==original+2*i && b.get()==original+2*j);
        emit(a?*a:-1); emit(b?*b:-1);
        emit(a && b && !a.owner_before(b) && !b.owner_before(a));
        emit(!p.view(g,n) && !p.view(g,-1));
        bool threw=false;
        if(r[5]){
            try{ p.publish(Frame(n,tag+200,false,rejected)); }
            catch(const std::invalid_argument&){ threw=true; }
        }
        emit(threw==bool(r[5]) && rejected==int(r[5]) && p.view(g,i)==a);
        unsigned next=r[4]?p.publish(Frame(n,tag+100,true,released)):g;
        emit(next==g+unsigned(r[4]));
        unsigned stale=r[4]?g:next+1;
        emit(!r[6] || (!p.view(stale,i) && !p.retire(stale)));
        current=p.view(next,i);
        emit(current?*current:-1);
        emit(!r[7] || (p.retire(next) && !p.retire(next) && !p.view(next,i)));
        emit(!observer.expired() && !released);
    }
    emit(!released && !observer.expired());
    a.reset();
    emit(!observer.expired());
    emit(b && b.use_count()==(r[4]?1:2));
    emit(b?*b:-1);
    current.reset(); b.reset();
    emit(!observer.expired()); emit(released); emit(rejected);
    return out;
}
"""

REFERENCE = """#pragma once
#include "frame.hpp"
class Pool {
    unsigned epoch=0;
    std::shared_ptr<Frame> frame;
public:
    unsigned publish(Frame f){
        if(!f.valid) throw std::invalid_argument("frame");
        frame=std::make_shared<Frame>(std::move(f));
        return ++epoch;
    }
    std::shared_ptr<const int> view(unsigned g,int i) const {
        if(!frame || g!=epoch || i<0 || i>=frame->width) return {};
        return {frame,frame->data.get()+2*i};
    }
    bool retire(unsigned g){
        if(!frame || g!=epoch) return false;
        frame.reset();
        return true;
    }
};
"""

ALTERNATE = """#pragma once
#include "frame.hpp"
#include <utility>
struct Pool {
    unsigned id=0;
    std::shared_ptr<const Frame> owner;
    unsigned publish(Frame f){
        if(f.valid){
            auto next=std::make_unique<Frame>(std::move(f));
            owner=std::move(next);
            return ++id;
        }
        throw std::invalid_argument("invalid frame");
    }
    std::shared_ptr<const int> view(unsigned g,int i){
        if(owner && id==g && unsigned(i)<unsigned(owner->width))
            return {owner,&owner->data[2*i]};
        return nullptr;
    }
    bool retire(unsigned g){
        if(id!=g) return false;
        return bool(std::exchange(owner,{}));
    }
};
"""


def build():
    edits = {"generation": ("g!=epoch || ", ""), "failure": ("if(!f.valid)", "if(false)"),
             "retirement": ("frame.reset();", "/* still retained */")}
    task = project("CP-051", "Keep image leases valid across pool reuse", SPEC, cases(), oracle,
                   CONSUMER, REFERENCE, ALTERNATE,
                   variant(REFERENCE, ("return ++epoch;", "++epoch; return 1;"), edits["failure"]),
                   {k: variant(REFERENCE, v) for k, v in edits.items()}, files={"frame.hpp": HEADER})
    task.difficulty = "Expert"
    return task
