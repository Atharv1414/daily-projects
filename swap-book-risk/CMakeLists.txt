cmake_minimum_required(VERSION 3.25)
project(swap_book_risk VERSION 1.0.0 DESCRIPTION "Swap book risk by adjoint automatic differentiation" LANGUAGES CXX)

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

add_library(sbr_core
  src/book.cpp
  src/calibration.cpp
  src/date.cpp
  src/linalg.cpp
  src/market.cpp
  src/pricing.cpp
  src/risk.cpp
  src/tape.cpp
)
target_include_directories(sbr_core PUBLIC include)
target_link_libraries(sbr_core PUBLIC project_options Threads::Threads)

add_executable(sbr apps/main.cpp)
target_link_libraries(sbr PRIVATE sbr_core)

if(BUILD_TESTING)
  include(FetchContent)
  FetchContent_Declare(googletest
    URL https://github.com/google/googletest/archive/refs/tags/v1.15.2.tar.gz
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE
    SYSTEM)
  set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
  set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
  FetchContent_MakeAvailable(googletest)

  add_executable(sbr_tests
    tests/book_test.cpp
    tests/calibration_test.cpp
    tests/date_test.cpp
    tests/pricing_test.cpp
    tests/risk_test.cpp
    tests/tape_test.cpp)
  target_link_libraries(sbr_tests PRIVATE sbr_core GTest::gtest_main)
  include(GoogleTest)
  gtest_discover_tests(sbr_tests DISCOVERY_TIMEOUT 60)
endif()
