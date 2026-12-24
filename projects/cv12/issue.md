# Undo asymmetric letterboxing

Coordinate restoration drifts on odd padding and non-square resize ratios.
Input starts [original width,original height,canvas width,canvas height,actual
resized width,actual resized height]. Each subsequent detection is
[label,x0,y0,x1,y1] with continuous half-open pixel EDGE coordinates in canvas
space. Extra columns/rows are split evenly with any odd remainder on the right
or bottom. Use the actual integer pad offset and independent axis scales.
Map to original coordinates, clip to [0,width] x [0,height], and drop any
nonpositive area box including reversed axes. Never sort or round the edges.
Return the same five fields for surviving boxes in original order.
