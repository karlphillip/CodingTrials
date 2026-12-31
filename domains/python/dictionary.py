from controller.collection_tasks import python


def cases():
    for k in range(28):

        def frame(op, key, v):
            encoded = list(v.to_bytes(2, "little", signed=True)) if op == 1 else []
            return [2 + len(encoded), 0, op, key, *encoded]

        key = 30 + k
        parts = [frame(1, key, k + 2), frame(2, key, 0)]
        if k % 7:
            parts.extend([frame(1, key + 1, k if k < 4 else -2 - k), frame(2, key + 1, 0)])
        if k >= 4 and k % 3 == 0:
            parts.extend([frame(0, 0, 0), frame(2, key, 0)])
        if k >= 4 and k % 4 == 1:
            parts.extend([frame(1, key, 800 + k), frame(2, key, 0)])
        body = sum(parts, [])
        yield [1 + k % 6, 1 + k % (len(body) - 1), *body]


def oracle(row):
    size, cut, *body = row
    cur = 0
    mapping = {}
    ans = []
    while cur < len(body):
        n, _, op, key = body[cur : cur + 4]
        if op == 0:
            mapping.clear()
        if op == 1:
            mapping[key] = int.from_bytes(bytes(body[cur + 4 : cur + 6]), "little", signed=True)
        if op == 2:
            ans.extend([key, mapping.get(key, 65536)])
        cur += n + 2
    return ans * 2


SPEC = """
Implement Decoder.feed(bytes)->list[int], save() and restore(snapshot).
Frames start with a little endian uint16 payload length, then opcode and
one byte key. Opcode 0 resets all mappings, 1 stores a following signed
little endian int16 (overwrite allowed), 2 emits [key,value] with missing
value 65536. All frames valid. Emit as soon as complete. Keep only the map
and partial frame. A reusable snapshot must preserve both, even mid-header.
The probe checkpoints at cut, finishes with variable chunks then restores
into a new decoder and replays bytewise. Output is both complete traces.
"""
PROBE = """from engine import Decoder
def solve(row):
    size,cut,*tail=row
    b=bytes(tail)
    d=Decoder()
    head=d.feed(b[:cut])
    snap=d.save()
    def finish(state,stride):
        out=head.copy()
        for i in range(cut,len(b),stride):
            out.extend(state.feed(b[i:i+stride]))
        return out
    a=finish(d,size)
    for stride in (1,3):
        e=Decoder()
        e.restore(snap)
        again=finish(e,stride)
        if again!=a:return [-1]
    return a+again
"""
REF = """class Decoder:
    def __init__(self):
        self.data={}
        self.pending=b''
    def save(self):return self.data.copy(),self.pending
    def restore(self,s):
        self.data=s[0].copy()
        self.pending=s[1]
    def feed(self,b):
        self.pending+=b
        out=[]
        while len(self.pending)>=2:
            end=int.from_bytes(self.pending[:2],'little')+2
            if len(self.pending)<end:break
            op,k=self.pending[2:4]
            if op==0:self.data.clear()
            if op==1:self.data[k]=int.from_bytes(self.pending[4:end],'little',signed=True)
            if op==2:out.extend([k,self.data.get(k,65536)])
            self.pending=self.pending[end:]
        return out
"""
ALT = """import struct
class Decoder:
    def __init__(self):
        self.table=[65536]*256
        self.buf=bytearray()
    def save(self):return tuple(self.table),bytes(self.buf)
    def restore(self,s):self.table,self.buf=list(s[0]),bytearray(s[1])
    def feed(self,b):
        result=[]
        for c in b:
            self.buf.append(c)
            if len(self.buf)<2 or len(self.buf)<self.buf[0]+256*self.buf[1]+2:continue
            cmd,k=self.buf[2:4]
            if not cmd:self.table=[65536]*256
            elif cmd==1:self.table[k]=struct.unpack_from('<h',self.buf,4)[0]
            else:result.extend((k,self.table[k]))
            self.buf.clear()
        return result
"""
START = """from copy import deepcopy
class Decoder:
    def __init__(self):
        self.b=b''
        self.item=None
    def save(self):return deepcopy(vars(self))
    def restore(self,s):vars(self).update(s)
    def feed(self,b):
        self.b+=b
        out=[]
        while len(self.b)>=4 and len(self.b)>=self.b[0]+2:
            _,_,op,key=self.b[:4]
            if op==1 and not self.item:self.item=[key,self.b[4]]
            elif op==2:out+=self.item or []
            self.b=self.b[2+self.b[0]:]
        return out
"""


def build():
    return python(
        "PY-054",
        "Streaming schema changes",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "sign": ("signed=True", "signed=False"),
            "reset": ("self.data.clear()", "pass"),
            "replace": ("if op==1:", "if op==1 and k not in self.data:"),
        },
        PROBE,
    )
