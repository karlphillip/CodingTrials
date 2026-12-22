#pragma once
#include "types.hpp"
#include <array>
using Vec = std::array<double,3>;
struct Eye { Vec position; std::array<Vec,3> rows; double fx,fy,cx,cy,nearZ; };
Vec screen(const Eye& eye, Vec origin, Vec offset);
