cmake_minimum_required(VERSION 3.25)
project(disclosure_sifter VERSION 1.0.0 DESCRIPTION "Cuts a disclosure email set down to what a person must read" LANGUAGES CXX)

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

add_library(disclosure_core
  src/cluster.cpp
  src/corpus.cpp
  src/diff.cpp
  src/generator.cpp
  src/load_file.cpp
  src/minhash.cpp
  src/review.cpp
  src/text.cpp
  src/threading.cpp
  src/uk_time.cpp
)
target_include_directories(disclosure_core PUBLIC include)
target_link_libraries(disclosure_core PUBLIC project_options Threads::Threads)

add_executable(sifter apps/main.cpp apps/measure.cpp)
target_link_libraries(sifter PRIVATE disclosure_core)

if(BUILD_TESTING)
  include(FetchContent)
  FetchContent_Declare(googletest
    URL https://github.com/google/googletest/archive/refs/tags/v1.15.2.tar.gz
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE
    SYSTEM)
  set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
  set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
  FetchContent_MakeAvailable(googletest)

  add_executable(disclosure_tests 
    tests/cluster_test.cpp
    tests/diff_test.cpp
    tests/load_file_test.cpp
    tests/minhash_test.cpp
    tests/review_test.cpp
    tests/text_test.cpp
    tests/threading_test.cpp
    tests/uk_time_test.cpp)
  target_link_libraries(disclosure_tests PRIVATE disclosure_core GTest::gtest_main)
  include(GoogleTest)
  gtest_discover_tests(disclosure_tests DISCOVERY_TIMEOUT 60)
endif()
