cmake_minimum_required(VERSION 3.25)
project(product_vector_search VERSION 1.0.0 DESCRIPTION "Filtered vector search for product catalogues" LANGUAGES CXX)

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

add_library(pvs_core
  src/attributes.cpp
  src/catalogue.cpp
  src/distance.cpp
  src/engine.cpp
  src/evaluation.cpp
  src/hnsw.cpp
  src/ivf.cpp
  src/quantizer.cpp
  src/snapshot.cpp
)
target_include_directories(pvs_core PUBLIC include)
target_link_libraries(pvs_core PUBLIC project_options Threads::Threads)

add_executable(pvs apps/main.cpp)
target_link_libraries(pvs PRIVATE pvs_core)

if(BUILD_TESTING)
  include(FetchContent)
  FetchContent_Declare(googletest
    URL https://github.com/google/googletest/archive/refs/tags/v1.15.2.tar.gz
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE
    SYSTEM)
  set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
  set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
  FetchContent_MakeAvailable(googletest)

  add_executable(pvs_tests
    tests/attributes_test.cpp
    tests/catalogue_test.cpp
    tests/distance_test.cpp
    tests/engine_test.cpp
    tests/hnsw_test.cpp
    tests/ivf_test.cpp
    tests/snapshot_test.cpp)
  target_link_libraries(pvs_tests PRIVATE pvs_core GTest::gtest_main)
  include(GoogleTest)
  gtest_discover_tests(pvs_tests DISCOVERY_TIMEOUT 60)
endif()
