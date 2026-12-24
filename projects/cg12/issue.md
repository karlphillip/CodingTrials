# Camera jitter across world-origin rebases

A tiled globe flickers when switching origins. All inputs are binary64.
First 3 entries give camera world position, next 9 a row-major world-to-view
rotation multiplying column vectors. Then fx,fy,cx,cy,near. Each remaining 6
values are a world-space tile origin and an object offset local to that tile.
Compute view coordinates from ((origin - camera) + offset), preserving small
offsets at absolute coordinates up to 1e12. Positive view z faces forward. Emit
[u,v,z] with u=cx+fx*x/z and v=cy-fy*y/z for z >= near, else [-1,-1,-1].
Only near-plane rejection applies. Keep output order. Do not convert world
coordinates to float. Intrinsics and near are positive.
