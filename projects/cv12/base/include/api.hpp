#pragma once
#include "types.hpp"
struct Size { int w,h; };
struct Mapping { Size original,canvas,resized; };
struct Box { int label; double x0,y0,x1,y1; };
std::vector<Box> restore(Mapping m,const std::vector<Box>& input);
