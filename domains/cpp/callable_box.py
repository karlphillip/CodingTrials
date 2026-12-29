"""CP-016. Type erasure, allocator identity, inline storage and failure atomicity."""

from controller.challenge import project, variant


def cases():
    for k in range(28):
        yield [k % 3, int(k % 4 == 2), int(k % 5 in (1, 2, 4)), 11+k]


def oracle(row):
    kind, same, deny, seed = row
    remote = kind != 0
    failed = bool(remote and not same and deny)
    return [1, int(failed), seed+3 if failed else -1, 903 if failed else seed+3,
            int(remote), int(remote and not same), -1, seed+8, 0, 0, 0, 0]


SPEC = """
Implement a noncopyable type-erased Box in engine.hpp. Box(resource) creates an empty
box. Box(resource, target) takes a std::pmr::memory_resource* and an arbitrary target by value, including move-only
functors. Participate in overload resolution only for nothrow movable targets F
with std::is_invocable_r_v<int,F&,int>. Box::operator()(int) calls the mutable target
and returns its result, or throws std::bad_function_call if empty.

Box::take(Box& src) replaces this target and empties src. Self-transfer is a no-op,
an empty source clears the destination. Resources outlive the boxes and never
propagate. A target with sizeof(F)<=32 and alignof(F)<=alignof(std::max_align_t)
must live inside its box. Otherwise allocate exactly sizeof(F) with alignof(F)
through that box's resource. Use no other dynamic allocation. Same-resource
transfers steal remote storage. Different resource pointers are unequal here.
If destination allocation fails, propagate std::bad_alloc with both boxes intact.
Release every target and allocation once with its matching resource, size and
alignment. The consumer tests constraints and retries transfers after failures.
"""

CONSUMER = r"""
#include "types.hpp"
#include "engine.hpp"
#include <memory_resource>
#include <optional>
#include <functional>
#include <type_traits>
#include <utility>
struct Resource : std::pmr::memory_resource {
    int calls=0, live=0, errors=0;
    bool reject=false;
    void* allocated=nullptr;
    std::size_t size=0, alignment=0;
    void* do_allocate(std::size_t n,std::size_t a) override {
        ++calls;
        if(reject) throw std::bad_alloc();
        ++live;
        size=n; alignment=a;
        return allocated=std::pmr::new_delete_resource()->allocate(n,a);
    }
    void do_deallocate(void* p,std::size_t n,std::size_t a) override {
        if(p!=allocated || size!=n || alignment!=a) ++errors;
        --live;
        std::pmr::new_delete_resource()->deallocate(p,n,a);
    }
    bool do_is_equal(const std::pmr::memory_resource& r) const noexcept override {return &r==this;}
};
struct Invalid { void operator()(int){} };
struct Throws { Throws(Throws&&) noexcept(false); int operator()(int); };
template<int N, int Align> struct alignas(Align) Fun {
    int value;
    int* alive;
    char extra[N];
    Fun(int x,int& n):value(x),alive(&n){++n;}
    Fun(Fun&& other) noexcept :value(other.value),alive(other.alive){++*alive;}
    ~Fun(){--*alive;}
    int operator()(int x){return value+=x;}
};
using Small=Fun<1,8>;
template<class F> Row check(int seed,bool same,bool deny){
    Resource a,b;
    int live=0;
    Row out{double(!std::is_constructible_v<Box,Resource*,Invalid> &&
                   !std::is_constructible_v<Box,Resource*,Throws> &&
                   !std::is_copy_constructible_v<Box> && !std::is_copy_assignable_v<Box>)};
    auto call=[](Box& box,int x){try{return box(x);}catch(const std::bad_function_call&){return -1;}};
    {
        Box src(&a,F(seed,live));
        std::optional<Box> holder;
        if(same) holder.emplace(&a);
        else holder.emplace(&b,Small(900,live));
        Box& dst=*holder;
        if(a.calls && (a.size!=sizeof(F) || a.alignment!=alignof(F))) ++a.errors;
        a.reject=b.reject=deny;
        int failed=0;
        try {dst.take(src);} catch(const std::bad_alloc&){failed=1;}
        out.insert(out.end(),{double(failed),double(call(src,3)),double(call(dst,3)),
                              double(a.calls),double(b.calls)});
        a.reject=b.reject=false;
        if(failed) dst.take(src);
        dst.take(dst);
        out.push_back(call(src,5)); out.push_back(call(dst,5));
        if(b.calls && (b.size!=sizeof(F) || b.alignment!=alignof(F))) ++b.errors;
        dst.take(src);
        out.push_back(live);
        out.push_back(a.live+b.live);
    }
    out.push_back(live);
    out.push_back(a.errors+b.errors);
    return out;
}
Row solve(const Row& r){
    if(r[0]==0) return check<Small>(r[3],r[1],r[2]);
    if(r[0]==1) return check<Fun<64,8>>(r[3],r[1],r[2]);
    return check<Fun<1,64>>(r[3],r[1],r[2]);
}
"""

HEADER = """#pragma once
#include <cstddef>
#include <functional>
#include <memory_resource>
#include <type_traits>
#include <utility>
class Box {
    using MR=std::pmr::memory_resource;
    MR* owner;
    alignas(std::max_align_t) std::byte buf[32];
    void* ptr=nullptr;
    struct Ops {
        std::size_t bytes, align;
        int (*call)(void*,int);
        void (*move)(void*,void*);
        void (*destroy)(void*);
        bool local() const {return bytes<=32 && align<=alignof(std::max_align_t);}
    };
    const Ops* ops=nullptr;
    void clear(){
        if (!ops) return;
        ops->destroy(ptr);
        if(!ops->local()) owner->deallocate(ptr,ops->bytes,ops->align);
        ops=nullptr;
    }
public:
    explicit Box(MR* mr):owner(mr){}
    Box(const Box&)=delete;
    Box& operator=(const Box&)=delete;
    ~Box(){clear();}
    int operator()(int x){
        if(!ops) throw std::bad_function_call();
        return ops->call(ptr,x);
    }
    template<class F> requires (std::is_nothrow_move_constructible_v<F> &&
                                std::is_invocable_r_v<int,F&,int>)
    Box(MR* mr,F target):owner(mr){
        static const Ops table{sizeof(F),alignof(F),
            [](void* p,int x)->int{return std::invoke(*static_cast<F*>(p),x);},
            [](void* p,void* q){::new(p) F(std::move(*static_cast<F*>(q)));},
            [](void* p){static_cast<F*>(p)->~F();}};
        ops=&table;
        ptr=ops->local()?buf:owner->allocate(ops->bytes,ops->align);
        ::new(ptr) F(std::move(target));
    }
"""
TAKE = """    void take(Box& src){
        if(this==&src) return;
        auto t=src.ops;
        if(!t){ clear(); return; }
        bool steal=!t->local() && owner==src.owner;
        void* to=steal ? src.ptr : t->local() ? buf : owner->allocate(t->bytes,t->align);
        clear();
        if(steal) src.ops=nullptr;
        else {t->move(to,src.ptr); src.clear();}
        ptr=to; ops=t;
    }
};
"""
ALT = """    void take(Box& src){
        if(&src==this) return;
        if(!src.ops){ clear(); return; }
        if(owner==src.owner && !src.ops->local()){
            clear();
            ptr=std::exchange(src.ptr,nullptr);
            ops=std::exchange(src.ops,nullptr);
            return;
        }
        auto t=src.ops;
        void* fresh=buf;
        if(!t->local()) fresh=owner->allocate(t->bytes,t->align);
        clear();
        ptr=fresh; ops=t;
        t->move(ptr,src.ptr);
        src.clear();
    }
};
"""


START = """#pragma once
#include <functional>
#include <memory_resource>
#include <type_traits>
#include <utility>
class Box {
    using MR=std::pmr::memory_resource;
    MR* owner;
    void* ptr=nullptr;
    int (*call)(void*,int)=nullptr;
    void (*drop)(MR*,void*)=nullptr;
    void clear(){
        if(ptr) drop(owner,ptr);
        ptr=nullptr;
    }
public:
    explicit Box(MR* mr):owner(mr){}
    Box(const Box&)=delete;
    Box& operator=(const Box&)=delete;
    ~Box(){clear();}
    template<class F> requires (std::is_nothrow_move_constructible_v<F> &&
                                std::is_invocable_r_v<int,F&,int>)
    Box(MR* mr,F target):owner(mr){
        ptr=owner->allocate(sizeof(F),alignof(F));
        ::new(ptr) F(std::move(target));
        call=[](void* p,int x)->int{return std::invoke(*static_cast<F*>(p),x);};
        drop=[](MR* resource,void* p){
            static_cast<F*>(p)->~F();
            resource->deallocate(p,sizeof(F),alignof(F));
        };
    }
    int operator()(int x){
        if(!ptr) throw std::bad_function_call();
        return call(ptr,x);
    }
    void take(Box& src){
        if(this==&src) return;
        clear();
        ptr=std::exchange(src.ptr,nullptr);
        owner=src.owner;
        call=src.call;
        drop=src.drop;
    }
};
"""


def build():
    good = HEADER+TAKE
    return project("CP-016", "Transfer a move-only callback between allocators", SPEC, cases(),
                   oracle, CONSUMER, good, HEADER+ALT, START, {
                       "always_allocate": variant(good, ("bool steal=!t->local() && owner==src.owner;",
                                                         "bool steal=false;")),
                       "self_clear": variant(good, ("if(this==&src) return;", "if(this==&src){clear();return;}")),
                       "no_empty_reset": variant(good, ("if(!t){ clear(); return; }", "if(!t) return;")),
                   })
