cmake_minimum_required(VERSION 3.25)
project(flood_cat_loss_engine VERSION 1.0.0 DESCRIPTION "Flood catastrophe loss engine" LANGUAGES CXX)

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

add_library(cat_core
  src/distributions.cpp
  src/exposure.cpp
  src/hazard.cpp
  src/metrics.cpp
  src/region.cpp
  src/reinsurance.cpp
  src/simulation.cpp
  src/thread_pool.cpp
  src/vulnerability.cpp
)
target_include_directories(cat_core PUBLIC include)
target_link_libraries(cat_core PUBLIC project_options Threads::Threads)

add_executable(catloss apps/main.cpp)
target_link_libraries(catloss PRIVATE cat_core)

if(BUILD_TESTING)
  include(FetchContent)
  FetchContent_Declare(googletest
    URL https://github.com/google/googletest/archive/refs/tags/v1.15.2.tar.gz
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE
    SYSTEM)
  set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
  set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
  FetchContent_MakeAvailable(googletest)

  add_executable(cat_tests
    tests/distributions_test.cpp
    tests/exposure_test.cpp
    tests/hazard_test.cpp
    tests/reinsurance_test.cpp
    tests/thread_pool_test.cpp
    tests/vulnerability_test.cpp
    tests/simulation_test.cpp
    tests/metrics_test.cpp
  )
  target_link_libraries(cat_tests PRIVATE cat_core GTest::gtest_main)
  include(GoogleTest)
  gtest_discover_tests(cat_tests DISCOVERY_TIMEOUT 120)
endif()
