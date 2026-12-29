"""Bounded resequencing with modular packet IDs and discontinuities."""
from controller.challenge.policies import build_pair


def records():
    for k in range(28):
        n = 16 << (k % 3)
        base = n - 2 if k % 3 else 2
        w = 4 + k % 4
        row = [n, base, w, (base + (2 if k % 3 else 1)) % n]
        for j in ([1, 0, 2] if k % 4 == 0 else
                  [w, 2, 1, 2, -1, 0, w+2, 4, 3, 5, w+3, 6, 8, 7]):
            row.extend([(base+j) % n, 300+k+j])
        if k >= 8 and k % 4:
            for j in range(3*n):
                d = (j*7+k) % w
                row.extend([(base+j+d) % n, 1000+j, (base+j) % n, 2000+j])
        yield row


def oracle(a):
    n, b, w, test = a[:4]
    out = [(test-b) % n]
    pending = {}
    for packet, value in zip(a[4::2], a[5::2]):
        if (packet-b) % n < w:
            pending.setdefault(packet, value)
        delivered = []
        while b in pending:
            delivered.append(pending.pop(b))
            b = (b+1) % n
        out.extend([b, sum(1 << ((p-b) % n) for p in pending), len(delivered), *delivered])
    return out


API = "int distance_mod(int seq, int base, int mod);"
POLICY = """
int distance_mod(int seq,int base,int mod) { return (seq-base+mod)%mod; }
Row probe(const Row& a) { return {double(distance_mod(a[3],a[1],a[0]))}; }
"""
REPLAY = """
#include <map>
Row replay(const Row& a) {
    int n=a[0], b=a[1], w=a[2];
    std::map<int,double> pending;
    Row out;
    for(std::size_t i=4;i<a.size();i+=2) {
        int p=a[i];
        if(distance_mod(p,b,n)<w) pending.emplace(p,a[i+1]);
        Row delivered;
        while(pending.count(b)) {
            delivered.push_back(pending.at(b));
            pending.erase(b);
            b=(b+1)%n;
        }
        int mask=0;
        for(auto [id,value]:pending) mask |= 1<<distance_mod(id,b,n);
        out.insert(out.end(),{double(b),double(mask),double(delivered.size())});
        out.insert(out.end(),delivered.begin(),delivered.end());
    }
    return out;
}
"""
ALT = """
#include <deque>
Row replay(const Row& a) {
    int n=a[0], b=a[1], w=a[2];
    std::deque<int> buffer(w,-1);
    Row out;
    for(std::size_t i=4;i<a.size();i+=2) {
        int d=distance_mod(a[i],b,n);
        if(d<w && buffer[d]<0) buffer[d]=a[i+1];
        Row ready;
        while(buffer.front()>=0) {
            ready.push_back(buffer.front());
            buffer.pop_front();
            buffer.push_back(-1);
            b=(b+1)%n;
        }
        int mask=0;
        for(int j=0;j<w;++j) if(buffer[j]>=0) mask+=1<<j;
        out.insert(out.end(),{double(b),double(mask),double(ready.size())});
        out.insert(out.end(),ready.begin(),ready.end());
    }
    return out;
}
"""


STARTER = """
#include <map>
Row replay(const Row& a) {
    int b=a[1];
    Row out;
    std::map<int,double> pending;
    for(std::size_t i=4;i<a.size();i+=2) {
        int p=a[i];
        if(p>=b) pending[p]=a[i+1];
        Row ready;
        while(pending.count(b)) {
            ready.push_back(pending.at(b));
            pending.erase(b++);
        }
        int mask=0;
        for(auto pair:pending) if(pair.first-b<8) mask |= 1<<(pair.first-b);
        out.insert(out.end(),{double(b),double(mask),double(ready.size())});
        out.insert(out.end(),ready.begin(),ready.end());
    }
    return out;
}
"""


def build():
    return build_pair("CP-041", "Recover a wrapped telemetry stream", """
    Input begins [mod,base,width,test], then (packet,payload) pairs. IDs and test
    are residues modulo mod (power of two, 16..64), width 1..8, payload 0..65535.
    Implement distance_mod and probe (one forward distance from base to test).
    replay starts empty. Accept only packets at modular forward distance < width
    from the current base, keeping the first payload for duplicate pending IDs.
    After each pair drain the longest contiguous prefix starting at base, advancing
    base modulo mod for each delivery. Append [new base, pending mask, delivery
    count, delivered payloads in sequence order]. Bit i denotes a pending packet
    i ahead of the NEW base. Even ignored packets emit a record.
    """, records(), oracle, API, POLICY, REPLAY,
                      (POLICY.replace("(seq-base+mod)%mod", "(seq-base)&(mod-1)"), ALT),
                      ("(seq-base+mod)%mod", "seq>=base ? seq-base : mod-1+seq-base"),
                      ("<w)", "<=w)"), ("1<<distance_mod(id,b,n)", "1<<(distance_mod(id,b,n)-1)"), STARTER)
