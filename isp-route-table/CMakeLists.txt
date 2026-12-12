cmake_minimum_required(VERSION 3.25)
project(isp_route_table VERSION 1.0.0
  DESCRIPTION "BGP RIB and IPv4 forwarding table engine for an ISP edge router" LANGUAGES CXX)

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

add_library(rte_core
  src/best_path.cpp
  src/binary_trie.cpp
  src/damping.cpp
  src/dir24_8.cpp
  src/fib.cpp
  src/generator.cpp
  src/ipv4.cpp
  src/policy.cpp
  src/poptrie.cpp
  src/rib.cpp
  src/router.cpp
  src/update_stream.cpp
)
target_include_directories(rte_core PUBLIC include)
target_link_libraries(rte_core PUBLIC project_options Threads::Threads)

add_executable(rte apps/main.cpp)
target_link_libraries(rte PRIVATE rte_core)

if(BUILD_TESTING)
  include(FetchContent)
  FetchContent_Declare(googletest
    URL https://github.com/google/googletest/archive/refs/tags/v1.15.2.tar.gz
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE
    SYSTEM)
  set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
  set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
  FetchContent_MakeAvailable(googletest)

  add_executable(rte_tests
    tests/ipv4_test.cpp
    tests/best_path_test.cpp
    tests/policy_damping_test.cpp
    tests/lpm_test.cpp
    tests/rib_test.cpp
    tests/fib_router_test.cpp
    tests/stream_test.cpp
  )
  target_link_libraries(rte_tests PRIVATE rte_core GTest::gtest_main)
  include(GoogleTest)
  gtest_discover_tests(rte_tests DISCOVERY_TIMEOUT 60)
endif()
