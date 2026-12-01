cmake_minimum_required(VERSION 3.25)
project(product_catalogue_cache VERSION 1.0.0
  DESCRIPTION "Sharded W-TinyLFU cache for an online shop's product catalogue" LANGUAGES CXX)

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
      -fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=all)
    target_link_options(project_options INTERFACE -fsanitize=address,undefined)
  endif()
endif()

find_package(Threads REQUIRED)

add_library(pcc_core
  src/frequency_sketch.cpp
  src/lru_list.cpp
  src/policy.cpp
  src/protocol.cpp
  src/random.cpp
  src/sharded_cache.cpp
  src/simulator.cpp
  src/timer_wheel.cpp
  src/workload.cpp
)
target_include_directories(pcc_core PUBLIC include)
target_link_libraries(pcc_core PUBLIC project_options Threads::Threads)

add_executable(pcc apps/main.cpp)
target_link_libraries(pcc PRIVATE pcc_core)

if(BUILD_BENCHMARKS)
  add_executable(pcc_bench bench/bench_main.cpp)
  target_link_libraries(pcc_bench PRIVATE pcc_core)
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

  add_executable(pcc_tests
    tests/sketch_test.cpp
    tests/policy_test.cpp
    tests/simulator_test.cpp
    tests/timer_wheel_test.cpp
    tests/sharded_cache_test.cpp
    tests/protocol_test.cpp
  )
  target_link_libraries(pcc_tests PRIVATE pcc_core GTest::gtest_main)
  include(GoogleTest)
  gtest_discover_tests(pcc_tests DISCOVERY_TIMEOUT 60)
endif()
