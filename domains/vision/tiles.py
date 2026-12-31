from controller.collection_tasks import python


def cases():
    for k in range(28):
        x = 2 + k % 3
        points = {
            (1, y, u) for y in range(2, 7) for u in range(x, x + 5) if y in (2, 6) or u in (x, x + 4)
        }
        if k % 4 and k % 7:
            points.add((1, 10, 12))
        if k >= 4 and k % 7:
            if k % 4 != 0:
                points.update([(1, 7, x + 5), (1, 8, x + 6)])
            if k % 4 != 1:
                points.update([(2, 6, x + 4), (2, 6, x + 3)])
            if k % 4 != 2:
                points.add((1, 0, 0))
        yield [14 + k, 12, k % 2, *[v for p in sorted(points) for v in p]]


def oracle(row):
    points = set(zip(*[iter(row[3:])] * 3))
    out = []
    while points:
        a = min(points)
        queue = [a]
        points.remove(a)
        for c, y, x in queue:
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    q = (c, y + dy, x + dx)
                    if q in points:
                        points.remove(q)
                        queue.append(q)
        edges = sum(
            (c, y + dy, x + dx) not in queue
            for c, y, x in queue
            for dy, dx in ((1, 0), (0, 1), (-1, 0), (0, -1))
        )
        out.extend([*a, len(queue), sum(x for _, _, x in queue), sum(y for _, y, _ in queue), edges])
    return out


SPEC = """
Implement instances(width,height,tiles). Tiles (origin_x,origin_y,masks)
overlap, with arbitrary padding outside the image. masks is uint8 [2,H,W]
with independent binary class planes. Reconstruct by union in image
coordinates. Split each class by 8-connectivity. In ascending (class,
first row, first column) using the earliest pixel in row-major order,
emit [class (1-based),first row,first column,area,sum x,sum y,perimeter].
Perimeter counts unit edges against background including holes and image
exterior in that class. Return one flat integer list, coordinates 0-based.
"""
PROBE = """import numpy as np
from engine import instances
def solve(row):
    w,h,rev,*data=row
    canvas=np.zeros((2,h,w),np.uint8)
    for c,y,x in zip(*[iter(data)]*3):canvas[c-1,y,x]=1
    tiles=[]
    for y in range(-2,h,6):
        for x in range(-2,w,6):
            tile=np.ones((2,9,9),np.uint8)
            y0,x0=max(0,y),max(0,x)
            y1,x1=min(h,y+9),min(w,x+9)
            tile[:,y0-y:y1-y,x0-x:x1-x]=canvas[:,y0:y1,x0:x1]
            tiles.append((x,y,tile))
    return instances(w,h,tiles[::-1] if rev else tiles)
"""
REF = """import cv2
import numpy as np
def instances(width,height,tiles):
    canvas=np.zeros((2,height,width),np.uint8)
    for x,y,a in tiles:
        l,t=max(0,x),max(0,y)
        b,r=min(height,y+a.shape[1]),min(width,x+a.shape[2])
        canvas[:,t:b,l:r]|=a[:,t-y:b-y,l-x:r-x]
    result=[]
    for c,mask in enumerate(canvas,1):
        n,labels=cv2.connectedComponents(mask,connectivity=8)
        for i in range(1,n):
            y,x=np.where(labels==i)
            b=np.pad((labels==i).astype(int),1)
            p=sum(abs(np.diff(b,axis=k)).sum() for k in (0,1))
            result.append([c,y[0],x[0],len(y),x.sum(),y.sum(),p])
    return [int(v) for z in sorted(result) for v in z]
"""
ALT = """def instances(width,height,tiles):
    pixels=set()
    for x,y,a in tiles:
        for i,j,k in zip(*a.nonzero()):
            if 0<=x+k<width and 0<=y+j<height:pixels.add((int(i)+1,int(y+j),int(x+k)))
    parts={}
    for c,y,x in sorted(pixels):
        adjacent={(c,y+v,x+u) for v in (-1,0,1) for u in (-1,0,1)}
        comp={(c,y,x)}
        for p in list(parts):
            if parts[p]&adjacent:comp.update(parts.pop(p))
        parts[min(comp)]=comp
    out=[]
    for key,group in sorted(parts.items()):
        p=4*len(group)-2*sum(((c,y+1,x) in group)+((c,y,x+1) in group) for c,y,x in group)
        out.extend([*key,len(group),sum(x for c,y,x in group),sum(y for c,y,x in group),p])
    return out
"""
START = REF.replace("enumerate(canvas,1)", "enumerate(canvas[:1],1)").replace(
    "range(1,n)", "range(1,min(n,2))"
)


def build():
    return python(
        "CV-054",
        "Tiled instance segmentation",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "connectivity": ("connectivity=8", "connectivity=4"),
            "class": ("enumerate(canvas,1)", "enumerate(canvas[:1],1)"),
            "border": ("result=[]", "canvas[:,:,0]=0\n    result=[]"),
        },
        PROBE,
    )
