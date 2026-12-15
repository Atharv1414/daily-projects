cmake_minimum_required(VERSION 3.25)
project(water_network_simulator VERSION 1.0.0
  DESCRIPTION "Pressure, burst and isolation modelling for water distribution networks" LANGUAGES CXX)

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

add_library(hyd_core
  src/generator.cpp
  src/inp.cpp
  src/isolation.cpp
  src/locator.cpp
  src/network.cpp
  src/simulation.cpp
  src/solver.cpp
  src/sparse_ldl.cpp
)
target_include_directories(hyd_core PUBLIC include)
target_link_libraries(hyd_core PUBLIC project_options Threads::Threads)

add_executable(wns apps/main.cpp)
target_link_libraries(wns PRIVATE hyd_core)

if(BUILD_TESTING)
  include(FetchContent)
  FetchContent_Declare(googletest
    URL https://github.com/google/googletest/archive/refs/tags/v1.15.2.tar.gz
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE
    SYSTEM)
  set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
  set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
  FetchContent_MakeAvailable(googletest)

  add_executable(hyd_tests
    tests/sparse_ldl_test.cpp
    tests/solver_test.cpp
    tests/epanet_test.cpp
    tests/inp_test.cpp
    tests/simulation_test.cpp
    tests/isolation_test.cpp
    tests/locator_test.cpp
  )
  target_compile_definitions(hyd_tests PRIVATE
    HYD_TEST_DATA="${CMAKE_CURRENT_SOURCE_DIR}/tests/data")
  target_link_libraries(hyd_tests PRIVATE hyd_core GTest::gtest_main)
  include(GoogleTest)
  gtest_discover_tests(hyd_tests DISCOVERY_TIMEOUT 60)
endif()
