#pragma once

#include <cstddef>
#include <cstdint>
#include <iosfwd>

namespace disclosure {

/// Runs every measurement quoted in the README on a freshly generated collection.
void measure(std::ostream& out, std::size_t documents, std::uint64_t seed);

}  // namespace disclosure
