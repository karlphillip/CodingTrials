from controller.collection_tasks import problem


def cases():
    for k in range(28):
        yield [
            k + 2,
            int(k == 1) if k < 4 else k % 4,
            int(k >= 4 and (k // 4) % 3 == 1),
            int(k >= 4 and (k // 4) % 3 == 2),
            (k + k // 4) % 2,
        ]


SPEC = """
Implement Value(Resource&) with emplace<T>(int), move_from(Value&),
operator()(int) and explicit bool. Store one arbitrary move-only functor
constructed from int. Invocation mutates it. Empty invocation returns -1.
Use inline storage for sizeof(T)<=32 and alignof(T)<=alignof(max_align_t).
Otherwise allocate exactly one block via this Value's std::pmr resource.
No allocation for type erasure. Targets have noexcept move, construction
and destruction. Resource identity is fixed. Same-resource moves steal
remote blocks. Unequal-resource moves must allocate before modifying either
object. On failure propagate bad_alloc and preserve both values. Successful
move empties the source. Self-transfer is a no-op. Destroy moved-from objects
and deallocate once with matching size, alignment and resource.
"""
API = """#pragma once
#include <memory_resource>
#include <memory>
#include <utility>
#include <cstddef>
using Resource=std::pmr::memory_resource;
"""
PROBE = """#include "engine.hpp"
#include <map>
struct Ledger:Resource{
    bool reject=false,ok=true;
    int calls=0;
    std::map<void*,std::pair<size_t,size_t>> live;
    void* do_allocate(size_t n,size_t a) override{
        if(reject)throw std::bad_alloc();
        ++calls;
        void* p=std::pmr::new_delete_resource()->allocate(n,a);
        live[p]={n,a};return p;
    }
    void do_deallocate(void* p,size_t n,size_t a) override{
        if(!live.count(p)||live[p]!=std::pair{n,a}){ok=false;return;}
        live.erase(p);std::pmr::new_delete_resource()->deallocate(p,n,a);
    }
    bool do_is_equal(const Resource& a) const noexcept override{return this==&a;}
};
static int count;
template<int N,int Align> struct alignas(Align) Func {
    int value;
    char data[N];
    explicit Func(int x) noexcept:value(x){++count;}
    Func(Func&& f) noexcept:value(f.value){++count;}
    ~Func(){--count;}
    int operator()(int i){return value+=i;}
};
using Small=Func<1,4>;
Row solve(const Row& r){
    int x=r[0], kind=r[1]; bool same=r[2],fail=r[3],big=kind==1||kind==2;
    Ledger a,b;
    bool ok=true;
    {
        Value left(a),right(same?a:b);
        if(kind==0)left.emplace<Small>(x);
        if(kind==1)left.emplace<Func<60,4>>(x);
        if(kind==3)left.emplace<Func<20,4>>(x);
        if(kind==2)left.emplace<Func<5,32>>(x);
        right.emplace<Small>(100);
        ok &= a.calls==big && !b.calls && count==2;
        if(r[4])left.move_from(left);
        ok &= left(1)==x+1;
        b.reject=fail;
        bool threw=false;
        try{right.move_from(left);}catch(const std::bad_alloc&){threw=true;}
        ok &= threw==(big && fail && !same);
        if(threw){
            ok &= left(0)==x+1 && right(0)==100 && count==2;
            b.reject=false;right.move_from(left);
        }
        ok &= !left && left(1)==-1 && right(4)==x+5 && count==1;
        ok &= a.calls==big && b.calls==(big && !same);
        right.emplace<Small>(9);
        ok &= right(2)==11 && a.live.empty() && b.live.empty();
        right.move_from(left);
        ok &= !right;
    }
    return {double(ok),double(count==0 && a.ok && b.ok && a.live.empty() && b.live.empty())};
}
"""
HEAD = """#pragma once
#include "resource.hpp"
class Value {
    Resource* r;
    alignas(std::max_align_t) std::byte buf[32];
    void* p=nullptr;
    template<class T> static constexpr bool local=sizeof(T)<=32 && alignof(T)<=alignof(std::max_align_t);
"""
REF = HEAD + """
    struct Ops {
        int (*call)(void*,int);
        void (*drop)(Value&);
        void (*transfer)(Value&,Value&);
    };
    const Ops* ops=nullptr;
    void clear(){if(p)ops->drop(*this);p=nullptr;}
public:
    explicit Value(Resource& res):r(&res){}
    Value(const Value&)=delete;
    ~Value(){clear();}
    explicit operator bool() const{return p!=nullptr;}
    int operator()(int i){return p?ops->call(p,i):-1;}
    template<class T> void emplace(int n){
        static const Ops table{
          [](void* obj,int i){return (*static_cast<T*>(obj))(i);},
          [](Value& a){
              std::destroy_at(static_cast<T*>(a.p));
              if constexpr(!local<T>)a.r->deallocate(a.p,sizeof(T),alignof(T));
          },
          [](Value& a,Value& b){
              if(!local<T> && a.r==b.r){
                  b.clear();b.p=std::exchange(a.p,nullptr);
              }else{
                  void* mem=local<T>?b.buf:b.r->allocate(sizeof(T),alignof(T));
                  b.clear();
                  b.p=::new(mem) T(std::move(*static_cast<T*>(a.p)));
                  a.clear();
              }
              b.ops=a.ops;
          }};
        void* mem=local<T>?buf:r->allocate(sizeof(T),alignof(T));
        clear();p=::new(mem) T(n);ops=&table;
    }
    void move_from(Value& a){
        if(this==&a)return;
        if(a.p)a.ops->transfer(a,*this);else clear();
    }
};
"""
ALT = HEAD + """
    int (*invoke)(void*,int)=nullptr;
    void (*erase)(void*)=nullptr;
    void (*move)(void*,void*)=nullptr;
    size_t bytes=0,alignment=0;
    void reset(){
        if(!p)return;
        erase(p);
        if(bytes)r->deallocate(p,bytes,alignment);
        p=nullptr;
    }
public:
    explicit Value(Resource& a):r(&a){}
    ~Value(){reset();}
    Value(const Value&)=delete;
    explicit operator bool()const{return p;}
    int operator()(int n){return p?invoke(p,n):-1;}
    template<class T> void emplace(int n){
        void* dst=local<T>?buf:r->allocate(sizeof(T),alignof(T));
        reset();bytes=local<T>?0:sizeof(T);alignment=alignof(T);
        p=::new(dst) T(n);
        invoke=[](void* a,int i){return (*static_cast<T*>(a))(i);};
        erase=[](void* a){static_cast<T*>(a)->~T();};
        move=[](void* a,void* b){::new(b) T(std::move(*static_cast<T*>(a)));};
    }
    void move_from(Value& a){
        if(this==&a)return;
        if(!a.p){reset();return;}
        bool steal=a.bytes&&r==a.r;
        void* dst=steal?a.p:a.bytes?r->allocate(a.bytes,a.alignment):buf;
        reset();
        if(!steal){a.move(a.p,dst);a.reset();}
        a.p=nullptr;
        p=dst;invoke=a.invoke;erase=a.erase;move=a.move;bytes=a.bytes;alignment=a.alignment;
    }
};
"""
START = HEAD + """
    int value=-1;
public:
    explicit Value(Resource& a):r(&a){}
    using Item=void(*)(void*);
    Item drop=nullptr;
    ~Value(){if(drop)drop(buf);}
    template<class T> void emplace(int x){
        if(drop)drop(buf);
        drop=nullptr;
        if constexpr(local<T>){
            ::new(buf) T(x);drop=[](void* mem){std::destroy_at(static_cast<T*>(mem));};
        }
        value=x;
    }
    void move_from(Value& a){
        if(this==&a)return;
        if(a.drop)a.drop(a.buf);
        a.drop=nullptr;
        if(!a&&drop){drop(buf);drop=nullptr;}
        value=std::exchange(a.value,-1);
    }
    explicit operator bool()const{return value!=-1;}
    int operator()(int i){return value==-1?-1:value+=i;}
};
"""


def build():
    return problem(
        "CP-058",
        "Allocator-aware type-erased container",
        SPEC,
        cases(),
        lambda r: [1, 1],
        PROBE,
        REF,
        ALT,
        START,
        {
            "steal": ("!local<T> && a.r==b.r", "false"),
            "rollback": ("void* mem=local<T>?b.buf", "b.clear(); void* mem=local<T>?b.buf"),
            "threshold": ("sizeof(T)<=32", "sizeof(T)<=16"),
        },
        files={"resource.hpp": API},
    )
