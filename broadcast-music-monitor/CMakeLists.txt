cmake_minimum_required(VERSION 3.25)
project(broadcast_music_monitor VERSION 1.0.0
  DESCRIPTION "Audio fingerprinting that logs which recordings a radio station played" LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

option(ENABLE_SANITIZERS "Build with AddressSanitizer and UndefinedBehaviorSanitizer" OFF)
option(BUILD_BENCHMARKS "Build the benchmark program" OFF)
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
      -fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=all -O1)
    target_link_options(project_options INTERFACE -fsanitize=address,undefined)
  endif()
endif()

find_package(Threads REQUIRED)

add_library(bmm_core
  src/band_baseline.cpp
  src/broadcast.cpp
  src/constellation.cpp
  src/core.cpp
  src/dsp.cpp
  src/evaluation.cpp
  src/fft.cpp
  src/index.cpp
  src/matcher.cpp
  src/monitor.cpp
  src/royalty.cpp
  src/synth.cpp
  src/wav.cpp
)
target_include_directories(bmm_core PUBLIC include)
target_link_libraries(bmm_core PUBLIC project_options Threads::Threads)

add_executable(bmm apps/main.cpp)
target_link_libraries(bmm PRIVATE bmm_core)

if(BUILD_BENCHMARKS)
  add_executable(bmm_bench bench/bench_main.cpp)
  target_link_libraries(bmm_bench PRIVATE bmm_core)
endif()

if(BUILD_TESTING)
  include(FetchContent)
  FetchContent_Declare(googletest
    URL https://github.com/google/googletest/archive/refs/tags/v1.15.2.tar.gz
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE
    SYSTEM)
  set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
  set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
  FetchContent_MakeAvailable(googletest)

  add_executable(bmm_tests
    tests/constellation_test.cpp
    tests/core_test.cpp
    tests/dsp_test.cpp
    tests/index_test.cpp
    tests/matcher_test.cpp
    tests/monitor_test.cpp
    tests/royalty_test.cpp
    tests/wav_test.cpp
  )
  target_link_libraries(bmm_tests PRIVATE bmm_core GTest::gtest_main)
  include(GoogleTest)
  gtest_discover_tests(bmm_tests DISCOVERY_TIMEOUT 60)
endif()
