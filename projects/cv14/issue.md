# Depth registration with occlusion

Register a pitched depth image into a same-size rectified color camera. The
input is [width,height,pitch,fx,fy,cx,cy,tx,ty,tz,...depths] in millimeters
and pixels. Pitch counts samples. Use only visible columns, skip nonpositive
depths, backproject integer pixel centers with the intrinsics, add translation
(tx,ty,tz) from depth to color space, reject transformed z <= 0, then reproject
using the same intrinsics. Quantize each coordinate via floor(value+0.5).
Discard projections outside the color image. When samples collide, nearest
transformed z wins, then lower packed source ID (y*width+x). Emit a row-major
image of winning packed IDs, with -1 for uncovered pixels. No occlusion filling.
Use double precision. Inputs have modest magnitudes and positive focal lengths.
