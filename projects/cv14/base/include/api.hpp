#pragma once
#include "types.hpp"
struct Rig { int w,h,pitch; double fx,fy,cx,cy,tx,ty,tz; };
Row align_depth(const Rig& r,const Row& data);
