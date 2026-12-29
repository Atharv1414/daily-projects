cmake_minimum_required(VERSION 3.25)
project(race_timing_engine VERSION 1.0.0 DESCRIPTION "Chip timing engine for mass-participation races" LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

option(ENABLE_SANITIZERS "Build with AddressSanitizer and UndefinedBehaviorSanitizer" OFF)
include(CTest)  # defines BUILD_TESTING (ON by default)

# Strict warnings for our own targets only (third-party code is included as SYSTEM).
add_library(project_options INTERFACE)
if(MSVC)
  target_compile_options(project_options INTERFACE /W4 /WX /permissive-)
else()
  target_compile_options(project_options INTERFACE
    -Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wsign-conversion
    -Wnon-virtual-dtor -Wold-style-cast -Woverloaded-virtual -Wnull-dereference -Werror)
  if(ENABLE_SANITIZERS)
    target_compile_options(project_options INTERFACE
      -fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=all)
    target_link_options(project_options INTERFACE -fsanitize=address,undefined)
  endif()
endif()

find_package(Threads REQUIRED)

add_library(rt_core
  src/chain.cpp
  src/clock.cpp
  src/crossings.cpp
  src/integrity.cpp
  src/leaderboard.cpp
  src/model.cpp
  src/pipeline.cpp
  src/report.cpp
  src/results.cpp
  src/simulator.cpp
  src/snapshot.cpp
)
target_include_directories(rt_core PUBLIC include)
target_link_libraries(rt_core PUBLIC project_options Threads::Threads)

add_executable(marshgate apps/main.cpp)
target_link_libraries(marshgate PRIVATE rt_core)

if(BUILD_TESTING)
  include(FetchContent)
  FetchContent_Declare(googletest
    URL https://github.com/google/googletest/archive/refs/tags/v1.15.2.tar.gz
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE
    SYSTEM)
  set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
  set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
  FetchContent_MakeAvailable(googletest)

  add_executable(rt_tests
    tests/chain_test.cpp
    tests/clock_test.cpp
    tests/crossings_test.cpp
    tests/integrity_test.cpp
    tests/leaderboard_test.cpp
    tests/pipeline_test.cpp
    tests/results_test.cpp
    tests/simulator_test.cpp
    tests/snapshot_test.cpp)
  target_link_libraries(rt_tests PRIVATE rt_core GTest::gtest_main)
  include(GoogleTest)
  gtest_discover_tests(rt_tests DISCOVERY_TIMEOUT 120)
endif()
