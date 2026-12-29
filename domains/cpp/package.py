"""CP-024. Build, install, move and consume both linkage variants inside the worker."""

from controller.challenge import Challenge, project, variant


class Package(Challenge):
    def prompt(self):
        context = "\n\n".join("@@ " + path + "\n" + body.rstrip()
                              for path, body in self.base.items() if path.startswith("producer/"))
        return (self.statement + "\nBoth release and ASan/UBSan builds must pass. "
                "Return the complete replacement producer/CMakeLists.txt only. "
                "No prose or fences.\n\nProject files\n" + context)

    def packet(self, files, indices, mode):
        # Select the independent consumer(s) before configuration. No version
        # matrix or Core executable runs during development feedback.
        job = super().packet(files, indices, mode)
        dev = any(i < self.dev for i in indices)
        hidden = any(i >= self.dev for i in indices)
        flags = f"set(DEV {int(dev)})\nset(HIDDEN {int(hidden)})\n"
        tree = job["files"]
        for path in ("CMakeLists.txt", "client/CMakeLists.txt"):
            tree[path] = flags + tree[path]
        return job


SPEC = """
Repair producer/CMakeLists.txt for Rotor 2.4.1. Use CMake 3.25+, C++20 and the
provided sources. Only edit that file. No external processes, generated C++,
network, hardcoded absolute paths, changes outside the producer or test-specific logic.
The locked harness builds and installs twice with Ninja, BUILD_SHARED_LIBS OFF
and ON. It moves the prefix to a path containing spaces and removes the producer
source and build trees from their original locations before downstream configuration.

Respect relative GNUInstallDirs CMAKE_INSTALL_LIBDIR and CMAKE_INSTALL_INCLUDEDIR.
Install public rotor/*.hpp, and place the package in <libdir>/cmake/Rotor.
find_package(Rotor CONFIG) must be repeatable and provide version 2.4.1 with
same-major compatibility. Rotor::Core and Rotor::Filter must be exported libraries
of the requested kind. Core implements core.cpp and privately links gear.cpp as
a separate always-static library. Filter implements filter.cpp, publicly linking
Core. Both targets must expose the installed include root, cxx_std_20 and
ROTOR_ABI=24 to consumers. Never propagate ROTOR_BUILDING (a private build macro).
All object code must be suitable for shared linking. Two independent downstream
executables each compile two translation units, linking just one target. The filter
consumer also directly uses Core. They must run from the relocated install tree.
The locked probe returns [1] per satisfied property and [0] on failure.
"""

HEAD = """cmake_minimum_required(VERSION 3.25)
project(Rotor VERSION 2.4.1 LANGUAGES CXX)
include(GNUInstallDirs)
include(CMakePackageConfigHelpers)

add_library(Gear STATIC gear.cpp)
add_library(Core core.cpp)
add_library(Filter filter.cpp)
target_link_libraries(Core PRIVATE Gear)
target_link_libraries(Filter PUBLIC Core)
set_target_properties(Gear Core Filter PROPERTIES POSITION_INDEPENDENT_CODE ON)
foreach(t Core Filter)
  target_include_directories(${t} PUBLIC
    "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>"
    "$<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>")
  target_compile_features(${t} PUBLIC cxx_std_20)
  target_compile_definitions(${t} PUBLIC ROTOR_ABI=24 PRIVATE ROTOR_BUILDING)
endforeach()
"""
INSTALL = """set(pkg "${CMAKE_INSTALL_LIBDIR}/cmake/Rotor")
install(TARGETS Gear Core Filter EXPORT RotorTargets
  LIBRARY DESTINATION "${CMAKE_INSTALL_LIBDIR}"
  ARCHIVE DESTINATION "${CMAKE_INSTALL_LIBDIR}")
install(DIRECTORY include/ DESTINATION "${CMAKE_INSTALL_INCLUDEDIR}")
install(EXPORT RotorTargets NAMESPACE Rotor:: DESTINATION "${pkg}")
write_basic_package_version_file("${CMAKE_CURRENT_BINARY_DIR}/RotorConfigVersion.cmake"
    COMPATIBILITY SameMajorVersion)
file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/RotorConfig.cmake"
     [=[include("${CMAKE_CURRENT_LIST_DIR}/RotorTargets.cmake")
]=])
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/RotorConfig.cmake"
              "${CMAKE_CURRENT_BINARY_DIR}/RotorConfigVersion.cmake" DESTINATION "${pkg}")
"""
ALT = """set(dest "${CMAKE_INSTALL_LIBDIR}/cmake/Rotor")
install(TARGETS Core Filter Gear EXPORT RotorFiles)
install(DIRECTORY include/rotor DESTINATION "${CMAKE_INSTALL_INCLUDEDIR}")
install(EXPORT RotorFiles FILE RotorConfig.cmake NAMESPACE Rotor:: DESTINATION "${dest}")
write_basic_package_version_file(RotorConfigVersion.cmake
    VERSION 2.4.1 COMPATIBILITY SameMajorVersion)
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/RotorConfigVersion.cmake" DESTINATION "${dest}")
"""

# One configure per consumer tree. Return individual flags even if a nested
# project cannot configure or link, so unrelated passing properties survive.
OUTER = r"""cmake_minimum_required(VERSION 3.25)
project(Probe LANGUAGES CXX)
set(work "${CMAKE_BINARY_DIR}")
set(src "${CMAKE_SOURCE_DIR}")
set(flags "-DCMAKE_CXX_FLAGS=${CMAKE_CXX_FLAGS} -fPIC")
file(WRITE "${work}/checks.hpp" "constexpr int checks[2][14]={\n")
foreach(kind OFF ON)
  set(stage "${work}/stage-${kind}")
  set(moved "${work}/moved package ${kind}")
  set(build "${work}/producer-${kind}")
  set(test "${work}/consumer-${kind}")
  set(lib "lib/rotor-abi")
  set(inc "headers/abi24")
  execute_process(COMMAND "${CMAKE_COMMAND}" -G Ninja -S "${src}/producer" -B "${build}"
      "${flags}" "-DBUILD_SHARED_LIBS=${kind}" "-DCMAKE_INSTALL_PREFIX=${stage}"
      "-DCMAKE_INSTALL_LIBDIR=${lib}" "-DCMAKE_INSTALL_INCLUDEDIR=${inc}"
      RESULT_VARIABLE status)
  if(status EQUAL 0)
    execute_process(COMMAND "${CMAKE_COMMAND}" --build "${build}" --target install -j2
                    RESULT_VARIABLE status)
  endif()
  if(status EQUAL 0 AND EXISTS "${stage}")
    file(RENAME "${stage}" "${moved}")
    file(RENAME "${src}/producer" "${src}/held")
    file(RENAME "${build}" "${build}-held")
    execute_process(COMMAND "${CMAKE_COMMAND}" -G Ninja -S "${src}/client" -B "${test}"
      "${flags}" "-DROOT=${moved}" "-DDIR=${moved}/${lib}/cmake/Rotor"
      "-DINC=${moved}/${inc}" "-DLIB=${moved}/${lib}" "-DSHARED=${kind}"
      RESULT_VARIABLE configured)
    set(row "1,")
    if(EXISTS "${test}/bits")
      file(READ "${test}/bits" bits)
      string(APPEND row "${bits}")
    else()
      string(APPEND row "0,0,0,0,0,0,0,0,0,0,0,")
    endif()
    foreach(target Core Filter)
      set(ok 0)
      if(configured EQUAL 0 AND ((HIDDEN AND target STREQUAL Core) OR (DEV AND target STREQUAL Filter)))
        execute_process(COMMAND "${CMAKE_COMMAND}" --build "${test}" --target ${target} -j2
                        RESULT_VARIABLE linked)
        if(linked EQUAL 0)
          execute_process(COMMAND "${test}/${target}" RESULT_VARIABLE ran)
          if(ran EQUAL 0)
            set(ok 1)
          endif()
        endif()
      endif()
      string(APPEND row "${ok},")
    endforeach()
    file(RENAME "${src}/held" "${src}/producer")
  else()
    set(row "0,")
  endif()
  file(APPEND "${work}/checks.hpp" "{${row}},\n")
endforeach()
file(APPEND "${work}/checks.hpp" "};\n")
add_executable(probe main.cpp)
target_include_directories(probe PRIVATE "${work}")
"""

CLIENT = """cmake_minimum_required(VERSION 3.25)
project(Client LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
set(Rotor_DIR "${DIR}")
find_package(Rotor CONFIG REQUIRED NO_DEFAULT_PATH PATHS "${DIR}")
if(NOT HIDDEN)
  add_executable(Filter Filter.cpp other.cpp)
  target_link_libraries(Filter PRIVATE Rotor::Filter)
  return()
endif()
find_package(Rotor CONFIG REQUIRED NO_DEFAULT_PATH PATHS "${DIR}")
set(bits "")
macro(bit)
  if(${ARGN})
    string(APPEND bits "1,")
  else()
    string(APPEND bits "0,")
  endif()
endmacro()
bit(Rotor_VERSION VERSION_EQUAL "2.4.1")
if(SHARED)
  set(expected SHARED_LIBRARY)
else()
  set(expected STATIC_LIBRARY)
endif()
foreach(t Core Filter)
  get_target_property(kind Rotor::${t} TYPE)
  get_target_property(location Rotor::${t} LOCATION)
  get_target_property(roots Rotor::${t} INTERFACE_INCLUDE_DIRECTORIES)
  get_target_property(features Rotor::${t} INTERFACE_COMPILE_FEATURES)
  get_target_property(defs Rotor::${t} INTERFACE_COMPILE_DEFINITIONS)
  get_filename_component(folder "${location}" DIRECTORY)
  bit(kind STREQUAL expected)
  bit(folder STREQUAL LIB)
  bit(INC IN_LIST roots)
  bit("cxx_std_20" IN_LIST features)
  bit("ROTOR_ABI=24" IN_LIST defs AND NOT "ROTOR_BUILDING" IN_LIST defs)
  add_executable(${t} ${t}.cpp other.cpp)
  target_link_libraries(${t} PRIVATE Rotor::${t})
endforeach()
file(WRITE "${CMAKE_BINARY_DIR}/bits" "${bits}")
find_package(Rotor 2.1 CONFIG REQUIRED NO_DEFAULT_PATH PATHS "${DIR}")
find_package(Rotor 3 CONFIG QUIET NO_DEFAULT_PATH PATHS "${DIR}")
if(Rotor_FOUND)
  message(FATAL_ERROR "Unexpected major version")
endif()
"""

CONSUMER = """#include "checks.hpp"
#include "types.hpp"
Row solve(const Row& r){return {double(checks[int(r[0])][int(r[1])])};}
"""

FILES = {
    "CMakeLists.txt": OUTER,
    "client/CMakeLists.txt": CLIENT,
    "client/Core.cpp": '#include <rotor/core.hpp>\nint other();\nint main(){return core(3)!=11 || other()!=9;}\n',
    "client/Filter.cpp": '#include <rotor/filter.hpp>\nint other();\nint main(){return filter(3)!=33 || other()!=9;}\n',
    "client/other.cpp": """#include <rotor/core.hpp>
#if defined(ROTOR_BUILDING) || ROTOR_ABI != 24 || __cplusplus < 202002L
#error wrong usage requirements
#endif
int other(){return core(2);}
""",
    "producer/include/rotor/core.hpp": "#pragma once\nint core(int);\n",
    "producer/include/rotor/filter.hpp": "#pragma once\n#include <rotor/core.hpp>\nint filter(int);\n",
    "producer/gear.cpp": "int gear(int x){return 2*x+5;}\n",
    "producer/core.cpp": '#include <rotor/core.hpp>\nint gear(int);\nint core(int x){return gear(x);}\n',
    "producer/filter.cpp": '#include <rotor/filter.hpp>\nint filter(int x){return 3*core(x);}\n',
}


def build():
    good = HEAD+INSTALL
    flags = [0, 13, 1, 2, 3, 4, 5, 6, 12, 7, 8, 9, 10, 11]
    return project("CP-024", "Install a relocatable component package", SPEC,
                   ([mode, i] for i in flags for mode in (0, 1)), lambda row: [1],
                   CONSUMER, good, HEAD+ALT,
                   variant(good, ("Filter PUBLIC Core", "Filter PRIVATE Core"),
                           ("cxx_std_20", "cxx_std_17"),
                           ("PRIVATE ROTOR_BUILDING", "PUBLIC ROTOR_BUILDING"),
                           ("SameMajorVersion", "ExactVersion"),
                           ("${CMAKE_INSTALL_INCLUDEDIR}>", "${CMAKE_INSTALL_PREFIX}/include>")), {
                       "wrong_abi": variant(good, ("ROTOR_ABI=24", "ROTOR_ABI=23")),
                       "source_include": variant(good, ("${CMAKE_INSTALL_INCLUDEDIR}>",
                                                        "${CMAKE_INSTALL_PREFIX}/include>")),
                       "exact_version": variant(good, ("SameMajorVersion", "ExactVersion")),
                   }, files=FILES, editable="producer/CMakeLists.txt", kind=Package)
