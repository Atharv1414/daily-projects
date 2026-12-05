#pragma once

#include <vector>

#include "rjp/journey.hpp"

namespace rjp {

/// Deliberately simple test oracle. Round k relaxes every stop of every trip against the
/// round k-1 labels, with no routes, no pruning and no early exit, so it is easy to
/// convince yourself it is right. Element k of the result is the earliest arrival at the
/// destination using at most k trains (kUnreachable if impossible).
[[nodiscard]] std::vector<Time> reference_arrivals(const Network& net, const Query& q);

}  // namespace rjp
