from controller.collection_tasks import python


def cases():
    for k in range(28):
        steps = [(1, 0, k + 1, 0, 0)]
        if k % 7:
            steps += [(1, 1, k % 2, 0, 0), (2, 2, 0, 1, 0), (2, 3, 1, 2, 0)]
            if k >= 4:
                steps += [
                    (3, 4, 1, 0, 5),
                    (2, 5, 3, 4, 0),
                    (1, 1, 1 - k % 2, 0, 0),
                    (1, 0, k + 9, 0, 0),
                    (0, 0, 0, 0, 0),
                    (0, 0, 0, 0, 0),
                    (1, 5, 0, 0, 0),
                ]
                if k % 5 == 0:
                    steps = steps[:-3]  # No undo after activation.
                if k % 5 == 1:
                    steps[5] = (2, 5, 2, 3, 0)  # Keep both IF branches acyclic.
        yield [a for s in steps for a in s]


def oracle(row):
    state = [(1, 0, 0, 0)] * 6
    undo = []
    out = []

    def evaluate(i, seen):
        if i in seen:
            raise ValueError
        seen.add(i)
        op, x, y, z = state[i]
        try:
            if op == 1:
                return x
            if op == 2:
                return sum(evaluate(j, seen) for j in range(x, y + 1))
            return evaluate(y if evaluate(x, seen) else z, seen)
        finally:
            seen.remove(i)

    def value(i):
        try:
            return evaluate(i, set())
        except ValueError:
            return -1

    for op, i, x, y, z in zip(*[iter(row)] * 5):
        old = state[:]
        if op == 0:
            i, formula = undo.pop()
        else:
            undo.append((i, state[i]))
            formula = (op, x, y, z)

        def affected(j, path):
            if j == i:
                return True
            if j in path:
                return False
            t, a, b, c = old[j]
            if t == 1:
                return False
            if t == 2:
                return any(affected(p, path | {j}) for p in range(a, b + 1))
            if affected(a, path | {j}):
                return True
            return value(a) != -1 and affected(b if value(a) else c, path | {j})

        out.append(sum(1 << j for j in range(6) if affected(j, set())))
        state[i] = formula
        out.extend(map(value, range(6)))
    return out


SPEC = """
solve(row) processes five-integer edits [op,i,x,y,z] on six cells initially
constant zero. 1 sets i to nonnegative x. 2 sets i to the inclusive sum of
cells x..y. 3 sets i to IF(cell x,cell y,cell z), with zero false. 0 undoes
the most recent un-undone edit (guaranteed, ignore other fields). A cycle
or dependency on a cycle gives -1. Sum depends on the entire range even on
error. IF depends only on x and the selected cell, or only on x when x
errors. For each edit including undo emit a bit mask BEFORE the change for
the edited cell and every cell transitively depending on it via active
edges, even if values remain equal, then six values AFTER. Concatenate.
"""
REF = """def solve(row):
    cells=[(1,0,0,0)]*6
    history=[]
    out=[]
    def read(j,path=()):
        if j in path:return -1
        t,x,y,z=cells[j]
        if t==1:return x
        if t==2:
            a=[read(p,path+(j,)) for p in range(x,y+1)]
            return -1 if -1 in a else sum(a)
        test=read(x,path+(j,))
        if test<0:return -1
        return read(y if test else z,path+(j,))
    for op,i,a,b,c in zip(*[iter(row)]*5):
        if op==0:i,new=history.pop()
        else:
            history.append((i,cells[i]))
            new=(op,a,b,c)
        dirty={i}
        for _ in range(6):
            for j,(t,x,y,z) in enumerate(cells):
                links=set()
                if t==2:links.update(range(x,y+1))
                if t==3:
                    links.add(x)
                    if read(x)>=0:links.add(y if read(x) else z)
                if dirty & links:dirty.add(j)
        out.append(sum(1<<j for j in dirty))
        cells[i]=new
        out.extend(map(read,range(6)))
    return out
"""
ALT = """def solve(row):
    sheet=[(1,0,0,0)]*6
    undo=[]
    values=[0]*6
    result=[]
    for op,index,*args in zip(*[iter(row)]*5):
        if op:
            undo.append((index,sheet[index]))
            expr=(op,*args)
        else:index,expr=undo.pop()
        mask=1<<index
        for _ in range(6):
            for i,(tag,x,y,z) in enumerate(sheet):
                uses=[] if tag==1 else range(x,y+1) if tag==2 else [x]+([] if values[x]<0 else [y if values[x] else z])
                if any(mask>>p&1 for p in uses):mask|=1<<i
        sheet[index]=expr
        values=[-1]*6
        for _ in range(6):
            for j,(tag,x,y,z) in enumerate(sheet):
                if tag==1:values[j]=x
                if tag==2 and min(values[x:y+1])>=0:values[j]=sum(values[x:y+1])
                if tag==3 and values[x]>=0:values[j]=values[y if values[x] else z]
        result.extend([mask,*values])
    return result
"""
START = """def solve(row):
    ans=[]
    v=[0]*6
    for op,i,x,y,z in zip(*[iter(row)]*5):
        if op==1:v[i]=x
        if op==2:v[i]=sum(v[x:y])
        if op==3:v[i]=v[y if v[x] else z]
        ans.extend([1<<i,*v])
    return ans
"""


def build():
    return python(
        "PY-059",
        "Incremental formula engine",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "branches": ("links.add(x)", "links.update((x,y,z))"),
            "undo": ("history.pop()", "history.pop(0)"),
            "cycle": ("in path:return -1", "in path:return 0"),
        },
    )
