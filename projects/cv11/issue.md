# Padded BGRA mask extraction

The beacon detector mistakes padding for pixels and loses targets at borders.
Read the first width BGRA pixels of each row. Stride is measured in FOUR-BYTE
PIXELS. Start with alpha >= 128, red >= cutoff and red at least 20 greater than
both blue and green. Use mathematical differences. Close this binary mask with a
3x3 square (one dilation then one erosion, constant zero OUTSIDE the image at
both steps). Clear locations with alpha < 128 again after closing. Extract
8-connected components of at least min_area pixels. Emit half-open bounding
boxes [x0,y0,x1,y1,area] in order of FIRST FOREGROUND PIXEL in row-major order.
Use OpenCV for morphology. Input is a 1-D uint8 NumPy array in the module API.
