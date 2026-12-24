#pragma once
#include "types.hpp"
#include <array>
using Vertex = std::array<double,5>;
Row clip(std::vector<Vertex> polygon);
