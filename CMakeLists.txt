cmake_minimum_required(VERSION 3.14)
project(XRDSpherical
    VERSION 1.0.0
    DESCRIPTION "Hydro-only spherical Bondi accretion validation solver"
    LANGUAGES CXX
)

# ─── C++ Standard ───────────────────────────────────────────
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# ─── Compiler Flags ─────────────────────────────────────────
# Release by default
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_FLAGS_RELEASE "-O2 -DNDEBUG")
set(CMAKE_CXX_FLAGS_DEBUG   "-g -O0 -Wall -Wextra -Wpedantic -fsanitize=address,undefined")

# ─── OpenMP (optional, for future parallelization) ──────────
find_package(OpenMP)

# ─── Source Files ────────────────────────────────────────────
set(SOURCES
    src/main.cpp
    src/config.cpp
    src/hydro_solver_sph.cpp
    src/hllc_solver.cpp
    src/bondi_solution.cpp
    src/initial_condition_sph.cpp
    src/mc_engine.cpp
)

# ─── Executable ─────────────────────────────────────────────
add_executable(xrd_spherical ${SOURCES})

# Include directory so #include "config.h" etc. still work
target_include_directories(xrd_spherical PRIVATE ${CMAKE_SOURCE_DIR}/include)

# Link OpenMP if found
if(OpenMP_CXX_FOUND)
    target_link_libraries(xrd_spherical PRIVATE OpenMP::OpenMP_CXX)
    message(STATUS "OpenMP found — parallel loops enabled")
else()
    message(STATUS "OpenMP not found — single-threaded build")
endif()

# ─── Install ────────────────────────────────────────────────
install(TARGETS xrd_spherical DESTINATION bin)

# ─── Info ────────────────────────────────────────────────────
message(STATUS "Build type: ${CMAKE_BUILD_TYPE}")
message(STATUS "CXX Compiler: ${CMAKE_CXX_COMPILER_ID} ${CMAKE_CXX_COMPILER_VERSION}")
