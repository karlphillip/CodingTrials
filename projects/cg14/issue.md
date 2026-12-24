# Homogeneous frustum clipping with varying W

The clipping stage discards partial triangles. Input is exactly three [x,y,z,w,u]
vertices in clip space with positive w and an undivided varying u. Clip the
ordered polygon successively against x+w>=0, w-x>=0, y+w>=0, w-y>=0, z>=0,
w-z>=0, IN THAT ORDER. For each pass traverse previous to current, starting
with last to first. Emit an intersection only when distances have strictly
opposite signs. Interpolate all five components linearly in clip space, then
emit the current vertex if inside or on-plane. Preserve order and multiplicity,
including degenerate results. After all passes emit [x/w,y/w,z/w,1/w,u/w] per
remaining vertex. Return [] if empty. Use double precision. Inputs avoid
ambiguous near-zero classifications except exact on-plane vertices.
