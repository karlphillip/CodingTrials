# Scene graph bounds after transform edits

In a forest of instances, local transforms map child to parent, or root to
world. parents[i] is -1 or a valid index in any order, with no cycles. Each
transform has 12 row-major entries of the first three rows of a 4x4 affine
matrix multiplying COLUMN vectors. Each node has a local axis-aligned box
[minX,minY,minZ,maxX,maxY,maxZ]. Return the tight WORLD axis-aligned box of each
node's own geometry in index order, not a subtree union. Handle negative scale
and shear. Do not repeatedly re-box intermediate results. The consumer calls
bounds after each edit, replacing a single local matrix, and concatenates the
outputs including the initial frame. Up to 128 nodes.
